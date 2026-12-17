"""Seal and stream-copy a 60-second animation. No Blender or audio inputs.

Per job, inspect the actual source PNGs, encode once, and store the SHA-256s
of both the PNGs and decoded YUV frames. The final MP4 must decode to exactly
the same 1,500 frames, including all 19 joins. The buyer's audio is never
needed. In a failed render a recoverable archive stays bound to the precise
scene, settings, run, revision and shard, not just to a matching frame number.

Manual rejoin: set GITHUB_SHA and GITHUB_RUN_ID, then run:
  python3 parallel/minute_assembly.py join SCENE_DIRECTORY PARTS_DIRECTORY OUT

SCENE_DIRECTORY contains scene.blend and settings.json. Extract each of the
20 minute-tile-* archives in PARTS_DIRECTORY into a distinct subdirectory.
"""
import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assembly import (canonical, check, frame_info, frame_name, regular,
                      unique_json, write_json)

TILES = 20
PER_TILE = 75
COUNT = TILES * PER_TILE
FPS = 25
WIDTH, HEIGHT = 1920, 1080
TIMESCALE = 25000
FFMPEG = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-xerror"]
SEGMENT = "tile.mp4"
MANIFEST = "manifest.json"
FORMAT = "minute-v1"
STREAM_KEYS = (
    "codec_name", "codec_tag_string", "width", "height", "pix_fmt", "profile",
    "level", "sample_aspect_ratio", "r_frame_rate", "avg_frame_rate",
    "time_base", "color_range", "color_space", "color_transfer", "color_primaries",
    "has_b_frames", "field_order",
)


def indices(tile):
    check(type(tile) is int and 0 <= tile < TILES, "Expected tile integer 0..19")
    return range(1 + tile * PER_TILE, 1 + (tile + 1) * PER_TILE)


def sample(tile):
    # The first three tile checks look at a bounce, a wide and take-off.
    nums = indices(tile)
    return (8, 113, 219)[tile] if tile < 3 else nums[PER_TILE // 2]


def spans(numbers):
    """Consecutive blocks covering only missing ordinals, never a duplicate."""
    start = previous = None
    for n in numbers:
        if previous is not None and n != previous + 1:
            yield start, previous
            start = None
        if start is None:
            start = n
        previous = n
    if start is not None:
        yield start, previous


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_doc(path):
    regular(path, 4 * 1024 * 1024)
    doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_json)
    check(isinstance(doc, dict), "Expected a JSON object")
    return doc


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def identity(scene_dir, commit, run):
    check(re.fullmatch("[a-f0-9]{40}", commit), "Invalid GitHub revision")
    check(re.fullmatch("[1-9][0-9]*", run), "Invalid run ID")
    source, settings = scene_dir / "scene.blend", scene_dir / "settings.json"
    regular(source, 1024 ** 3)
    plan = read_doc(settings)
    check(plan["frame_range"] == [1, COUNT, 1] and plan["fps"] == [FPS, 1] and
          plan["resolution"] == [WIDTH, HEIGHT] and plan["resolution_percentage"] == 100 and
          plan["pixel_aspect"] == [1, 1] and plan["engine"] == "CYCLES" and
          plan["renderer"] == "Blender 5.3.1" and plan["cycles"]["samples"] == 64 and
          plan["cycles"]["use_denoising"] is True and plan["cycles"]["use_adaptive_sampling"] is True,
          "Unexpected scene settings")
    return dict(schema=FORMAT, commit=commit, run_id=run, scene_sha256=digest(source),
                settings_sha256=digest(settings), fps=FPS, resolution=[WIDTH, HEIGHT],
                renderer=plan["renderer"], engine=plan["engine"], cycles=plan["cycles"],
                frame_count=COUNT, tile_count=TILES)


def contract(job, tile, kind):
    wanted = indices(tile)
    return dict(job, kind=kind, tile=tile, first=wanted[0], last=wanted[-1])


def png_rows(frames, tile):
    expected = {frame_name(n) for n in indices(tile)}
    check(not frames.is_symlink() and frames.is_dir(), "No PNG directory")
    check({p.name for p in frames.iterdir()} == expected, "Missing or extra PNGs")
    return [frame_info(frames / frame_name(n), n) for n in indices(tile)]


def rescue(job, tile, frames, out):
    # The last PNG may still be half-written after a step timeout. Never
    # include it unless the full PNG decoder, CRC and shape checks succeed.
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for n in indices(tile):
        source = frames / frame_name(n)
        if not source.exists():
            continue
        try:
            row = frame_info(source, n)
        except (ValueError, OSError):
            continue
        shutil.copyfile(source, out / row["file"])
        rows.append(row)
    if rows:
        write_json(out / MANIFEST, dict(contract(job, tile, "rescue"), frames=rows))
    print(f"Preserved {len(rows)} valid frames from tile {tile}")
    return len(rows)


def restore(job, tile, recovery, frames):
    frames.mkdir(parents=True, exist_ok=False)
    if not recovery.exists() or not any(recovery.iterdir()):
        return 0
    check(recovery.is_dir() and not recovery.is_symlink(), "Invalid recovery directory")
    doc = read_doc(recovery / MANIFEST)
    rows = doc.pop("frames")
    check(canonical(doc) == canonical(contract(job, tile, "rescue")), "Foreign recovery")
    check(isinstance(rows, list) and 0 < len(rows) <= PER_TILE, "Invalid recovery count")
    seen = set()
    for row in rows:
        n = row["frame"]
        check(type(n) is int and n in indices(tile) and n not in seen, "Invalid recovery ordinal")
        seen.add(n)
        actual = frame_info(recovery / frame_name(n), n)
        check(canonical(actual) == canonical(row), "Corrupt recovery frame")
    check({p.name for p in recovery.iterdir()} == {MANIFEST, *(frame_name(n) for n in seen)},
          "Unexpected recovery file")
    for n in sorted(seen):
        src = recovery / frame_name(n)
        shutil.copyfile(src, frames / src.name)
    print(f"Validated and restored {len(seen)} frames from this exact build")
    return len(seen)


def stdout(args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, text=True).stdout


def verify_stream(probe, count):
    check(len(probe["streams"]) == 1, "Only one silent video stream is allowed")
    s = probe["streams"][0]
    check(s["codec_type"] == "video" and s["codec_name"] == "h264"
          and s["codec_tag_string"] == "avc1" and s["pix_fmt"] == "yuv420p"
          and [s["width"], s["height"]] == [WIDTH, HEIGHT]
          and s["sample_aspect_ratio"] == "1:1" and s["field_order"] == "progressive"
          and s["color_range"] == "tv" and s["color_space"] == "bt709"
          and s["color_transfer"] == "iec61966-2-1" and s["color_primaries"] == "bt709",
          "Unexpected video encoding or color tags")
    check(Fraction(s["time_base"]) == Fraction(1, TIMESCALE)
          and Fraction(s["r_frame_rate"]) == FPS and Fraction(s["avg_frame_rate"]) == FPS
          and s["start_pts"] == 0 and s["duration_ts"] == count * TIMESCALE // FPS
          and int(s["nb_frames"]) == count and Fraction(probe["format"]["duration"]) == Fraction(count, FPS),
          "Wrong count, timebase, duration or start timestamp")
    frames = probe["frames"]
    check(len(frames) == count and frames[0]["key_frame"] == 1, "Unexpected decoded GOP")
    check(all(f["pts"] == n * TIMESCALE // FPS for n, f in enumerate(frames)), "Lost or shifted PTS")
    return {k: s[k] for k in STREAM_KEYS}


def inspect(path, count):
    regular(path, 2 * 1024 ** 3)
    data = json.loads(stdout(["ffprobe", "-v", "error", "-show_entries",
                              "stream:format=duration:frame=pts,key_frame", "-of", "json", str(path)]))
    profile = verify_stream(data, count)
    # Diskless decode validates all streams, not just headers and frame count.
    table = stdout(FFMPEG + ["-i", str(path), "-map", "0:v:0", "-an", "-fps_mode", "passthrough",
                             "-f", "framehash", "-hash", "sha256", "-"])
    hashes = []
    for text in table.splitlines():
        if not text or text.startswith("#"):
            continue
        tokens = [token.strip() for token in text.split(",")]
        check(len(tokens) == 6 and int(tokens[4]) == WIDTH * HEIGHT * 3 // 2 and is_digest(tokens[5]),
              "Invalid decoded YUV frame")
        hashes.append(tokens[5])
    check(len(hashes) == count, "Incomplete video decode")
    return dict(stream=profile, sha256=digest(path), bytes=path.stat().st_size), hashes


def seal(job, tile, frames, out):
    rows = png_rows(frames, tile)
    out.mkdir(parents=True, exist_ok=False)
    video = out / SEGMENT
    subprocess.run(FFMPEG + [
        "-framerate", str(FPS), "-start_number", str(indices(tile)[0]),
        "-i", str(frames / "frame_%04d.png"), "-frames:v", str(PER_TILE),
        "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "iec61966-2-1", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
        "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p", "-g", str(PER_TILE),
        "-video_track_timescale", str(TIMESCALE), "-movflags", "+faststart", str(video),
    ], check=True)
    metadata, decoded = inspect(video, PER_TILE)
    for row, code in zip(rows, decoded, strict=True):
        row["yuv420p_sha256"] = code
    write_json(out / MANIFEST, dict(contract(job, tile, "chunk"), video=metadata, frames=rows))
    print(f"Sealed B{rows[0]['frame']}–B{rows[-1]['frame']}: {metadata['sha256']}")


def parts(job, path):
    check(path.is_dir() and not path.is_symlink(), "Invalid input directory")
    directories = list(path.iterdir())
    check(len(directories) == TILES, f"Expected 20 independent tile archives, received {len(directories)}")
    verified = {}
    expected = None
    for directory in directories:
        check(not directory.is_symlink() and directory.is_dir() and
              {p.name for p in directory.iterdir()} == {SEGMENT, MANIFEST}, "Invalid tile contents")
        doc = read_doc(directory / MANIFEST)
        idx = doc["tile"]
        nums = indices(idx)
        check(idx not in verified, "Duplicate tile ID")
        rows, video = doc.pop("frames"), doc.pop("video")
        check(canonical(doc) == canonical(contract(job, idx, "chunk")), f"Tile {idx} belongs to a different build")
        check(isinstance(rows, list) and len(rows) == PER_TILE, "Not 75 frames")
        for n, row in zip(nums, rows, strict=True):
            check(set(row) == {"frame", "file", "bytes", "sha256", "yuv420p_sha256"} and
                  type(row["frame"]) is int and row["frame"] == n and row["file"] == frame_name(n)
                  and type(row["bytes"]) is int and 0 < row["bytes"] <= 24 * 1024 ** 2
                  and is_digest(row["sha256"]) and is_digest(row["yuv420p_sha256"]), "Bad frame row")
        source = directory / SEGMENT
        regular(source, 512 * 1024 ** 2)
        check(video["sha256"] == digest(source), f"Tile {idx}: video changed since sealing")
        observed, decoded = inspect(source, PER_TILE)
        check(canonical(observed) == canonical(video), f"Tile {idx}: metadata mismatch")
        check(decoded == [r["yuv420p_sha256"] for r in rows], f"Tile {idx}: wrong video frame")
        if expected is None:
            expected = video["stream"]
        check(expected == video["stream"], f"Tile {idx}: stream parameters differ")
        verified[idx] = (source, video, rows)
    check(set(verified) == set(range(TILES)), "Missing tile")
    ordered = [verified[i] for i in range(TILES)]
    check([r["frame"] for _, _, rows in ordered for r in rows] == list(range(1, COUNT + 1)),
          "Missing or overlapping frames")
    return ordered


def join(job, root, output):
    ordered = parts(job, root)
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        temp = Path(tmp)
        lines = ["ffconcat version 1.0"]
        for i, (source, _, _) in enumerate(ordered):
            segment = temp / f"part-{i:02d}.mp4"
            shutil.copyfile(source, segment)
            lines.extend([f"file {segment.name}", f"duration {PER_TILE / FPS:.6f}"])
        listing = temp / "segments.ffconcat"
        listing.write_text("\n".join(lines) + "\n", encoding="ascii")
        video = output / "minute.mp4"
        subprocess.run(FFMPEG + ["-f", "concat", "-safe", "1", "-i", str(listing),
                                 "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1",
                                 "-map_chapters", "-1", "-c:v", "copy", "-video_track_timescale",
                                 str(TIMESCALE), "-movflags", "+faststart", str(video)], check=True)
    final, decoded = inspect(video, COUNT)
    rows = [row for _, _, record in ordered for row in record]
    check(final["stream"] == ordered[0][1]["stream"], "Final stream changed")
    check(decoded == [r["yuv420p_sha256"] for r in rows], "MP4 join altered, dropped, or shifted frame data")
    repeats = [n for n in range(2, COUNT + 1) if decoded[n-1] == decoded[n-2]]
    report = dict(job, duration_seconds=COUNT // FPS, kind="silent-master", video=final,
                  status="technical-verification-only", byte_identical_to_preceding=repeats,
                  tiles=[dict(tile=i, sha256=v["sha256"], first=r[0]["frame"], last=r[-1]["frame"])
                         for i, (_,v,r) in enumerate(ordered)], frames=rows)
    write_json(output / "validation.json", report)
    print(f"Verified {COUNT} exact PTS, 60 seconds, all {TILES} tiles; {len(repeats)} repeated frames to review")
    print(f"SHA-256 {final['sha256']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for key in ("restore", "rescue", "seal", "join"):
        p = commands.add_parser(key)
        p.add_argument("scene", type=Path)
        if key != "join":
            p.add_argument("tile", type=int)
        p.add_argument("source", type=Path)
        p.add_argument("out", type=Path)
    args = parser.parse_args()
    job = identity(args.scene, os.environ["GITHUB_SHA"], os.environ["GITHUB_RUN_ID"])
    if args.action == "join":
        join(job, args.source, args.out)
    else:
        fn = {"restore": restore, "rescue": rescue, "seal": seal}[args.action]
        fn(job, args.tile, args.source, args.out)


if __name__ == "__main__":
    main()
