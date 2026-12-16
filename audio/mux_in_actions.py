"""Opt-in CI step AFTER the validated silent preview, before the optional artifact upload.
It never changes the original preview, its validation.json or its checksum.
"""
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import foley


def quality(meta):
    streams=meta['streams']
    if len(streams)!=2 or [s['codec_type'] for s in streams]!=['video','audio']:
        raise ValueError('Expected one video and one audio stream')
    v,a=streams
    if (v['codec_name'],v['width'],v['height'],Fraction(v['avg_frame_rate']),int(v['nb_read_frames'])) != (
            'h264',1920,1080,25,225):
        raise ValueError('Video format changed')
    if (a['codec_name'],int(a['sample_rate']),a['channels'])!=('aac',48000,2):
        raise ValueError('Unexpected audio format')
    for stream in streams:
        if Fraction(stream['start_time'])!=0:
            raise ValueError('Expected stream to start at t=0')
        if abs(Fraction(stream['duration'])-9)>Fraction(1,48_000):
            raise ValueError('Unexpected running time')
    return dict(video=v['codec_name'],fps=25,frames=225,audio='AAC 48 kHz stereo',duration=9)


def digest(file):
    h=sha256()
    with file.open('rb') as f:
        for buf in iter(lambda:f.read(65536),b''):
            h.update(buf)
    return h.hexdigest()


def main():
    if not foley.on_selected_runner() or not os.environ.get('RUNNER_TEMP'):
        raise SystemExit('Only the selected GitHub Actions runner may render the soundtrack.')
    base=Path(os.environ['RUNNER_TEMP']).resolve()
    root=base/'blender-regression'
    work=root/'work'
    out=root/'deliver'
    video=out/'preview.mp4'
    wav=work/'foley.wav'
    mix=out/'preview_foley.mp4'
    report=out/'validation_foley.json'
    validation=out/'validation.json'
    if any(p.is_symlink() or p.resolve()!=p for p in (root,work,out,video,validation,wav,mix,report)):
        raise ValueError('Unexpected symlink or path')
    if mix.exists() or report.exists():
        raise FileExistsError('A mix already exists')
    vmeta=json.loads(validation.read_text(encoding='utf-8'))
    if (vmeta['status']!='technical-checks-passed' or vmeta['source_commit']!=os.environ['GITHUB_SHA']
        or not any(e['name']==video.name and e['sha256']==digest(video) for e in vmeta['original_outputs'])):
        raise ValueError('Silent preview not verified for this commit')
    subprocess.run([sys.executable,str(Path(__file__).with_name('foley.py')),'--output',str(wav)],check=True)
    ffmpeg=['ffmpeg','-hide_banner','-nostdin','-v','error','-xerror']
    subprocess.run(ffmpeg+['-n','-i',str(video),'-i',str(wav),
                            '-map','0:v:0','-map','1:a:0','-map_metadata','-1','-map_chapters','-1',
                            '-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-ac','2',
                            '-movflags','+faststart',str(mix)],check=True)
    decoded=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_streams',
                                               '-of','json',str(mix)],text=True))
    qa=quality(decoded)
    subprocess.run(ffmpeg+['-i',str(mix),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)
    checks=dict(status='technical-only',source_commit=vmeta['source_commit'],silent_source_sha256=digest(video),
                mix_sha256=digest(mix),format=qa,
                foley=json.loads(wav.with_suffix('.json').read_text(encoding='utf-8')),
                review='Playback, synchronization and visual quality require human review')
    report.write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
