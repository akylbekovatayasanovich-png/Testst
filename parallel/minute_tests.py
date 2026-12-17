"""Offline contract tests. No media, network, Blender, rendering or encoding."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import assembly
import minute_assembly as lib


def fixture(folder):
    scene = folder / "scene"
    scene.mkdir()
    (scene / "scene.blend").write_bytes(b"stub")
    lib.write_json(scene / "settings.json", {
        "frame_range": [1, 1500, 1], "fps": [25, 1.0], "resolution": [1920, 1080],
        "resolution_percentage": 100, "pixel_aspect": [1, 1], "engine": "CYCLES",
        "renderer": "Blender 5.3.1",
        "cycles": dict(samples=64, use_denoising=True, use_adaptive_sampling=True,
                       adaptive_threshold=0.023),
    })
    return lib.identity(scene, "a" * 40, "1234")


class Ranges(unittest.TestCase):
    def test_exact_coverage(self):
        all_ids = [n for t in range(20) for n in lib.indices(t)]
        self.assertEqual(all_ids, list(range(1, 1501)))
        self.assertEqual([len(lib.indices(t)) for t in range(20)], [75] * 20)
        for t in range(20):
            self.assertIn(lib.sample(t), lib.indices(t))

    def test_sparse_resume(self):
        for t in range(20):
            available = {lib.sample(t), *lib.indices(t)[::4]}
            spans = lib.spans(n for n in lib.indices(t) if n not in available)
            missing = [k for a, b in spans for k in range(a, b + 1)]
            self.assertEqual(sorted(missing + list(available)), list(lib.indices(t)))
        self.assertEqual(list(lib.spans([])), [])

    def test_invalid_ranges(self):
        for value in (-1, 20, "0", 3.0, None, False):
            with self.assertRaises(ValueError):
                lib.indices(value)

    def test_video_contract(self):
        s = dict.fromkeys(lib.STREAM_KEYS, "stub")
        s.update(codec_type="video", codec_name="h264", codec_tag_string="avc1",
                 pix_fmt="yuv420p", width=1920, height=1080, sample_aspect_ratio="1:1",
                 field_order="progressive", color_range="tv", color_space="bt709",
                 color_transfer="iec61966-2-1", color_primaries="bt709",
                 time_base="1/25000", r_frame_rate="25/1", avg_frame_rate="25/1",
                 start_pts=0, duration_ts=75000, nb_frames="75")
        d = dict(streams=[s], format={"duration": "3.000000"},
                 frames=[dict(pts=i*1000, key_frame=int(i == 0)) for i in range(75)])
        self.assertEqual(lib.verify_stream(d, 75)["width"], 1920)
        for edit in (lambda v: v["streams"].append({"codec_type": "audio"}),
                     lambda v: v["streams"][0].update(color_space="unknown"),
                     lambda v: v["frames"][37].update(pts=36000),
                     lambda v: v["streams"][0].update(start_pts=1000),
                     lambda v: v["streams"][0].update(avg_frame_rate="24/1"),
                     lambda v: v["streams"][0].update(nb_frames="74"),
                     lambda v: v["streams"][0].update(duration_ts=74000),
                     lambda v: v["frames"][0].update(key_frame=0)):
            bad = copy.deepcopy(d)
            edit(bad)
            with self.assertRaises(ValueError):
                lib.verify_stream(bad, 75)


class Fixtures(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.job = fixture(self.base)


class Recovery(Fixtures):
    def setUp(self):
        super().setUp()
        self.src, self.backup, self.output = [self.base / folder for folder in ("frames", "rescue", "resume")]
        self.src.mkdir()
        for n in (1, 8, 17, 77):
            (self.src / lib.frame_name(n)).write_bytes(str(n).encode())
        (self.src / lib.frame_name(18)).write_bytes(b"")
        (self.src / "unrelated.mov").write_bytes(b"never publish")
        fake = mock.patch.object(assembly, "validate_png", lambda data: None)
        fake.start()
        self.addCleanup(fake.stop)
        self.assertEqual(lib.rescue(self.job, 0, self.src, self.backup), 3)

    def test_valid_recovery(self):
        self.assertEqual(lib.restore(self.job, 0, self.backup, self.output), 3)
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), [lib.frame_name(n) for n in (1,8,17)])

    def test_foreign_scene(self):
        for key in ("scene_sha256", "commit", "run_id", "settings_sha256"):
            job = dict(self.job)
            job[key] = "4" * len(self.job[key])
            with self.assertRaises(ValueError):
                lib.restore(job, 0, self.backup, self.base / key)

    def test_altered_frame(self):
        (self.backup / lib.frame_name(17)).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            lib.restore(self.job, 0, self.backup, self.output)
        self.assertFalse(any(self.output.iterdir()))

    def test_foreign_directory_entry(self):
        (self.backup / "unwanted.json").write_text("opaque")
        with self.assertRaises(ValueError):
            lib.restore(self.job, 0, self.backup, self.output)

    def test_no_recovery(self):
        self.assertEqual(lib.restore(self.job, 0, self.base / "absent", self.output), 0)
        self.assertFalse(any(self.output.iterdir()))


class Sequence(Fixtures):
    def setUp(self):
        super().setUp()
        self.parts = self.base / "tiles"
        self.roots = []
        for i in range(20):
            root = self.parts / f"shuffled-{19-i:02d}"
            root.mkdir(parents=True)
            self.roots.append(root)
            path = root / lib.SEGMENT
            path.write_bytes(str(i).encode())
            data, hashes = self.simulate(path, 75)
            rows = [dict(frame=n, file=lib.frame_name(n), bytes=5, sha256="a"*64,
                         yuv420p_sha256=h) for n,h in zip(lib.indices(i), hashes)]
            lib.write_json(root / lib.MANIFEST, dict(lib.contract(self.job,i,"chunk"),video=data,frames=rows))
        patched = mock.patch.object(lib, "inspect", self.simulate)
        patched.start()
        self.addCleanup(patched.stop)

    @staticmethod
    def simulate(path, n):
        i = int(path.read_text())
        return (dict(sha256=lib.digest(path), bytes=path.stat().st_size, stream={"level":41}),
                [f"{k:064x}" for k in lib.indices(i)])

    def change(self, index, op):
        file = self.roots[index] / lib.MANIFEST
        doc = json.loads(file.read_text())
        op(doc)
        file.write_text(json.dumps(doc))

    def reject(self):
        with self.assertRaises(ValueError):
            lib.parts(self.job, self.parts)

    def test_accept_shuffled(self):
        result = lib.parts(self.job, self.parts)
        self.assertEqual([int(path.read_text()) for path,_,_ in result], list(range(20)))

    def test_wrong_decoder_pixels(self):
        self.change(10, lambda d: d["frames"][53].update(yuv420p_sha256="4" * 64))
        self.reject()

    def test_foreign_tile(self):
        self.change(19, lambda d: d.update(run_id="1235"))
        self.reject()

    def test_extra_file(self):
        (self.roots[16] / "unexpected.mp4").write_bytes(b"no")
        self.reject()

    def test_tampered_segment(self):
        (self.roots[0] / lib.SEGMENT).write_bytes(b"13")
        self.reject()

    def test_duplicate_frame(self):
        self.change(15, lambda d: d["frames"].__setitem__(8, d["frames"][7]))
        self.reject()

    def test_missing_part(self):
        self.roots[2].rename(self.base / "gone")
        self.reject()

    def test_missing_last_frame(self):
        self.change(19, lambda d: d["frames"].pop())
        self.reject()


if __name__ == "__main__":
    unittest.main()
