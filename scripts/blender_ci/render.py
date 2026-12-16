"""Blender background entry point. Invoke only via run.sh in the approved repo."""
import json
import os
import sys
from fractions import Fraction
from pathlib import Path

import bpy

WIDTH, HEIGHT, FPS = 1920, 1080, 25
FIRST, LAST = 1, 225
AB_FRAMES = (8, 113)
EEVEE = "BLENDER_EEVEE_NEXT" if bpy.app.version < (5, 0, 0) else "BLENDER_EEVEE"
ALLOWED_ENGINES = {"CYCLES", EEVEE}


def scene_settings(scene):
    r = scene.render
    cycle_fields = ("samples", "use_adaptive_sampling", "adaptive_threshold", "use_denoising")
    return {
        "blender": bpy.app.version_string,
        "scene": scene.name,
        "engine": r.engine,
        "resolution": [r.resolution_x, r.resolution_y],
        "resolution_percentage": r.resolution_percentage,
        "pixel_aspect": [r.pixel_aspect_x, r.pixel_aspect_y],
        "fps": [r.fps, r.fps_base],
        "frame_range": [scene.frame_start, scene.frame_end, scene.frame_step],
        "camera": scene.camera.name,
        "cameras": [
            {
                "name": obj.name, "model": obj.data.type, "lens_mm": obj.data.lens,
                "sensor_width_mm": obj.data.sensor_width, "sensor_fit": obj.data.sensor_fit,
                "dof_enabled": obj.data.dof.use_dof, "focus_distance": obj.data.dof.focus_distance,
                "focus_object": obj.data.dof.focus_object.name if obj.data.dof.focus_object else None,
                "f_stops": obj.data.dof.aperture_fstop,
            }
            for obj in sorted(scene.objects, key=lambda ob: ob.name) if obj.type == "CAMERA"
        ],
        "camera_cuts": [
            {"frame": m.frame, "camera": m.camera.name}
            for m in sorted(scene.timeline_markers, key=lambda marker: marker.frame)
            if m.camera is not None
        ],
        "color_management": {
            "display": scene.display_settings.display_device,
            "view_transform": scene.view_settings.view_transform,
            "look": scene.view_settings.look,
            "exposure": scene.view_settings.exposure,
            "gamma": scene.view_settings.gamma,
        },
        "motion_blur": getattr(r, "use_motion_blur", None),
        "motion_blur_shutter": getattr(r, "motion_blur_shutter", None),
        "cycles": {key: getattr(scene.cycles, key) for key in cycle_fields},
        "eevee_render_samples": getattr(getattr(scene, "eevee", None), "taa_render_samples", None),
        "geometry": {
            "meshes": sum(obj.type == "MESH" for obj in scene.objects),
            "armatures": sum(obj.type == "ARMATURE" for obj in scene.objects),
            "lights": sum(obj.type == "LIGHT" for obj in scene.objects),
        },
    }


def assert_portable():
    if bpy.data.libraries or bpy.data.movieclips:
        raise ValueError("Linked Blender libraries / external movie clips are not supported by this test")
    for image in bpy.data.images:
        if image.source in {"MOVIE", "SEQUENCE"}:
            raise ValueError("Use only generated or packed still textures in this test")
        if image.source in {"FILE", "TILED"} and not image.packed_files:
            raise ValueError(f"Texture must be packed: {image.name}")
    for font in bpy.data.fonts:
        if font.filepath not in {"", "<builtin>"} and not font.packed_file:
            raise ValueError(f"Font must be packed: {font.name}")


def render(mode, frames, report):
    repo = os.getenv("GITHUB_REPOSITORY", "")
    allowed = os.getenv("BLENDER_CI_ALLOWED_REPOSITORY", "")
    if not allowed or allowed.casefold() != repo.casefold() or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Only run rendering in GitHub Actions in the explicitly selected repository")
    scene = bpy.context.scene
    r = scene.render
    if mode not in {"preview", "engine-ab"}:
        raise ValueError("Unknown render mode")
    if not scene.camera or scene.camera.type != "CAMERA":
        raise ValueError("A render camera is required")
    if r.engine not in ALLOWED_ENGINES:
        raise ValueError(f"Render engine must be Cycles or Eevee, got {r.engine}")
    if (r.resolution_x, r.resolution_y, r.resolution_percentage) != (WIDTH, HEIGHT, 100):
        raise ValueError("Expected 1920×1080 at 100%; will not silently rescale scene")
    if (r.pixel_aspect_x, r.pixel_aspect_y) != (1.0, 1.0):
        raise ValueError("Expected square pixels")
    if Fraction(r.fps, 1) / Fraction(str(r.fps_base)) != FPS:
        raise ValueError("Expected 25 fps")
    if (scene.frame_start, scene.frame_end, scene.frame_step) != (FIRST, LAST, 1):
        raise ValueError("Expected inclusive, consecutive preview frames 1–225")
    assert_portable()

    # Neither supersample nor simplify the authored setup. For the standard Ubuntu
    # runner, Cycles is explicitly on CPU; Eevee uses the Mesa software OpenGL path.
    r.threads_mode = "FIXED"
    r.threads = 4
    scene.cycles.device = "CPU"
    r.use_sequencer = False
    r.use_file_extension = True
    r.use_overwrite = True
    r.use_placeholder = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 15

    if mode == "preview":
        token = os.getenv("PREVIEW_ENGINE", "unselected")
        engines = {"eevee": EEVEE, "cycles": "CYCLES"}
        if token not in engines:
            raise ValueError("Preview requires review of the A/B comparison and an explicit engine")
        r.engine = engines[token]
    settings = scene_settings(scene)
    settings["cycles_device"] = "CPU"
    settings["eevee_device"] = "Mesa software GL on standard Ubuntu runner"
    settings["mode"] = mode
    settings["engine_ab_frames"] = AB_FRAMES if mode == "engine-ab" else None
    report.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if mode == "preview":
        r.filepath = str(frames / "frame_")
        bpy.ops.render.render(animation=True)
        return
    for engine, name in (("CYCLES", "cycles"), (EEVEE, "eevee")):
        r.engine = engine
        for frame in AB_FRAMES:
            scene.frame_set(frame)
            r.filepath = str(frames / f"{name}_{frame:04d}.png")
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    mode, frames, report = sys.argv[sys.argv.index("--") + 1 :]
    render(mode, Path(frames), Path(report))
