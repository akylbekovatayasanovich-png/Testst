"""Run only on the authorized public repository; never reads reference assets."""
import json
import os
from pathlib import Path
import sys
import bpy

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scripts'/'blender_ci'))
from render import assert_portable, scene_settings, EEVEE

def run(command, out, window):
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REPOSITORY')!='akylbekovatayasanovich-png/Testst':
        raise SystemExit('This renderer is restricted to the selected Actions repository.')
    if bpy.app.version[:3]!=(5,3,1): raise SystemExit('Wrong Blender version')
    options={'eevee':EEVEE,'cycles':'CYCLES'}
    engine=os.environ.get('PREVIEW_ENGINE')
    if engine not in options: raise SystemExit('Select an engine after visual comparison.')
    s=bpy.context.scene; r=s.render
    assert_portable()
    if (s.frame_start,s.frame_end,s.frame_step,r.fps,r.fps_base,r.resolution_x,r.resolution_y,r.resolution_percentage)!=(1,225,1,25,1.0,1920,1080,100):
        raise ValueError('Unexpected test-scene format')
    r.engine=options[engine]
    r.use_sequencer=False
    r.threads_mode='FIXED'; r.threads=4
    r.use_file_extension=True; r.use_overwrite=False; r.use_placeholder=False
    r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGB'; r.image_settings.color_depth='8'
    s.cycles.device='CPU'
    s.cycles.samples=64
    s.cycles.use_adaptive_sampling=True
    s.cycles.adaptive_threshold=.023
    s.cycles.use_denoising=True
    if r.engine=='CYCLES':
        r.use_persistent_data=True
    if command=='plan':
        settings=scene_settings(s)
        settings.update(mode='preview', parallel_shards=20, renderer='Blender 5.3.1', selected_engine=engine)
        out.write_text(json.dumps(settings,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    elif command=='render':
        first,last=window
        if not (1<=first<=last<=225 and 11<=last-first+1<=12):
            raise ValueError('Unexpected shard range')
        if any(out.iterdir()): raise ValueError('Shard output must start empty')
        s.frame_start=first; s.frame_end=last
        s.frame_set(first)
        r.filepath=str(out/'frame_')
        bpy.ops.render.render(animation=True)
    else:
        raise ValueError('Invalid mode')
if __name__=='__main__':
    mode,path,*bounds=sys.argv[sys.argv.index('--')+1:]
    run(mode,Path(path),tuple(map(int,bounds)))
