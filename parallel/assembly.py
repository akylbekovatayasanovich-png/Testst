"""Seal/verify 20 lossless, frame-accurate shards. No external dependencies.

range INDEX  -> inclusive Blender frame bounds, INDEX in 0..19
seal INDEX DIR --commit SHA --engine eevee|cycles [--run-id RUN]
join PARTS OUT --commit SHA --engine eevee|cycles [--run-id RUN] [--report PATH]

Upload the CONTENTS of each sealed DIR as a separate artifact. Download into
PARTS without merging artifact subdirectories. Use the same revision, engine
and optional run ID on every call. OUT must be absent or empty; the report
must be outside OUT. This tool never renders, encodes, or changes a PNG.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
import zlib

FRAMES, SHARDS, FPS, WIDTH, HEIGHT = 225, 20, 25, 1920, 1080
FORMAT = "court-png-shard/1"
MAX_PNG_BYTES = 24 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MANIFEST = "manifest.json"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def bounds(index):
    """Distribute the 5 extra frames into the first 5 shards."""
    check(type(index) is int and 0 <= index < SHARDS, "Expected shard index 0..19")
    length, extra = divmod(FRAMES, SHARDS)
    first = 1 + index * length + min(index, extra)
    return first, first + length - 1 + int(index < extra)


def identity(commit, engine, run_id=None):
    check(isinstance(commit, str) and re.fullmatch(r"[a-f0-9]{40}", commit), "Expected a full commit SHA")
    check(engine in ("eevee", "cycles"), "Unknown engine")
    check(run_id is None or isinstance(run_id, str) and re.fullmatch(r"[1-9][0-9]*", run_id),
          "Expected a positive GitHub run ID")
    return {"commit": commit, "engine": engine, "run_id": run_id,
            "fps": FPS, "resolution": [WIDTH, HEIGHT], "frame_count": FRAMES, "shard_count": SHARDS}


def frame_name(n):
    return f"frame_{n:04d}.png"


def regular(path, limit):
    check(not path.is_symlink() and path.is_file(), f"Expected a regular file: {path.name}")
    check(0 < path.stat().st_size <= limit, f"Invalid file size: {path.name}")


def validate_png(payload):
    """Validate framing, checksums and bounded RGB8 scanlines before encoding."""
    check(payload[:8] == b"\x89PNG\r\n\x1a\n", "Bad PNG signature")
    offset = 8
    stream = zlib.decompressobj()
    stride = 1 + WIDTH * 3
    remaining = HEIGHT * stride
    have_data = closed = False
    while offset < len(payload):
        check(len(payload) - offset >= 12, "Truncated PNG chunk")
        size, kind = struct.unpack_from(">I4s", payload, offset)
        end = offset + 8 + size
        check(end + 4 <= len(payload), "Truncated PNG data")
        data = memoryview(payload)[offset + 8:end]
        crc = struct.unpack_from(">I", payload, end)[0]
        check(zlib.crc32(data, zlib.crc32(kind)) == crc, "PNG chunk CRC mismatch")
        if offset == 8:
            check(kind == b"IHDR" and size == 13, "Missing PNG header")
            check(struct.unpack(">IIBBBBB", data) == (WIDTH, HEIGHT, 8, 2, 0, 0, 0),
                  "Expected 1920x1080 non-interlaced RGB8")
        elif kind == b"IDAT":
            check(not closed, "Disjoint IDAT chunks")
            have_data = True
            block = stream.decompress(data, remaining + 1)
            check(not stream.unconsumed_tail and not stream.unused_data and len(block) <= remaining,
                  "Excess PNG data")
            # Uncompressed byte 0 of each scanline is a PNG filter selector.
            check(all(code <= 4 for code in block[remaining % stride::stride]), "Bad PNG filter")
            remaining -= len(block)
        elif kind == b"IEND":
            check(have_data and stream.eof and remaining == 0, "Incomplete PNG image data")
            check(size == 0 and end + 4 == len(payload), "Trailing PNG bytes")
            return
        else:
            check(kind == b"PLTE" and not have_data or kind[0] & 32, "Invalid critical PNG chunk")
            closed |= have_data
        offset = end + 4
    raise ValueError("Missing PNG end marker")


def frame_info(file, n):
    regular(file, MAX_PNG_BYTES)
    data = file.read_bytes()
    try:
        validate_png(data)
    except (ValueError, zlib.error) as exc:
        raise ValueError(f"{file.name}: {exc}") from exc
    return {"frame": n, "file": file.name, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


def expected_files(root, index, sealed):
    first, last = bounds(index)
    wanted = {frame_name(n) for n in range(first, last + 1)}
    if sealed:
        wanted.add(MANIFEST)
    check(not root.is_symlink() and root.is_dir(), f"Not a real artifact directory: {root.name}")
    actual = {p.name for p in root.iterdir()}
    check(actual == wanted, f"Shard {index}: missing {sorted(wanted - actual)[:3]}, "
                          f"unexpected {sorted(actual - wanted)[:3]}")
    return range(first, last + 1)


def shard_metadata(index, job):
    first, last = bounds(index)
    return dict(job, schema=FORMAT, shard=index, first=first, last=last)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def seal(index, root, job):
    root = Path(root)
    numbers = expected_files(root, index, sealed=False)
    meta = shard_metadata(index, job)
    meta["frames"] = [frame_info(root / frame_name(n), n) for n in numbers]
    write_json(root / MANIFEST, meta)
    return meta


def unique_json(pairs):
    row = {}
    for key, value in pairs:
        check(key not in row, f"Repeated manifest key: {key}")
        row[key] = value
    return row


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def validated_parts(directory, job):
    check(directory.is_dir() and not directory.is_symlink(), "Expected per-shard artifact directories")
    parts = sorted(directory.iterdir())
    check(len(parts) == SHARDS, f"Expected {SHARDS} artifacts, got {len(parts)}")
    seen = set()
    for root in parts:
        check(not root.is_symlink() and root.is_dir(), "Download separately: merge-multiple must be false")
        path = root / MANIFEST
        regular(path, MAX_MANIFEST_BYTES)
        meta = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_json)
        check(isinstance(meta, dict), "Expected a shard manifest")
        index = meta.get("shard")
        numbers = expected_files(root, index, sealed=True)
        check(index not in seen, f"Duplicate shard {index}")
        seen.add(index)
        rows = meta.pop("frames", None)
        check(canonical(meta) == canonical(shard_metadata(index, job)),
              f"Shard {index}: mismatched commit, engine, run, range or format")
        check(isinstance(rows, list) and len(rows) == len(numbers), f"Shard {index}: wrong frame count")
        for n, row in zip(numbers, rows):
            source = root / frame_name(n)
            actual = frame_info(source, n)
            check(canonical(row) == canonical(actual), f"Shard {index}: frame {n} manifest/hash mismatch")
            yield n, source, actual
    check(seen == set(range(SHARDS)), "Incomplete shard coverage")


def join(parts, output, job, report=None):
    parts, output = Path(parts), Path(output)
    check(not output.is_symlink() and (not output.exists() or output.is_dir() and not any(output.iterdir())),
          "Output must be absent or an empty real directory")
    src, dst = parts.resolve(), output.resolve()
    check(src != dst and src not in dst.parents and dst not in src.parents,
          "Keep input and output directories separate")
    if report is not None:
        report = Path(report)
        check(not report.exists() and not report.is_symlink(), "Report path already exists")
        check(all(report.resolve() != p and p not in report.resolve().parents for p in (src, dst)),
              "Keep the report outside input artifacts and output frames")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".verified-", dir=output.parent))
    rows, by_hash = {}, {}
    try:
        for n, source, actual in validated_parts(parts, job):
            check(n not in rows, f"Duplicate ordinal: {n}")
            target = staging / frame_name(n)
            shutil.copyfile(source, target)
            with target.open("rb") as fp:
                check(hashlib.file_digest(fp, "sha256").hexdigest() == actual["sha256"],
                      f"Copy verification failed for frame {n}")
            rows[n] = actual
            by_hash.setdefault(actual["sha256"], []).append(n)
        check(sorted(rows) == list(range(1, FRAMES + 1)), "Incomplete or overlapping frame coverage")
        result = dict(job, schema="court-png-assembly/1", status="verified",
                      duration_seconds=FRAMES / FPS, frames=[rows[i] for i in sorted(rows)],
                      byte_identical_groups=sorted(sorted(g) for g in by_hash.values() if len(g) > 1))
        os.replace(staging, output)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    if report is not None:
        write_json(report, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("range").add_argument("index", type=int)
    create = actions.add_parser("seal")
    create.add_argument("index", type=int)
    create.add_argument("frame_dir", type=Path)
    merge = actions.add_parser("join")
    merge.add_argument("parts_dir", type=Path)
    merge.add_argument("output_dir", type=Path)
    merge.add_argument("--report", type=Path)
    for command in (create, merge):
        command.add_argument("--commit", required=True)
        command.add_argument("--engine", choices=("eevee", "cycles"), required=True)
        command.add_argument("--run-id")
    args = parser.parse_args()
    try:
        if args.action == "range":
            print(*bounds(args.index))
            return
        job = identity(args.commit, args.engine, args.run_id)
        if args.action == "seal":
            doc = seal(args.index, args.frame_dir, job)
            print(f'Sealed shard {args.index}: {doc["first"]}..{doc["last"]} inclusive')
        else:
            doc = join(args.parts_dir, args.output_dir, job, args.report)
            print(f'Verified 20 shards: 225 unique indices at 25 fps; '
                  f'{len(doc["byte_identical_groups"])} byte-identical groups for visual review')
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
