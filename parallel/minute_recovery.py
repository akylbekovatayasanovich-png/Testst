"""Recovery of missing frames only, preserving immutable production provenance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from assembly import canonical,check,frame_info,frame_name,write_json
from minute_assembly import digest,identity,indices,inspect,read_doc,restore,seal,contract

REPO="akylbekovatayasanovich-png/Testst"
BRANCH="blender-recovery-last10"
BASE_RUN=49986398508
BASE_SHA="96fff9911802691c509677d8eb4230655399a8ff"
SCENE_ID=17085805216
SCENE_ZIP="38b54d950a603fdf998a2a9c405b43b7788e883c5e30e1a74de6f268f85e842e"
SCENE_SHA="1756233257b3d9553b30fe485c30ff3d58c8ec1ff206a7b6ba03649c4e25a469"
SETTINGS_SHA="064db305c44a4b2b2722122d554e1c0777ca2bc95e2027dd6e3c5c5a37650703"
FLOW=".github/workflows/blender-minute-recovery.yml"
MARKER="parallel/minute-recovery-request.txt"
SOURCES={FLOW,MARKER,"parallel/minute_recovery.py","parallel/minute_recovery_render.py"}
UNTOUCHABLE=set(range(20))-{10}
# tile -> original failed job ID, exact rescue artifact ID, ZIP SHA, bytes, verified frame count
LOCK={10:(154080242229,17135640448,"eeb9c3bd8fc8c4a9e30549547b6011d78ae76ec57aac1aae24fecfc0ca9dad84",160358611,62)
}
assert set(LOCK).isdisjoint(UNTOUCHABLE) and set(LOCK)|UNTOUCHABLE==set(range(20))


PARTS=[list(range(813,818)),list(range(818,822)),list(range(822,826))]

def part_frames(part,plan):
    check(type(part) is int and part in range(3),"Bad partition")
    check(sum(PARTS,[])==plan["missing_frames"],"Partitions differ from missing frames")
    return PARTS[part]

def export_part():
    guard()
    part=int(os.environ["PART"])
    tmp=Path(os.environ["RUNNER_TEMP"])
    plan,_=verified_stage(10,tmp/"recover")
    ids=part_frames(part,plan)
    frames=tmp/"recover"/"frames"
    check({p.name for p in frames.iterdir()}=={frame_name(n) for n in plan["saved_frames"]+ids},"Unexpected frame set")
    out=tmp/"part10-output"
    out.mkdir()
    rows=[frame_info(frames/frame_name(n),n) for n in ids]
    for n in ids: shutil.copyfile(frames/frame_name(n),out/frame_name(n))
    write_json(out/"partition.json",{"part":part,"plan":plan,"frames":rows})

def import_parts():
    guard()
    tmp=Path(os.environ["RUNNER_TEMP"])
    root=tmp/"recover"
    plan,_=verified_stage(10,root)
    src=tmp/"part10-input"
    names=[f"minute-recovery10-part-{i}-{os.environ['GITHUB_RUN_ID']}" for i in range(3)]
    check({p.name for p in src.iterdir()}==set(names),"Missing or extra partition")
    frames=root/"frames"
    check({p.name for p in frames.iterdir()}=={frame_name(n) for n in plan["saved_frames"]},"Saved base changed")
    for part,name in enumerate(names):
        folder=src/name
        ids=part_frames(part,plan)
        check({p.name for p in folder.iterdir()}=={"partition.json",*(frame_name(n) for n in ids)},"Bad partition contents")
        rows=[frame_info(folder/frame_name(n),n) for n in ids]
        check(read_doc(folder/"partition.json")=={"part":part,"plan":plan,"frames":rows},"Partition metadata differs")
        for n in ids:
            dest=frames/frame_name(n)
            check(not dest.exists(),"Duplicate or preserved frame overwrite")
            shutil.copyfile(folder/frame_name(n),dest)


def approved(tile):
    check(type(tile) is int and tile in LOCK,"Tile never authorized for separate recovery")
    return LOCK[tile]


def guard():
    check(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("GITHUB_REPOSITORY")==REPO
          and os.getenv("GITHUB_REF")==f"refs/heads/{BRANCH}","Recovery is restricted to the authorized repo and branch")
    check(os.environ["GITHUB_RUN_ID"]!=str(BASE_RUN) and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
          "Separate initial recovery run only; use checkpoints/replan before any repeat")


def run(args,**kw):
    return subprocess.run(args,check=True,**kw)


def producer():
    return {"run":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"],"attempt":1,"branch":BRANCH}


def tree():
    revision=os.environ["GITHUB_SHA"]
    check(re.fullmatch("[a-f0-9]{40}",revision) is not None,"Bad revision")
    run(["git","merge-base","--is-ancestor",BASE_SHA,revision])
    diff=run(["git","diff","--name-status","-z","--no-renames",BASE_SHA,revision],
             stdout=subprocess.PIPE).stdout.decode("utf-8").split("\0")[:-1]
    check(len(diff)==8 and set(diff[::2])=={"A"} and set(diff[1::2])==SOURCES,
          "A frozen production component was modified")
    check(Path(MARKER).read_bytes()==b"recover-49986398508-last10-parallel-v1\n","Incorrect request marker")


def gh(path,out=None):
    headers=("Accept: application/vnd.github+json\nAuthorization: Bearer "+os.environ["GH_TOKEN"]+"\n")
    cmd=["curl","-fLsS","--retry","3","--retry-all-errors","--max-time","240",
         "--proto","=https","--proto-redir","=https","-H","@-",f"https://api.github.com/repos/{REPO}{path}"]
    if out is not None:cmd.extend(["-o",str(out)])
    return run(cmd,input=headers.encode("ascii"),stdout=subprocess.PIPE).stdout


def failed(tile):
    job_id,*_=approved(tile)
    workflow=json.loads(gh(f"/actions/runs/{BASE_RUN}"))
    check((workflow["id"],workflow["head_sha"],workflow["head_branch"],workflow["path"],workflow["run_attempt"],
           workflow["repository"]["full_name"])==(BASE_RUN,BASE_SHA,"blender-court-test",
               ".github/workflows/blender-minute.yml",1,REPO),"Original workflow/run attempt changed")
    job=json.loads(gh(f"/actions/jobs/{job_id}"))
    check((job["id"],job["run_id"],job["name"],job["status"],job["conclusion"])==
          (job_id,BASE_RUN,f"render ({tile})","completed","failure"),"Original job not failed; never duplicate it")
    steps={s["name"]:s["conclusion"] for s in job["steps"]}
    check(steps.get("Finish the assigned absolute frame range without rerendering verified frames") in
          ("failure","timed_out","cancelled") and
          steps.get("After a failure, rescue only complete PNGs in the authorized range")=="success" and
          steps.get("Keep a same-run recovery checkpoint for a failed-job retry")=="success",
          "Expected established sealed rescue after original render timeout")
    outputs=json.loads(gh(f"/actions/runs/{BASE_RUN}/artifacts?per_page=100&name=minute-tile-{tile}-{BASE_RUN}"))
    check(not any(x["name"]==f"minute-tile-{tile}-{BASE_RUN}" for x in outputs["artifacts"]),
          "An encoded original tile already exists; do not rerender it")
    return job_id


def unpack(artifact_id, name, lock, root, allowed, max_bytes, exact_size=None, count=None):
    rec=json.loads(gh(f"/actions/artifacts/{artifact_id}"))
    bytes_count=rec["size_in_bytes"]
    check(rec["id"]==artifact_id and rec["name"]==name and not rec["expired"] and
          rec["digest"]=="sha256:"+lock and rec["workflow_run"]["id"]==BASE_RUN and
          rec["workflow_run"]["head_sha"]==BASE_SHA and 0<bytes_count<=max_bytes and
          (exact_size is None or exact_size==bytes_count),"An original artifact differs from the frozen lock")
    root.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        archive=Path(tmp)/"artifact.zip"
        gh(f"/actions/artifacts/{artifact_id}/zip",archive)
        check(archive.stat().st_size==bytes_count and digest(archive)==lock,"Invalid downloaded original artifact bytes")
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist()
            names={e.filename for e in entries}
            check(len(entries)==len(names) and all(n in allowed for n in names) and
                  (names==allowed if count is None else len(names)==count+1 and "manifest.json" in names),
                  "Archive has unexpected files or frame count")
            check(sum(e.file_size for e in entries)<=max_bytes,"Excess archive data")
            for e in entries:
                check(not stat.S_ISLNK(e.external_attr>>16) and e.file_size>0,"Nonregular or empty ZIP member")
                with z.open(e) as stream,(root/e.filename).open("xb") as dest:
                    shutil.copyfileobj(stream,dest)


def scene_identity(scene):
    j=identity(scene,BASE_SHA,str(BASE_RUN))
    check(j["scene_sha256"]==SCENE_SHA and j["settings_sha256"]==SETTINGS_SHA,"Wrong frozen scene or settings")
    return j


def split(tile, rows):
    *_,expected=approved(tile)
    all_frames=set(indices(tile))
    saved=[item["frame"] for item in rows]
    check(len(saved)==expected and all(type(n) is int for n in saved)
          and saved==sorted(set(saved)) and set(saved)<=all_frames,"Rescue count or ordinals differ from frozen lock")
    missing=sorted(all_frames-set(saved))
    check(missing==list(range(813,826)),"Unexpected missing ordinals for tail recovery")
    return saved,missing


def stage(tile,root):
    guard()
    tree()
    job_id=failed(tile)
    _,artifact_id,sha,size,count=approved(tile)
    scene,source,output=[root/k for k in ("scene","rescued","frames")]
    unpack(SCENE_ID,f"minute-scene-{BASE_RUN}",SCENE_ZIP,scene,
           {"scene.blend","settings.json","sha256.txt"},64*1024**2)
    j=scene_identity(scene)
    unpack(artifact_id,f"minute-rescue-{tile}-{BASE_RUN}",sha,source,
           {"manifest.json",*(frame_name(n) for n in indices(tile))},260*1024**2,exact_size=size,count=count)
    rows=read_doc(source/"manifest.json")["frames"]
    saved,missing=split(tile,rows)
    check(restore(j,tile,source,output)==len(saved),"Original restore validator disagreed")
    plan={"schema":"minute-missing-only-v1","identity":j,"tile":tile,"base_job":job_id,
          "rescue_artifact_id":artifact_id,"rescue_zip_sha256":sha,
          "rescue_manifest_sha256":digest(source/"manifest.json"),
          "saved_frames":saved,"missing_frames":missing,"producer":producer()}
    write_json(root/"plan.json",plan)
    print(f"Tile {tile}: saved {len(saved)}, missing {len(missing)}, exact missing ordinals: {missing}")


def verified_stage(tile,root):
    scene=root/"scene"
    plan=read_doc(root/"plan.json")
    job,artifact,sha,_,_=approved(tile)
    j=scene_identity(scene)
    data=read_doc(root/"rescued"/"manifest.json")
    rows=data.pop("frames")
    saved,missing=split(tile,rows)
    check(canonical(data)==canonical(contract(j,tile,"rescue")) and plan["identity"]==j and
          plan["producer"]==producer() and plan["tile"]==tile and plan["base_job"]==job and
          plan["rescue_artifact_id"]==artifact and plan["rescue_zip_sha256"]==sha and
          plan["rescue_manifest_sha256"]==digest(root/"rescued"/"manifest.json") and
          plan["saved_frames"]==saved and plan["missing_frames"]==missing,"Staged inputs changed")
    for row in rows:
        n=row["frame"]
        check(frame_info(root/"frames"/frame_name(n),n)==row,f"Preserved frame {n} changed")
    return plan,rows


def finish(tile,root,out):
    guard()
    plan,preserved=verified_stage(tile,root)
    seal(plan["identity"],tile,root/"frames",out)
    final=read_doc(out/"manifest.json")
    verify_rows(plan,preserved,final["frames"])
    write_json(out/"recovery-receipt.json",dict(plan,preserved=preserved,tile_manifest_sha256=digest(out/"manifest.json"),
                                       tile_mp4_sha256=digest(out/"tile.mp4")))
    print(f"Repaired only {len(plan['missing_frames'])} missing frames for tile {tile}")


def verify_rows(plan,preserved,rows):
    tile=plan["tile"]
    saved,missing=split(tile,preserved)
    nums=[r["frame"] for r in rows]
    check(nums==list(indices(tile)) and plan["saved_frames"]==saved and plan["missing_frames"]==missing,
          "Recovered tile did not preserve exact original range/partition")
    by_frame={r["frame"]:r for r in rows}
    for inrow in preserved:
        n=inrow["frame"]
        check(inrow=={k:by_frame[n][k] for k in ("frame","file","bytes","sha256")},
              f"Previously saved frame {n} differs")


def verify_artifact(tile,scene,folder,recovery_run,recovery_commit):
    """Verify extracted recovery and save its sidecar separately before standard join."""
    job,artifact,sha,_,_=approved(tile)
    r=read_doc(folder/"recovery-receipt.json")
    m=read_doc(folder/"manifest.json")
    j=scene_identity(scene)
    check({f.name for f in folder.iterdir()}=={"manifest.json","tile.mp4","recovery-receipt.json"} and
          r["schema"]=="minute-missing-only-v1" and r["identity"]==j and r["tile"]==tile and r["base_job"]==job and
          r["rescue_artifact_id"]==artifact and r["rescue_zip_sha256"]==sha and
          r["producer"]=={"run":recovery_run,"commit":recovery_commit,"attempt":1,"branch":BRANCH} and
          r["tile_manifest_sha256"]==digest(folder/"manifest.json") and r["tile_mp4_sha256"]==digest(folder/"tile.mp4"),
          "Wrong recovery receipt or artifact")
    rows,video=m.pop("frames"),m.pop("video")
    check(canonical(m)==canonical(contract(j,tile,"chunk")),"Changed original render provenance")
    verify_rows(r,r["preserved"],rows)
    observed,decoded=inspect(folder/"tile.mp4",len(indices(tile)))
    check(video==observed and decoded==[x["yuv420p_sha256"] for x in rows],"Recovered tile decode mismatch")
    print(f"Verified old provenance plus actual recovery receipt on {tile}; preserve recovery-receipt.json beside final report")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("stage","recheck","seal","verify"))
    p.add_argument("tile",type=int)
    p.add_argument("args",nargs="*")
    a=p.parse_args()
    if a.action=="stage":stage(a.tile,Path(a.args[0]))
    elif a.action=="recheck":
        guard()
        failed(a.tile)
    elif a.action=="seal":finish(a.tile,*map(Path,a.args))
    else:
        scene,folder,r,c=a.args
        verify_artifact(a.tile,Path(scene),Path(folder),r,c)


if __name__=="__main__":
    main()
