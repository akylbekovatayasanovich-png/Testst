"""Metadata validator tests with synthetic headers; performs no render."""
import copy
import struct
import tempfile
import unittest
from pathlib import Path

from check_preview import PNG_SIG, check_frames, check_png, check_video


def valid_metadata():
    return {"format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2"},
            "streams": [{"codec_type": "video", "codec_name": "h264", "pix_fmt": "yuv420p",
                         "width": 1920, "height": 1080, "avg_frame_rate": "25/1",
                         "r_frame_rate": "25/1", "nb_read_frames": "225", "start_time": "0.000000",
                         "duration": "9.000000", "color_range": "tv", "color_space": "bt709",
                         "color_primaries": "bt709", "color_transfer": "iec61966-2-1"}]}


def synthetic_png_header(width=1920):
    return PNG_SIG + b"\0\0\0\rIHDR" + struct.pack(">IIBBBBBI", width, 1080, 8, 2, 0, 0, 0, 0)


class TestValidation(unittest.TestCase):
    def test_technical_video_contract(self):
        self.assertEqual(check_video(valid_metadata())["duration_seconds"], 9.0)

    def test_rejects_wrong_video(self):
        for field, value in [("width", 1280), ("duration", "8.96"), ("nb_read_frames", "224"),
                             ("avg_frame_rate", "24/1"), ("color_transfer", "bt709")]:
            with self.subTest(field=field):
                data = copy.deepcopy(valid_metadata())
                data["streams"][0][field] = value
                with self.assertRaises(ValueError):
                    check_video(data)

    def test_unexpected_audio(self):
        data = valid_metadata()
        data["streams"].append({"codec_type": "audio"})
        with self.assertRaises(ValueError):
            check_video(data)

    def test_exact_frame_set(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for frame in range(1, 226):
                (path / f"frame_{frame:04d}.png").write_bytes(synthetic_png_header())
            check_frames(path)
            (path / "frame_0113.png").unlink()
            with self.assertRaises(ValueError):
                check_frames(path)

    def test_rejects_wrong_png_width(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "wrong.png"
            file.write_bytes(synthetic_png_header(width=1280))
            with self.assertRaises(ValueError):
                check_png(file)


if __name__ == "__main__":
    unittest.main()
