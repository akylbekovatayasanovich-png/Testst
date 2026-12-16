"""Verify exact deliverables and write a checksum/camera/render manifest, no bpy."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from fractions import Fraction
from pathlib import Path

WIDTH, HEIGHT, FPS, N = 1920, 1080, 25, 225
PNG_SIG = b"\x89PNG\r\n\x1a\n"
AB_FILES = ("cycles_0008.png", "eevee_0008.png", "cycles_0113.png", "eevee_0113.png")


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def check_png(file):
    require(file.is_file() and not file.is_symlink(), f"Missing regular PNG: {file.name}")
    with file.open("rb") as fp:
        header = fp.read(33)
    require(len(header) == 33 and header[:8] == PNG_SIG and header[8:16] == b"\0\0\0\rIHDR",
            f"Invalid PNG header: {file.name}")
    width, height, depth, layout, _, _, _ = struct.unpack(">IIBBBBB", header[16:29])
    require((width, height, depth, layout) == (WIDTH, HEIGHT, 8, 2),
            f"Unexpected PNG dimensions/depth/channels: {file.name}")


def check_frames(directory):
    expected = {f"frame_{i:04d}.png" for i in range(1, N + 1)}
    actual = {p.name for p in directory.iterdir()}
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    require(not missing and not extra,
            f"Incorrect frame sequence: {len(missing)} missing, {len(extra)} extra: "
            f"{missing[:3] + extra[:3]}")
    for name in sorted(expected):
        check_png(directory / name)


def ffprobe(file):
    require(file.is_file() and not file.is_symlink(), f"Missing regular clip: {file.name}")
    args = ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(file)]
    return json.loads(subprocess.check_output(args, text=True))


def check_video(meta):
    streams = meta["streams"]
    require(len(streams) == 1 and streams[0]["codec_type"] == "video", "Expected one silent video stream")
    stream = streams[0]
    require(stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p", "Expected H.264 yuv420p")
    require((stream["width"], stream["height"]) == (WIDTH, HEIGHT), "Expected 1920×1080")
    require(Fraction(stream["avg_frame_rate"]) == FPS and Fraction(stream["r_frame_rate"]) == FPS,
            "Expected 25 fps")
    require(int(stream["nb_read_frames"]) == N, "Expected 225 decoded frames")
    require(Fraction(stream["start_time"]) == 0 and Fraction(stream["duration"]) == Fraction(N, FPS),
            "Expected exact 9-second stream from time zero")
    require(
        stream["color_range"] == "tv" and stream["color_space"] == "bt709"
        and stream["color_primaries"] == "bt709" and stream["color_transfer"] == "iec61966-2-1",
        "Unexpected color metadata (expected Rec.709 matrix/primaries and sRGB transfer)",
    )
    require("mp4" in meta["format"]["format_name"].split(","), "Expected MP4 container")
    return {
        "codec": stream["codec_name"], "pixel_format": stream["pix_fmt"], "decoded_frames": N,
        "size_px": [WIDTH, HEIGHT], "fps": FPS, "duration_seconds": N / FPS, "audio": False,
        "color_matrix": stream["color_space"], "color_transfer": stream["color_transfer"],
        "color_primaries": stream["color_primaries"], "color_range": stream["color_range"],
    }


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def manifest(args, outputs, checks):
    require(re.fullmatch("[0-9a-f]{40}", args.commit), "Invalid git revision")
    settings = json.loads(args.settings.read_text(encoding="utf-8"))
    expected_mode = "preview" if args.mode == "video" else args.mode
    require(settings["mode"] == expected_mode, "Settings report mode mismatch")
    validated = {
        "status": "technical-checks-passed",
        "visual_match_review": "not evaluated",
        "source_commit": args.commit,
        "built_scene_sha256": sha(args.scene),
        "original_outputs": [
            {"name": p.name, "size_bytes": p.stat().st_size, "sha256": sha(p)} for p in outputs
        ],
        "verification": checks,
        "render": settings,
    }
    args.report.write_text(json.dumps(validated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("frames", "video", "engine-ab"):
        sub = modes.add_parser(name)
        sub.add_argument("target", type=Path)
        if name != "frames":
            for flag in ("settings", "scene", "report"):
                sub.add_argument(f"--{flag}", type=Path, required=True)
            sub.add_argument("--commit", required=True)
    args = parser.parse_args(argv)

    if args.mode == "frames":
        check_frames(args.target)
    elif args.mode == "video":
        checks = check_video(ffprobe(args.target))
        manifest(args, [args.target], checks)
    else:
        outputs = [args.target / name for name in AB_FILES]
        for file in outputs:
            check_png(file)
        require(sha(outputs[0]) != sha(outputs[1]),
                "A/B stills are byte-identical; verify that both engines were actually compared")
        manifest(args, outputs, {"frames": [8, 113], "size_px": [WIDTH, HEIGHT], "engines": ["Cycles", "Eevee"]})


if __name__ == "__main__":
    main()
