"""Create the original Blender court regression scene. No rendering here.

blender -b --factory-startup --python-exit-code 1 --python scripts/build_test_scene.py -- --output /tmp/test.blend
"""
from argparse import ArgumentParser
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for d in (ROOT,HERE,ROOT/'rig',ROOT/'character'): sys.path.insert(0,str(d))
import court
from animation_compat import iter_curves

def key(ob, prop, frame):
    ob.keyframe_insert(data_path=prop,frame=frame)

def clean_action(ob, interp='LINEAR'):
    for curve in iter_curves(ob):
        for k in curve.keyframe_points:
            k.interpolation=interp
            if interp=='BEZIER': k.handle_left_type=k.handle_right_type='AUTO_CLAMPED'


def camera(scene, name, shots):
    data=bpy.data.cameras.new(name); data.sensor_width=36; data.clip_start=.04; data.clip_end=120
    ob=bpy.data.objects.new(name,data); bpy.context.collection.objects.link(ob)
    for f,loc,point,lens in shots:
        ob.location=loc
        ob.rotation_euler=(Vector(point)-ob.location).to_track_quat('-Z','Y').to_euler()
        data.lens=lens
        for prop in ['location','rotation_euler']: key(ob,prop,f)
        key(data,'lens',f)
    clean_action(ob,'BEZIER'); clean_action(data,'BEZIER')
    cut=scene.timeline_markers.new(name, frame=shots[0][0]); cut.camera=ob
    return ob

def scene_cameras(scene):
    paths=json.loads((HERE/'camera_calibration.json').read_text())
    labels=('01 | Floor-level dribble','02 | Wide court and hoop',
            '03 | Insert then swing to balcony','04 | Short tracking profile',
            '05 | Boot-level tilt into jump')
    if tuple(entries[0][0] for entries in paths)!=(1,67,139,193,211):
        raise ValueError('Unexpected calibrated cut times')
    for label,shots in zip(labels, paths):
        ob=camera(scene,label,shots)
        if scene.camera is None: scene.camera=ob

def animate_ball(ob, key_location=False):
    contact=[7,22,36,51,65,80,94,109,123,138]
    times=[-8,*contact]
    r=.134
    for source in range(0,226):
        f=source+1
        if source <= 138:
            k=next(j for j,d in enumerate(times[1:]) if source<=d)
            a,b=times[k:k+2]; q=(source-a)/(b-a)
            h=r+(4*q*(1-q))*.69
            ox=.008*math.sin(q*math.tau)
            ob.location=(.04+ox,-.38,h)
            ob.rotation_euler=(source*.102,-source*.056,source*.03)
        else:
            # Visible collection breakpoint, then the attached carrying arc in the profile shots.
            stop=[(138,.04,-.38,r),(147,.04,-.38,.84),(162,.045,-.37,1.12),
                  (183,.048,-.36,1.09),(192,.075,-.34,1.02),(202,.39,-.35,1.03),
                  (209,.62,-.38,.86),(213,.64,-.39,.81),(217,.69,-.37,1.14),
                  (225,.78,-.36,2.22),(226,.78,-.36,2.43)]
            k=next(j for j in range(len(stop)-1) if source<=stop[j+1][0])
            a,b=stop[k:k+2]; u=(source-a[0])/(b[0]-a[0]); u=u*u*(3-2*u)
            ob.location=tuple(x+u*(y-x) for x,y in zip(a[1:],b[1:]))
            ob.rotation_euler=(14.076+(source-138)*.01,-7.728,4.14)
        if key_location: key(ob,'location',f)
        key(ob,'rotation_euler',f)
    clean_action(ob)

def dust_puffs():
    # A small expanding set of soft procedural dust cards, never taken from source.
    m=bpy.data.materials.new('Sunlit transient chalk dust'); m.use_nodes=True
    n=m.node_tree.nodes; l=m.node_tree.links
    clear=n.new('ShaderNodeBsdfTransparent'); diffuse=n.new('ShaderNodeBsdfDiffuse')
    diffuse.inputs['Color'].default_value=(.72,.65,.55,1)
    coord=n.new('ShaderNodeTexCoord'); dis=n.new('ShaderNodeVectorMath'); dis.operation='DISTANCE'; dis.inputs[1].default_value=(.5,.5,0)
    l.new(coord.outputs['UV'],dis.inputs[0]); rr=n.new('ShaderNodeMapRange')
    for knob,val in [('From Min',.14),('From Max',.5),('To Min',1),('To Max',0)]: rr.inputs[knob].default_value=val
    l.new(dis.outputs['Value'],rr.inputs['Value']); mult=n.new('ShaderNodeMath'); mult.operation='MULTIPLY'
    l.new(rr.outputs[0],mult.inputs[0]); mix=n.new('ShaderNodeMixShader')
    l.new(mult.outputs[0],mix.inputs[0]); l.new(clear.outputs[0],mix.inputs[1]); l.new(diffuse.outputs[0],mix.inputs[2])
    l.new(mix.outputs[0],n.get('Material Output').inputs[0])
    fade=mult.inputs[1]
    for f,val in ((1,0),(217,0),(219,.27),(222,.18),(225,.014),(226,0)):
        fade.default_value=val; fade.keyframe_insert('default_value',frame=f)
    for j in range(7):
        angle=j*2.39996
        ob=court.mesh('Dust lobe', [(-.5,-.5,0),(.5,-.5,0),(.5,.5,0),(-.5,.5,0)],[(0,1,2,3)],m)
        uv=ob.data.uv_layers.new(name='Radial').data
        for row,xy in zip(uv,[(0,0),(1,0),(1,1),(0,1)]): row.uv=xy
        ob.visible_shadow=False
        for f,s,travel in ((217,.065,0),(219,.12,.07),(222,.26,.19),(225,.33,.29)):
            ob.location=(.31+math.cos(angle)*travel,.06+math.sin(angle)*travel,.048+.008*j)
            ob.scale=(s*1.65,s,1); ob.rotation_euler=(.12,.1,angle)
            key(ob,'scale',f); key(ob,'location',f)
        clean_action(ob,'BEZIER')

def spectator(build_actor, expression, set_sun):
    # Original balcony witness: separate face pose, body scale, knotted knit cap and mustard warm palette.
    a=build_actor('Balcony witness',palette={
        'Fleece': ('efbf46','cb8639','865331'),
        'Hem': ('dba54a','9a6235','64432d'),
        'Lining': ('ba8849','9d5b37','5b392d'),
        'Stitch': ('fff2aa','d6a353','915a3e'),
        'Indigo': ('476763','36514d','203632'),
    })
    rig=a['rig']; rig.scale=(.76,.76,.82); rig.location=(-.90,6.18,4.885)
    rig.rotation_euler.z=.055
    set_sun(a,(-.52,-.38,.77))
    cap=court.material('Witness hand-knit cap','43776c',.93,.13,55)
    yarn=court.material('Witness woven accent','76a09a',.92,.12,78)
    n=64
    verts=[]; rows=[(1.60,.307),(1.635,.311),(1.660,.304),(1.732,.271),(1.784,.210),(1.805,.125),(1.822,.04)]
    for z,r in rows:
        verts += [(r*math.cos(i*math.tau/n),-.018+r*math.sin(i*math.tau/n)*.96,z+.006*math.cos(i*4*math.tau/n)) for i in range(n)]
    faces=[(v*n+i,v*n+(i+1)%n,(v+1)*n+(i+1)%n,(v+1)*n+i) for v in range(len(rows)-1) for i in range(n)]
    faces += [tuple(reversed(range(n))),tuple((len(rows)-1)*n+i for i in range(n))]
    hat=court.mesh('Witness ribbed knit cap',verts,faces,cap); hat.parent=rig
    for poly in hat.data.polygons: poly.use_smooth=True
    for i in range(0,n,2):
        angle=i*math.tau/n
        court.path('Vertical cap stitch',[(r*math.cos(angle),-.018+r*math.sin(angle)*.96,z+.006*math.cos(angle*4)) for z,r in rows[0:4]],.003,yarn,parent=rig)
    for f,blink,smile in [(174,0,.24),(180,0,.29),(182,1,.29),(184,0,.38),(192,0,.45)]:
        expression(a,f,blink=blink,smile=smile,look=.22)
    return a

def build(path, set_only, blue=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    # Render runner may switch for selective Cycles / Eevee equivalence probes.
    s.render.engine='BLENDER_EEVEE_NEXT' if bpy.app.version < (5, 0, 0) else 'BLENDER_EEVEE'
    s.render.fps=25; s.render.fps_base=1.0; s.frame_start=1; s.frame_end=225
    s.render.resolution_x=1920; s.render.resolution_y=1080; s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'; s.render.film_transparent=False
    s.view_settings.view_transform='Standard'; s.view_settings.exposure=-.15; s.view_settings.gamma=1
    court.court(); court.lighting(s)
    b=court.ball(); animate_ball(b,key_location=set_only); scene_cameras(s); dust_puffs()
    if set_only:
        s['scope']='SET-ONLY STRUCTURAL CHECK: not a candidate render'
    else:
        from character.actor import BLUE, build_actor, expression, set_sun
        from acting import animate_actor
        actor=build_actor(palette=BLUE if blue else None)
        set_sun(actor, (-.52,-.38,.77))
        audit=animate_actor(actor['rig'], b, start=1, end=225, radius=.134, audit=True)
        s['contact_audit']=json.dumps(audit,default=str)
        spectator(build_actor, expression, set_sun)
        for f,blink,effort,smile,look in [(1,0,.06,.27,.18),(34,0,.07,.25,.23),(36,1,.08,.25,.22),(39,0,.06,.24,.25),(137,0,.12,.19,.45),(193,0,.24,.13,.52),(207,0,.48,.04,.38),(213,0,.87,-.08,.34),(218,0,.74,.06,.46),(225,0,.50,.09,.52)]:
            expression(actor, f, blink=blink, effort=effort, smile=smile, look=look)
    s.frame_set(1)
    path.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    camera_names=[m.name for m in s.timeline_markers if m.camera]
    print(json.dumps({'path':str(path),'set_only':set_only,'frames':s.frame_end,'fps':s.render.fps,'objects':len(bpy.data.objects),'camera_count':len(camera_names),'materials':len(bpy.data.materials),'engine':s.render.engine},ensure_ascii=False))

if __name__=='__main__':
    p=ArgumentParser(); p.add_argument('--output',type=Path,required=True)
    p.add_argument('--set-only',action='store_true'); p.add_argument('--blue',action='store_true')
    argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    args=p.parse_args(argv)
    build(args.output.resolve(),args.set_only,args.blue)
