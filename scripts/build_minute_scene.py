"""One minute of original, editable 3D animation; builder performs no rendering."""
from argparse import ArgumentParser
from pathlib import Path
from math import pi, sin, cos
import json, sys
import bpy
from mathutils import Vector
HERE = Path(__file__).resolve().parent
for local in (HERE.parent, HERE):
    sys.path.insert(0,str(local))
import build_test_scene as base
import court
from character.actor import Mesh, build_actor, expression, set_sun
import minute_art
import minute_acting
import minute_cameras
import minute_fx

def alternate_player():
    a=build_actor('Juniors club reporter',palette={
        'Fleece':('ffda60','f4a529','cb642a'),
        'Hem':('ffe077','df8e27','9d5221'),
        'Lining':('eeb455','c37b39','803c31'),
        'Stitch':('fff1af','f7c143','bb7833'),
        'Tab':('d8ad7b','a36a4d','653c40'),
        'Indigo':('687871','485e5c','2d384b')})
    # Sculpted swept hair and separated ribboned bunches, all bent with the head.
    hair=Mesh()
    hair.loft([(0,.075,z,rx,ry) for z,rx,ry in [(1.402,.236,.234),(1.472,.306,.276),
      (1.570,.316,.288),(1.652,.296,.257),(1.718,.252,.209),(1.774,.193,.143),
      (1.805,.094,.072),(1.814,.025,.022)]],'Tab','head',42,.94)
    for sign in (-1,1):
        s=sign
        hair.tube([(s*.49,.11,1.43),(s*.51,.11,1.55),(s*.46,.102,1.665),(s*.378,.070,1.703),(s*.285,.043,1.677)], [.049,.078,.091,.081,.057],'Tab','head',16)
        for line in range(3):
            q=.006*line
            hair.tube([(s*(.50+q),.038-q,1.47+q),(s*(.506+q),.021-q,1.55+q),(s*(.468+q),.020-q,1.63+q),(s*(.397+q),.006-q,1.68+q)],.003,'Details','head',8)
        hair.tube([(s*.309,.035,1.600),(s*.309,.035,1.659),(s*.307,.035,1.705)],.025,'Stitch','head',12)
    for i in range(7):
        u=i/6
        hair.tube([(x,y,z) for x,y,z in [(-.274+u*.45,-.138,1.675),(-.218+u*.46,-.195,1.703),(-.107+u*.31,-.192,1.76),(.022+u*.205,-.133,1.797)]],.008,'Tab','head',10)
    hair.create(a,'Ribboned swept hair',1,.005)
    a['rig'].scale=(.74,)*3
    return a

def dress_witness(a):
    rig=a['rig']
    previous_scale=rig.scale.copy()
    rig.scale=(1.,1.,1.)
    bpy.context.view_layer.update()
    # Original gingham material, mapped in undeformed garment coordinates.
    mat=a['materials']['Fleece']
    nodes=mat.node_tree.nodes; links=mat.node_tree.links
    uv=nodes.new('ShaderNodeTexCoord')
    stripes=[]
    for direction in ('X','Z'):
        w=nodes.new('ShaderNodeTexWave'); w.wave_type='BANDS'
        w.bands_direction=direction; w.wave_profile='SAW'
        w.inputs['Scale'].default_value=6.7 if direction=='X' else 9
        links.new(uv.outputs['Generated'],w.inputs['Vector'])
        threshold=nodes.new('ShaderNodeMath'); threshold.operation='LESS_THAN'
        threshold.inputs[1].default_value=.23
        links.new(w.outputs['Fac'],threshold.inputs[0]); stripes.append(threshold)
    merge=nodes.new('ShaderNodeMath'); merge.operation='ADD'
    for i,q in enumerate(stripes): links.new(q.outputs[0],merge.inputs[i])
    plaid=nodes.new('ShaderNodeMixRGB'); plaid.blend_type='MULTIPLY'
    plaid.inputs[2].default_value=(.62,.47,.25,1)
    links.new(merge.outputs[0],plaid.inputs[0])
    links.new(nodes['Printed values'].outputs[0],plaid.inputs[1])
    for dst in (nodes['Pigment'].inputs['Color'],nodes['Bounce'].inputs['Color']):
        links.new(plaid.outputs[0],dst)
    # Rebuild the beanie as a weighted mesh so it follows the head and not just
    # the actor object origin. The fasteners and vest badges are owned designs.
    for old in tuple(bpy.data.objects):
        if old.parent==a['rig'] and (old.name.startswith('Witness ribbed knit cap') or old.name.startswith('Vertical cap stitch')):
            bpy.data.objects.remove(old,do_unlink=True)
    cap=Mesh()
    cap.loft([(0,-.005,z,r,r*.94) for z,r in [(1.596,.307),(1.62,.318),(1.65,.316),(1.673,.293),(1.738,.253),(1.784,.196),(1.81,.104),(1.817,.034)]],
              'Indigo','head',48,.94)
    for i in range(28):
        angle=i*2*pi/28
        cap.tube([((r+.002)*cos(angle),-.005+(r+.002)*sin(angle)*.94,z) for z,r in
            [(1.603,.313),(1.621,.319),(1.652,.315),(1.671,.294)]],.003,'Selvage','head',8)
    cap.create(a,'Fitted knit cap',1,.005)
    badge=Mesh()
    for x,z,c in ((-.085,.82,'Tab'),(.093,.85,'Hem'),(.126,.824,'Indigo')):
        badge.tube([(x,-.190,z-.023),(x,-.197,z),(x+.006,-.191,z+.017)],.012,c,'thorax',12)
    badge.create(a,'Club fasteners',1,.002)
    rig.scale=previous_scale
    bpy.context.view_layer.update()
    return a

def build(path, settings=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.frame_start=1; scene.frame_end=1500; scene.frame_step=1
    scene.render.fps=25; scene.render.fps_base=1.
    scene.render.resolution_x=1920; scene.render.resolution_y=1080; scene.render.resolution_percentage=100
    scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1
    scene.render.image_settings.file_format='PNG'; scene.render.image_settings.color_mode='RGB'
    scene.render.film_transparent=False
    scene.render.engine='CYCLES'; scene.cycles.device='CPU'
    scene.cycles.samples=64; scene.cycles.use_adaptive_sampling=True; scene.cycles.use_denoising=True
    scene.cycles.adaptive_threshold=.023
    scene.view_settings.view_transform='Standard'
    scene.view_settings.exposure=.18; scene.view_settings.gamma=1
    court.court(); court.lighting(scene)
    minute_art.build(scene)
    ball=court.ball()
    base.animate_ball(ball); base.dust_puffs()
    hero=build_actor()
    set_sun(hero,(-.65,-.57,.50))
    from acting import animate_actor
    opening=animate_actor(hero['rig'],ball,start=1,end=225,radius=.134,audit=True)
    for frame,blink,effort,smile,look in [(1,0,.06,.27,.18),(34,0,.07,.25,.23),(36,1,.08,.25,.22),(39,0,.06,.24,.25),(137,0,.12,.19,.45),(193,0,.24,.13,.52),(207,0,.48,.04,.38),(213,0,.87,-.08,.34),(218,0,.74,.06,.46),(225,0,.50,.09,.52)]:
        expression(hero,frame,blink=blink,effort=effort,smile=smile,look=look)
    witness=dress_witness(base.spectator(build_actor,expression,set_sun))
    girl=alternate_player()
    minute_acting.animate_minute(hero,ball,witness,girl,start=226,end=1500)
    minute_fx.build(minute_acting.blocking)
    rows=minute_cameras.build(scene,minute_acting.blocking)
    cuts=[m.frame for m in scene.timeline_markers if m.camera]
    assert sorted(cuts)==[r[0] for r in rows] and cuts and len(cuts)==len(set(cuts))
    scene['opening_contact_audit']=json.dumps(opening,default=str)
    scene['shot_cut_frames']=json.dumps(sorted(cuts))
    scene.render.use_sequencer=False
    scene.frame_set(1)
    bpy.ops.file.pack_all()
    path.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
    report={'frame_start':1,'frame_end':1500,'fps':25,'resolution':[1920,1080],
        'samples':64,'engine':'CYCLES','shots':rows,'objects':len(bpy.data.objects),
        'camera_count':len(cuts),'materials':len(bpy.data.materials)}
    if settings:
        settings.parent.mkdir(parents=True,exist_ok=True)
        settings.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__=='__main__':
    p=ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--settings',type=Path)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    build(a.output.resolve(),a.settings)
