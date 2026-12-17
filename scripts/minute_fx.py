"""Independent motion accents for the 60-second court scene."""
import math, random
import bpy
import court
from build_test_scene import clean_action

def _key(ob, name, frame):
    ob.keyframe_insert(name, frame=frame)

def _fade(name,color):
    m=bpy.data.materials.new(name);m.use_nodes=True
    nd=m.node_tree.nodes; lk=m.node_tree.links; nd.clear()
    light=nd.new('ShaderNodeEmission')
    light.inputs[0].default_value=(*court.srgb(color),1)
    light.inputs[1].default_value=.8
    transparent=nd.new('ShaderNodeBsdfTransparent'); blend=nd.new('ShaderNodeMixShader')
    out=nd.new('ShaderNodeOutputMaterial')
    lk.new(transparent.outputs[0],blend.inputs[1]); lk.new(light.outputs[0],blend.inputs[2]); lk.new(blend.outputs[0],out.inputs['Surface'])
    if hasattr(m,'cycles') and hasattr(m.cycles,'emission_sampling'):
        m.cycles.emission_sampling='NONE'
    return m,blend.inputs[0]

def bounce_ripple(trajectory):
    x,y,z=trajectory(812)['hero']
    glow,socket=_fade('Short illustrated motion streak','ffdb9e')
    for frame,fac in [(1,0),(811,0),(813,.64),(816,.33),(820,.17),(825,0)]:
        socket.default_value=fac; socket.keyframe_insert('default_value',frame=frame)
    for j,(ds,width) in enumerate(((1,.018),(.71,.011))):
        pts=[(.4*ds*math.cos(i*math.tau/72),.26*ds*math.sin(i*math.tau/72),0) for i in range(72)]
        o=court.path('Transient takeoff stroke',pts,width,glow,True)
        o.location=(x,y,.014+j*.003);o.visible_shadow=False
        for f,s in [(811,.6),(814,.95),(821,1.83),(825,2.2)]:
            o.scale=(s,s,.3);_key(o,'scale',f)
        clean_action(o,'BEZIER')

def net_recovery():
    rx,ry=6.7,.42
    for obj in [o for o in bpy.data.objects if o.name.startswith(('Diagonal cotton net strand','Counter-diagonal cotton net strand'))]:
        p=obj.data.splines[0].points
        for j,point in enumerate(p):
            x,y,z,w=tuple(point.co)
            u=j/max(1,len(p)-1)
            for frame,flutter,drop in [(1,0,0),(879,0,0),(884,.24,-.04),(887,-.17,-.019),(890,.102,.010),(894,-.058,.004),(900,0,0)]:
                point.co=(x+(x-rx)*flutter*u,y+(y-ry)*flutter*u,z+drop*u,w)
                point.keyframe_insert('co',frame=frame)
        clean_action(obj.data,'BEZIER')

def celebration(trajectory):
    # Camera-facing objects are not used: thin reflective paper tumbles in depth.
    palette=[court.material('Paper ribbon '+h,h,.66) for h in ('ec8a43','fff0a4','e34f75','52b6b0','1c6ad2')]
    rng=random.Random(7135);x,y,z=trajectory(950)['hero']
    for j in range(38):
        d=rng.uniform(.018,.054); q=d*rng.uniform(.23,.55)
        o=court.mesh('Celebration paper',( (-q,-d,0),(q,-d,.006),(q*.8,d,0),(-q,d,-.004) ),[(0,1,2,3)],palette[j%len(palette)])
        o.visible_shadow=False
        f0=rng.randint(944,950); dx,dy,vz=(rng.uniform(-2.6,2.2),rng.uniform(-2,2),rng.uniform(1.1,2.9))
        ox,oy,oz=(x+rng.uniform(-1.4,1.2),y+rng.uniform(-1.5,1.5),rng.uniform(1.1,2.2))
        rv=tuple(rng.uniform(-8,8) for _ in range(3))
        for f in (1,f0-1,f0, min(985,f0+7), min(985,f0+16), min(985,f0+28),985,986):
            t=max(0,(f-f0)/25)
            visible=f0<=f<=985
            s=min(1,(f-f0+1)*.5,max(0,(986-f)*.5)) if visible else 0
            o.scale=(s,)*3
            o.location=(ox+dx*t,oy+dy*t,max(.028,oz+vz*t-3.3*t*t))
            o.rotation_euler=tuple(r*(t+.16) for r in rv)
            for name in ('scale','location','rotation_euler'): _key(o,name,f)
        clean_action(o)

def build(trajectory):
    bounce_ripple(trajectory)
    net_recovery()
    celebration(trajectory)
