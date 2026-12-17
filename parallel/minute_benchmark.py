"""One-runner bench utilities. Inputs/outputs are exclusively original CI artwork."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from assembly import check,frame_info,write_json
from minute_assembly import digest,read_doc

REPO="akylbekovatayasanovich-png/Testst"
BRANCH="blender-benchmark"
BASE_RUN=49986398508
BASE_SHA="96fff9911802691c509677d8eb4230655399a8ff"
FLOW=".github/workflows/blender-minute-benchmark.yml"
MARKER="parallel/minute-benchmark-request.txt"
ALLOWED_PATHS={FLOW,MARKER,"parallel/minute_benchmark.py","parallel/minute_benchmark_render.py"}
PINNED={
    "scene_sha":"1756233257b3d9553b30fe485c30ff3d58c8ec1ff206a7b6ba03649c4e25a469",
    "settings_sha":"064db305c44a4b2b2722122d554e1c0777ca2bc95e2027dd6e3c5c5a37650703",
}
ARCHIVES=(
    (17085805216,"minute-scene", "38b54d950a603fdf998a2a9c405b43b7788e883c5e30e1a74de6f268f85e842e",
     {"scene.blend","settings.json","sha256.txt"}),
    (17085646831,"minute-sample-0","09de966934520cd6775fbb964169d896450f4bf656761f6fe52c1027ff88b787",
     {"frame_0008.png"}),
    (17085880701,"minute-sample-12","6228d0ddc2bbbcdbf3d2b89352befecbbe3c54630b116301d021afc1d8e352e0",
     {"frame_0938.png"}),
)
FRAMES=(8,9,938)
# Fresh process on one runner per trial; alternate order to limit warm/cold bias.
TRIALS=((8,"base"),(8,"tuned"),(9,"tuned"),(9,"base"),(938,"base"),(938,"tuned"),(938,"stress"))
THRESHOLDS={"base":.023,"tuned":.035,"stress":.050}
SIZE=(1920,1080)
CROPS={
    8: {"shoes_ball_seams_contact_shadow":(1140,690,90,188)},
    9: {"shoes_ball_seams_contact_shadow":(1140,690,90,188)},
    938: {"backboard_rim_net":(528,650,902,60),"balcony_witness_rails":(750,340,255,692)},
}
LIMIT={"ssim_min":.995,"psnr_db_min":40.0,"rgb_mae_max":1.5,"rgb_p99_abs_max":8,
       "temporal_abs_mae_max":1.5,"temporal_abs_p99_max":9,"median_speed_gain_min":.10}
FFMPEG=["ffmpeg","-hide_banner","-nostdin","-xerror"]


def authorize():
    check(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("GITHUB_REPOSITORY")==REPO
          and os.getenv("GITHUB_REF")==f"refs/heads/{BRANCH}","Approved GitHub Actions repository and benchmark branch required")


def run(args, **kwargs):
    return subprocess.run(args,check=True,**kwargs)


def gh(path):
    headers=("Accept: application/vnd.github+json\nAuthorization: Bearer "+os.environ["GH_TOKEN"]+"\n")
    return run(["curl","-fLsS","--retry","3","--retry-all-errors","--max-time","120",
                "--proto","=https","--proto-redir","=https","-H","@-",
                f"https://api.github.com/repos/{REPO}{path}"],input=headers.encode("ascii"),stdout=subprocess.PIPE).stdout


def verify_branch(head):
    check(re.fullmatch("[0-9a-f]{40}",head) is not None,"Invalid benchmark revision")
    run(["git","merge-base","--is-ancestor",BASE_SHA,head])
    data=run(["git","diff","--name-status","-z","--no-renames",BASE_SHA,head],stdout=subprocess.PIPE).stdout
    fields=data.decode("utf-8").split("\0")[:-1]
    check(len(fields)==2*len(ALLOWED_PATHS) and all(f=="A" for f in fields[::2])
          and set(fields[1::2])==ALLOWED_PATHS,"Benchmark branch changed an existing production file")
    check(Path(MARKER).read_bytes()==b"cycles-adaptive-benchmark-v1\n","Invalid benchmark request marker")


def fetch(ident,prefix,lock,members,archive,scene):
    rec=json.loads(gh(f"/actions/artifacts/{ident}"))
    check(rec["name"]==f"{prefix}-{BASE_RUN}" and not rec["expired"] and rec["digest"]=="sha256:"+lock
          and rec["workflow_run"]["id"]==BASE_RUN and rec["workflow_run"]["head_sha"]==BASE_SHA
          and 0<rec["size_in_bytes"]<32*1024**2,"Exact CI artifact not available")
    data=gh(f"/actions/artifacts/{ident}/zip")
    check(len(data)==rec["size_in_bytes"] and hashlib.sha256(data).hexdigest()==lock,"Original ZIP hash mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        items=z.infolist()
        check(len(items)==len(members) and {i.filename for i in items}==members
              and sum(i.file_size for i in items)<32*1024**2,"Unexpected ZIP contents")
        for i in items:
            if i.filename.startswith("frame_"):
                dst=archive/f"prior_{i.filename}"
            else:
                dst=scene/i.filename
            with dst.open("xb") as target:
                target.write(z.read(i))
    return dict(id=ident,name=rec["name"],sha256=lock)


def stage(root):
    authorize()
    verify_branch(os.environ["GITHUB_SHA"])
    base=json.loads(gh(f"/actions/runs/{BASE_RUN}"))
    check((base["id"],base["head_sha"],base["head_branch"],base["path"],base["repository"]["full_name"])==
          (BASE_RUN,BASE_SHA,"blender-court-test",".github/workflows/blender-minute.yml",REPO),
          "Unrelated input workflow")
    scene=root/"scene"
    archive=root/"comparison"
    scene.mkdir(parents=True,exist_ok=False)
    archive.mkdir()
    with ThreadPoolExecutor(max_workers=3) as pool:
        table=list(pool.map(lambda a:fetch(*a,archive,scene),ARCHIVES))
    check(digest(scene/"scene.blend")==PINNED["scene_sha"]
          and digest(scene/"settings.json")==PINNED["settings_sha"],"Production .blend/settings changed")
    host={"platform":platform.platform(),"machine":platform.machine(),"cpu_count":os.cpu_count()}
    if Path("/proc/cpuinfo").exists():
        raw=Path("/proc/cpuinfo").read_text(encoding="utf-8")
        host["cpu_model"]=next((l.split(":",1)[1].strip() for l in raw.splitlines() if l.startswith("model name")),None)
    host["ffmpeg"]=run(["ffmpeg","-version"],stdout=subprocess.PIPE,text=True).stdout.splitlines()[0]
    host["base_run"]=BASE_RUN
    host["base_revision"]=BASE_SHA
    host["archives"]=table
    write_json(root/"input-lock.json",host)


def trial(root):
    authorize()
    source=root/"scene"/"scene.blend"
    proof=root/"comparison"
    start=time.monotonic()
    for n,label in TRIALS:
        # Opt out of the exploratory third point if it could consume the
        # bounded job envelope. The six paired timings remain mandatory.
        if label=="stress":
            last_seconds=read_doc(proof/"base_0938.json")["render_seconds"]
            elapsed=(time.monotonic()-start)/60
            if elapsed>54 or last_seconds>660:
                skip={"status":"skipped","reason":"preserve benchmark budget",
                      "pair_elapsed_minutes":elapsed,"B938_baseline_seconds":last_seconds}
                write_json(root/"exploratory-skipped.json",skip)
                print(skip,flush=True)
                break
        # Reopen exact immutable scene in a new process each time. No ambient
        # procedural edits, and all trials execute serially on the same worker.
        run(["xvfb-run","-a","-s","-screen 0 1920x1080x24","blender","--disable-autoexec","-b",str(source),
             "--threads","4","--python-exit-code","1","--python",str(ROOT/"minute_benchmark_render.py"),
             "--","timed",str(n),label,str(proof)])


def raw_rgb(path):
    buf=run(FFMPEG+["-v","error","-i",str(path),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],
            stdout=subprocess.PIPE).stdout
    check(len(buf)==math.prod(SIZE)*3,"Expected full-resolution RGB8 image")
    return buf


def magnitudes(arr,temporal=False):
    hist=[0]*(511 if temporal else 256)
    total=0
    peak=0
    for v in arr:
        i=abs(v)
        hist[i]+=1
        total+=i
        peak=max(peak,i)
    count=sum(hist)
    check(count>0,"Empty metric")
    def percentile(q):
        target=math.ceil(q*count)
        cum=0
        for i,h in enumerate(hist):
            cum+=h
            if cum>=target:return i
        raise ValueError("Invalid percentile")
    return {"mae":total/count,"abs_p95":percentile(.95),"abs_p99":percentile(.99),
            "abs_p999":percentile(.999),"max_abs":peak,
            "fraction_over_8":sum(hist[9:])/count}


def compare(p,q,crop=None):
    # Keep the source encoded RGB for scores, not chroma-subsampled YUV.
    head="[0:v]format=gbrp"
    tail="[1:v]format=gbrp"
    if crop is not None:
        c=":".join(map(str,crop))
        head+=f",crop={c}"
        tail+=f",crop={c}"
    graph=head+"[a];"+tail+"[b];[a]split[a1][a2];[b]split[b1][b2];"
    graph+="[a1][b1]ssim[s];[a2][b2]psnr[p]"
    proc=run(FFMPEG+["-v","info","-i",str(p),"-i",str(q),"-filter_complex",graph,
                      "-map","[s]","-map","[p]","-frames:v:0","1","-frames:v:1","1","-f","null","-"],
             stderr=subprocess.PIPE,text=True)
    matches=re.findall(r"\b(?:All|average):([\d.]+|inf)",proc.stderr)
    check(len(matches)==2,"Incomplete image comparison")
    # Order of two filters' summary lines is unspecified.
    ssim=re.search(r"\bAll:([\d.]+)",proc.stderr)
    psnr=re.search(r"\baverage:([\d.]+|inf)",proc.stderr)
    return {"ssim":float(ssim.group(1)),"psnr_db":float(psnr.group(1)) if psnr.group(1)!="inf" else "infinite"}


def assess(root):
    folder=root/"comparison"
    measures={}
    rgb={}
    skip=root/"exploratory-skipped.json"
    actual_trials=TRIALS[:-1] if skip.exists() else TRIALS
    for n,label in actual_trials:
        p=folder/f"{label}_{n:04d}.png"
        t=read_doc(folder/f"{label}_{n:04d}.json")
        check(t["frame"]==n and t["trial"]==label and t["scene_sha256"]==PINNED["scene_sha"]
              and t["settings_sha256"]==PINNED["settings_sha"] and t["frame_info"]==frame_info(p,n)
              and t["requested_threshold"]==THRESHOLDS[label]
              and abs(t["effective_threshold"]-THRESHOLDS[label])<1e-6
              and t["blender"].startswith("5.3.1") and t["threads"]==4
              and t["original_cycles"]["samples"]==64 and t["original_cycles"]["use_denoising"]
              and t["device"]=="CPU" and t["restart_per_trial"]
              and 0<t["warmup_seconds"]<=900 and 0<t["render_seconds"]<=1800,
              "Inconsistent bench trial")
        measures[n,label]=(p,t)
        rgb[n,label]=raw_rgb(p)
    prior={}
    for n in (8,938):
        archived=folder/f"prior_frame_{n:04d}.png"
        prior[n]=dict(info=frame_info(archived,n),metrics=compare(archived,measures[n,"base"][0]))
    rows=[]
    gains=[]
    for n in FRAMES:
        base,bt=measures[n,"base"]
        for label in (("tuned","stress") if n==938 and not skip.exists() else ("tuned",)):
            tune,tt=measures[n,label]
            diff=magnitudes(a-b for a,b in zip(rgb[n,"base"],rgb[n,label],strict=True))
            pics={"full":compare(base,tune), **{k:compare(base,tune,c) for k,c in CROPS[n].items()}}
            counters={
                "threshold_savings":1-tt["render_seconds"]/bt["render_seconds"],
                "full_rgb_difference":diff,"appearance_metrics":pics,
                "spatial_gate":all(v["ssim"]>=LIMIT["ssim_min"] and
                    (v["psnr_db"]=="infinite" or v["psnr_db"]>=LIMIT["psnr_db_min"]) for v in pics.values())
                    and diff["mae"]<=LIMIT["rgb_mae_max"] and diff["abs_p99"]<=LIMIT["rgb_p99_abs_max"],
            }
            rows.append(dict(frame=n,profile=label,baseline_seconds=bt["render_seconds"],
                             candidate_seconds=tt["render_seconds"],**counters))
            if label=="tuned":gains.append(counters["threshold_savings"])
    b0,b1=rgb[8,"base"],rgb[9,"base"]
    t0,t1=rgb[8,"tuned"],rgb[9,"tuned"]
    temporal=magnitudes(((d-c)-(b-a) for a,b,c,d in zip(b0,b1,t0,t1,strict=True)),temporal=True)
    temporal.update(frames=[8,9],passed=temporal["mae"]<=LIMIT["temporal_abs_mae_max"]
                    and temporal["abs_p99"]<=LIMIT["temporal_abs_p99_max"])
    baseline_stable=all(row["metrics"]["ssim"]>=.995 for row in prior.values())
    candidate_metrics_pass=all(r["spatial_gate"] for r in rows if r["profile"]=="tuned") and temporal["passed"]
    median=statistics.median(gains)
    worthwhile=median>=LIMIT["median_speed_gain_min"]
    doc=dict(status="measurement-only-never-changes-production",folded_run=BASE_RUN,source_identity=PINNED,
             runner=read_doc(root/"input-lock.json"),trial_order=[list(t) for t in actual_trials],
             restarted_per_trial=True,presets=THRESHOLDS,quality_limits=LIMIT,
             trials=[t for _,t in measures.values()],comparison=rows,temporal_residual=temporal,
             archived_baseline=prior,original_matches_archive=baseline_stable,
             candidate_metrics_pass=candidate_metrics_pass,median_tuned_speed_gain=median,
             review_advice="inspect full stills before wider regression and adoption"
                           if baseline_stable and candidate_metrics_pass and worthwhile
                           else "retain current production settings; inspect outliers",
             strong_threshold_scope=(read_doc(skip) if skip.exists()
                                     else "one exploratory frame; no speed or quality adoption implied"))
    write_json(folder/"benchmark-report.json",doc)
    print(json.dumps({"median_tuned_speed_gain":median,"candidate_metrics_pass":candidate_metrics_pass,
                      "original_matches_archive":baseline_stable,"recommendation":doc["review_advice"]},indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("stage","trial","assess"))
    p.add_argument("root",type=Path)
    a=p.parse_args()
    {"stage":stage,"trial":trial,"assess":assess}[a.mode](a.root)

if __name__=="__main__":
    main()
