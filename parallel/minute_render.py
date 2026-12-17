"""Blender 5.3.1 plan and CI-only output; generated 3D assets, no source media."""
import json
import os
from pathlib import Path
import shutil
import sys

import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts" / "blender_ci")]
from minute_assembly import COUNT, FPS, TILES, WIDTH, HEIGHT, indices, sample, spans
from assembly import canonical, check, frame_info, frame_name, write_json
from render import assert_portable, scene_settings

REPO = "akylbekovatayasanovich-png/Testst"


def audit(scene):
    check(bpy.app.version[:3] == (5, 3, 1), "Expected approved Blender 5.3.1")
    assert_portable()
    check(not bpy.data.sounds and not bpy.data.movieclips and
          not any(s.sequence_editor and s.sequence_editor.strips_all for s in bpy.data.scenes),
          "Audio, clips and VSE content are not allowed in the silent master")
    r, cycles = scene.render, scene.cycles
    check((scene.frame_start, scene.frame_end, scene.frame_step, r.fps, r.fps_base,
           r.resolution_x, r.resolution_y, r.resolution_percentage,
           r.pixel_aspect_x, r.pixel_aspect_y) == (1, COUNT, 1, FPS, 1, WIDTH, HEIGHT, 100, 1, 1),
          "Expected B1–B1500, 1080p square pixels, 25 fps")
    check(r.engine == "CYCLES" and cycles.device == "CPU" and cycles.samples == 64
          and cycles.use_denoising and cycles.use_adaptive_sampling and not r.use_simplify
          and abs(cycles.adaptive_threshold - .023) < .000001
          and not r.use_border and not r.film_transparent,
          "Expected full Cycles CPU production settings")
    cuts = sorted(((m.frame, m.camera) for m in scene.timeline_markers if m.camera), key=lambda r: r[0])
    check(cuts and cuts[0][0] == 1 and cuts[-1][0] <= COUNT and
          len({n for n, _ in cuts}) == len(cuts) and all(c.type == "CAMERA" for _, c in cuts),
          "Missing or overlapping camera markers")
    scene.frame_set(1)
    scene.camera = cuts[0][1]
    r.use_sequencer = False
    r.threads_mode = "FIXED"
    r.threads = 4
    r.use_persistent_data = True
    r.use_overwrite = False
    r.use_placeholder = False
    r.use_file_extension = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 15
    plan = scene_settings(scene)
    plan.update(renderer="Blender 5.3.1", shards=TILES, cycles_device="CPU", mode="silent-master")
    return plan, cuts


def run(mode, output, args):
    scene = bpy.context.scene
    plan, cuts = audit(scene)
    if mode == "plan":
        check(not args, "Bad plan arguments")
        write_json(output, plan)
        print("Production plan:", len(cuts), "cuts,", plan["geometry"], plan["cycles"])
        return
    check(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("GITHUB_REPOSITORY") == REPO
          and os.getenv("GITHUB_REF") == "refs/heads/blender-court-test",
          "Rendering is restricted to the approved GitHub Actions repository/branch")
    check(mode in ("sample", "finish") and len(args) == 2, "Invalid CI mode")
    tile = int(args[0])
    proof = Path(args[1])
    source = Path(bpy.data.filepath)
    expected = json.loads(source.with_name("settings.json").read_text(encoding="utf-8"))
    # The prepare lock already pins all .blend and settings bytes. Avoid
    # comparing sub-ULP differences in recalculated camera curves across CPUs.
    for name in ("camera_cuts", "frame_range", "geometry", "renderer", "cycles", "resolution", "fps"):
        check(canonical(plan[name]) == canonical(expected[name]), f"Changed production field: {name}")
    check(output.is_dir() and not output.is_symlink(), "Missing output directory")
    allowed = {frame_name(n): n for n in indices(tile)}
    existing = set()
    for path in output.iterdir():
        check(path.name in allowed, "Unexpected input in frame directory")
        frame_info(path, allowed[path.name])
        existing.add(allowed[path.name])
    target = sample(tile)
    numbers = [target] if mode == "sample" else indices(tile)
    scene.render.filepath = str(output / "frame_")
    for first, last in spans(n for n in numbers if n not in existing):
        scene.frame_end = last
        scene.frame_start = first
        check((scene.frame_start, scene.frame_end) == (first, last), "Range was clamped")
        scene.frame_set(first)
        scene.camera = next(camera for n, camera in reversed(cuts) if n <= first)
        print(f"Render tile {tile}, B{first} through B{last}, camera {scene.camera.name}", flush=True)
        check(bpy.ops.render.render(animation=True) == {"FINISHED"}, "Cancelled render")
    if mode == "sample":
        proof.mkdir(parents=True, exist_ok=False)
        path = output / frame_name(target)
        row = frame_info(path, target)
        shutil.copyfile(path, proof / path.name)
        print(f"Sample B{target}, PNG SHA-256: {row['sha256']}")


if __name__ == "__main__":
    op, path, *extra = sys.argv[sys.argv.index("--") + 1:]
    run(op, Path(path), extra)
