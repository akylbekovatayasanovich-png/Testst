"""Offline structural tests: only mock file bytes and in-memory binary fixtures.
No Blender invocation, no network, no actual frames, no video encoder.
"""
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest import mock
import zlib

import assembly as lib


class PartitionTests(unittest.TestCase):
    def test_all_225_frames_once(self):
        spans = [lib.bounds(i) for i in range(20)]
        self.assertEqual([end - start + 1 for start, end in spans], [12] * 5 + [11] * 15)
        self.assertEqual([n for a, b in spans for n in range(a, b + 1)], list(range(1, 226)))
        self.assertEqual([spans[0], spans[4], spans[5], spans[-1]], [(1, 12), (49, 60), (61, 71), (215, 225)])

    def test_reject_nonordinal_shards(self):
        for i in (-1, 20, None, False, 7.0, "0"):
            with self.assertRaises(ValueError):
                lib.bounds(i)

    def test_identity(self):
        for value in (("a", "cycles", "42"), ("a" * 40, "auto", "42"), ("a" * 40, "eevee", "-1")):
            with self.assertRaises(ValueError):
                lib.identity(*value)


class ContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.parts = self.base / "parts"
        self.out = self.base / "sequence"
        self.report = self.base / "report.json"
        self.info = lib.identity("a" * 40, "cycles", "42")
        # No real PNGs on disk. frame_info still verifies file size, name and SHA-256.
        gate = mock.patch.object(lib, "validate_png", lambda data: None)
        gate.start()
        self.addCleanup(gate.stop)
        self.roots = []
        for index in range(20):
            # Arbitrary, reversed artifact names ensure join never uses lexical order.
            root = self.parts / f"part-{19-index:02d}"
            root.mkdir(parents=True)
            self.roots.append(root)
            first, last = lib.bounds(index)
            for n in range(first, last + 1):
                (root / lib.frame_name(n)).write_bytes(str(n).encode("ascii"))
            lib.seal(index, root, self.info)

    def change(self, index, transform):
        path = self.roots[index] / lib.MANIFEST
        data = json.loads(path.read_text())
        transform(data)
        path.write_text(json.dumps(data))

    def reject(self, exception=ValueError):
        with self.assertRaises(exception):
            lib.join(self.parts, self.out, self.info, self.report)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.report.exists())
        self.assertEqual(list(self.base.glob(".verified-*")), [])

    def test_valid_shuffled_input(self):
        self.out.mkdir()
        result = lib.join(self.parts, self.out, self.info, self.report)
        self.assertEqual(json.loads(self.report.read_text()), result)
        self.assertEqual(result["duration_seconds"], 9)
        self.assertEqual(result["byte_identical_groups"], [])
        self.assertEqual([x["frame"] for x in result["frames"]], list(range(1, 226)))
        self.assertEqual([int(f.read_bytes()) for f in sorted(self.out.iterdir())], list(range(1, 226)))

    def test_hold_is_not_an_ordinal_duplicate(self):
        root = self.roots[1]
        path = root / lib.frame_name(13)
        path.write_bytes(b"12")
        (root / lib.MANIFEST).unlink()
        lib.seal(1, root, self.info)
        result = lib.join(self.parts, self.out, self.info)
        self.assertEqual(result["byte_identical_groups"], [[12, 13]])

    def test_missing_artifact(self):
        shutil.rmtree(self.roots[6])
        self.reject()

    def test_duplicate_shard_with_same_file_names(self):
        shutil.rmtree(self.roots[3])
        shutil.copytree(self.roots[4], self.roots[3])
        self.reject()

    def test_overlap(self):
        self.change(6, lambda x: x.update(first=x["first"] - 1))
        self.reject()

    def test_duplicate_frame_in_manifest(self):
        self.change(0, lambda x: x["frames"].__setitem__(1, x["frames"][0]))
        self.reject()

    def test_wrong_commit(self):
        self.change(17, lambda x: x.update(commit="b" * 40))
        self.reject()

    def test_wrong_run(self):
        self.change(5, lambda x: x.update(run_id="41"))
        self.reject()

    def test_wrong_engine(self):
        self.change(2, lambda x: x.update(engine="eevee"))
        self.reject()

    def test_missing_frame_in_last_shard(self):
        (self.roots[19] / lib.frame_name(225)).unlink()
        self.reject()

    def test_extra_frame_in_shard(self):
        (self.roots[2] / lib.frame_name(37)).write_bytes(b"37")
        self.reject()

    def test_extra_metadata_in_artifact(self):
        (self.roots[15] / "scene.blend").write_bytes(b"do not distribute")
        self.reject()

    def test_tamper_after_sealing(self):
        (self.roots[0] / lib.frame_name(7)).write_bytes(b"8")
        self.reject()

    def test_repeated_manifest_key(self):
        path = self.roots[0] / lib.MANIFEST
        path.write_text('{"shard":0,' + path.read_text()[1:])
        self.reject()

    def test_frame_symlink(self):
        path = self.roots[3] / lib.frame_name(37)
        path.unlink()
        path.symlink_to(self.roots[1] / lib.frame_name(15))
        self.reject()

    def test_disallow_combined_report_and_frames(self):
        self.report = self.out / "manifest.json"
        self.reject()

    def test_do_not_overwrite_stale_frames(self):
        self.out.mkdir()
        sentinel = self.out / "sentinel"
        sentinel.write_text("preserve")
        with self.assertRaises(ValueError):
            lib.join(self.parts, self.out, self.info)
        self.assertEqual(sentinel.read_text(), "preserve")


class BinaryContractTests(unittest.TestCase):
    @staticmethod
    def chunk(kind, binary):
        return (struct.pack(">I", len(binary)) + kind + binary
                + struct.pack(">I", zlib.crc32(binary, zlib.crc32(kind))))

    @classmethod
    def stream(cls, scanlines, width=2, color=2, chunked=False):
        head = struct.pack(">IIBBBBB", width, 2, 8, color, 0, 0, 0)
        compressed = zlib.compress(scanlines)
        blocks = [compressed] if not chunked else [compressed[i:i+2] for i in range(0, len(compressed), 2)]
        return (b"\x89PNG\r\n\x1a\n" + cls.chunk(b"IHDR", head)
                + cls.chunk(b"tEXt", b"Type\0unit fixture")
                + b"".join(cls.chunk(b"IDAT", part) for part in blocks)
                + cls.chunk(b"IEND", b""))

    def test_in_memory_binary_contract(self):
        rows = b"\x00abcdef\x04ghijkl"
        with mock.patch.multiple(lib, WIDTH=2, HEIGHT=2):
            packet = self.stream(rows)
            lib.validate_png(packet)
            lib.validate_png(self.stream(rows, chunked=True))
            bad = [packet[:-1], packet + b"x", b"", self.stream(rows, width=3),
                   self.stream(rows, color=6), self.stream(rows + b"overflow"), self.stream(rows[:-1]),
                   self.stream(rows[:7] + b"\x05" + rows[8:], chunked=True),
                   packet[:-2] + bytes([packet[-2] ^ 1]) + packet[-1:]]
            for value in bad:
                with self.assertRaises(ValueError):
                    lib.validate_png(value)


if __name__ == "__main__":
    unittest.main()
