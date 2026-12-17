"""Draw only the locked, missing absolute ordinals in the original Cycles scene."""
from pathlib import Path
import sys
import bpy

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from assembly import check,frame_name
from minute_assembly import spans
from minute_render import audit
from minute_recovery import approved,guard,read_doc,verified_stage,part_frames


def run(tile,root,part):
    guard()
    approved(tile)
    scene=bpy.context.scene
    plan,preserved=verified_stage(tile,root)
    frames=root/"frames"
    check(Path(bpy.data.filepath).resolve()==(root/"scene"/"scene.blend").resolve(),"Unexpected open scene")
    expected_names={frame_name(n) for n in plan["saved_frames"]}
    check({p.name for p in frames.iterdir()} == expected_names,"Do not rerender a frame already saved")
    original,cuts=audit(scene)
    expected=read_doc(root/"scene"/"settings.json")
    for k in ("camera_cuts","frame_range","geometry","renderer","cycles","resolution","fps"):
        check(original[k]==expected[k],f"Blender config diverged: {k}")
    scene.render.filepath=str(frames/"frame_")
    for first,last in spans(part_frames(part,plan)):
        check(all(not (frames/frame_name(n)).exists() for n in range(first,last+1)),
              "Stop if any frame in this span already exists")
        scene.frame_start=1
        scene.frame_end=last
        scene.frame_start=first
        check((scene.frame_start,scene.frame_end)==(first,last),"Unexpected frame limits")
        scene.frame_set(first)
        active=next(c for n,c in reversed(cuts) if n<=first)
        check(scene.camera==active,"Wrong original camera at span start")
        print(f"Tile {tile}: recovery only, frames {first} through {last} inclusive",flush=True)
        check(bpy.ops.render.render(animation=True)=={"FINISHED"},"Recovery render stopped")


if __name__=="__main__":
    s,d,p=sys.argv[sys.argv.index("--")+1:]
    run(int(s),Path(d),int(p))
