"""One warmed, sealed still timing on the approved benchmark runner."""
import json
import os
from pathlib import Path
import sys
import time

import bpy

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from assembly import check,frame_info,write_json
from minute_assembly import digest
from minute_benchmark import BRANCH,FRAMES,REPO,PINNED,THRESHOLDS,authorize
from minute_render import audit

def run(mode,frame,label,out):
    scene=bpy.context.scene
    plan,cuts=audit(scene)
    source=Path(bpy.data.filepath)
    check(digest(source)==PINNED["scene_sha"] and digest(source.with_name("settings.json"))==PINNED["settings_sha"],
          "Unpinned original scene")
    frozen=json.loads(source.with_name("settings.json").read_text(encoding="utf-8"))
    for key in ("camera_cuts","frame_range","geometry","renderer","cycles","resolution","fps"):
        check(plan[key]==frozen[key],f"Changed approved scene settings: {key}")
    check(frame in FRAMES and label in THRESHOLDS and (label!="stress" or frame==938),"Unexpected benchmark trial")
    # Match the production animation timer at this absolute ordinal:
    # only the already audited render percentage and samples change in the untimed warmup.
    scene.frame_set(frame)
    active=next(camera for n,camera in reversed(cuts) if n<=frame)
    check(scene.camera==active,"Camera in frame didn't match the archived plan")
    check(scene.render.use_persistent_data and scene.render.threads==4,"Uncontrolled renderer")
    requested=THRESHOLDS[label]
    report=dict(frame=frame,trial=label,requested_threshold=requested,
                original_cycles=plan["cycles"],camera=active.name,scene_sha256=PINNED["scene_sha"],
                settings_sha256=PINNED["settings_sha"],size=[1920,1080],threads=4,
                device=scene.cycles.device,restart_per_trial=True,warmup_resolution=[480,270],
                warmup_samples=4,blender=bpy.app.version_string)
    if mode=="check":
        print(json.dumps(report))
        return
    authorize()
    check(mode=="timed" and out.is_dir() and not out.is_symlink(),"Invalid benchmark output")
    src=out/f"{label}_{frame:04d}.png"
    stats=out/f"{label}_{frame:04d}.json"
    check(not src.exists() and not stats.exists(),"Trial output exists")
    r=scene.render
    # Each independent process runs the identical 480x270, 4-sample baseline
    # warmup before restoring full production settings. Cache use is identical.
    r.resolution_percentage=25
    scene.cycles.samples=4
    warm=time.perf_counter_ns()
    check(bpy.ops.render.render(write_still=False)=={"FINISHED"},"Warmup failed")
    report["warmup_seconds"]=(time.perf_counter_ns()-warm)/1e9
    r.resolution_percentage=100
    scene.cycles.samples=64
    scene.cycles.adaptive_threshold=requested
    r.filepath=str(src)
    before=time.perf_counter_ns()
    check(bpy.ops.render.render(write_still=True)=={"FINISHED"},"Timed render failed")
    report["render_seconds"]=(time.perf_counter_ns()-before)/1e9
    report["effective_threshold"]=scene.cycles.adaptive_threshold
    report["frame_info"]=frame_info(src,frame)
    write_json(stats,report)
    print(f"{label} B{frame}: {report['render_seconds']:.3f} seconds")

if __name__=="__main__":
    mode,n,label,out=sys.argv[sys.argv.index("--")+1:]
    run(mode,int(n),label,Path(out))
