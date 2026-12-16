"""Original, measured-style court set. Does not load any reference asset."""
import math
import random
import bpy
from mathutils import Vector

def srgb(h):
    rgb=[int(h[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in rgb)

def material(name, h, rough=.75, grain=0, scale=75, metallic=0):
    mat=bpy.data.materials.new(name); mat.use_nodes=True
    color=srgb(h)
    mat.diffuse_color=(*color,1)
    N=mat.node_tree.nodes; L=mat.node_tree.links
    bs=N.get('Principled BSDF'); bs.inputs['Base Color'].default_value=(*color,1)
    bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=metallic
    if grain:
        coord=N.new('ShaderNodeTexCoord'); noise=N.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=scale
        L.new(coord.outputs['Object'],noise.inputs['Vector'])
        ramp=N.new('ShaderNodeValToRGB')
        for e, p, m in zip(ramp.color_ramp.elements,(.22,.8),(.94,1.06)):
            e.position=p; e.color=(*(min(1,c*m) for c in color),1)
        L.new(noise.outputs['Fac'],ramp.inputs[0]); L.new(ramp.outputs[0],bs.inputs['Base Color'])
        bump=N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=grain; bump.inputs['Distance'].default_value=.014
        L.new(noise.outputs['Fac'],bump.inputs['Height']); L.new(bump.outputs[0],bs.inputs['Normal'])
    return mat

def mesh(name,v,f,mat):
    me=bpy.data.meshes.new(name+' mesh'); me.from_pydata(v,[],f); me.update()
    ob=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(ob); ob.data.materials.append(mat); return ob

def box(n,p,d,m,b=0):
    x,y,z=(v/2 for v in d); v=[(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    o=mesh(n,v,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m); o.location=p
    if b:
        mod=o.modifiers.new('Rounded edges','BEVEL'); mod.width=b; mod.segments=2
        o.modifiers.new('Face normals','WEIGHTED_NORMAL')
    return o

def path(name,points,r,mat,closed=False,parent=None):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.bevel_depth=r; cu.bevel_resolution=2
    sp=cu.splines.new('POLY'); sp.points.add(len(points)-1); sp.use_cyclic_u=closed
    for q,p in zip(sp.points,points): q.co=(*p,1)
    ob=bpy.data.objects.new(name,cu); bpy.context.collection.objects.link(ob); ob.data.materials.append(mat)
    if parent: ob.parent=parent
    return ob

def disc(n,c,r,m):
    verts=[c]+[(c[0]+r*math.cos(i*math.tau/100),c[1]+r*math.sin(i*math.tau/100),c[2]) for i in range(100)]
    return mesh(n,verts,[(0,i+1,(i+1)%100+1) for i in range(100)],m)

def flat_mark(name,center,r,width,a,b,mat):
    n=144
    v=[]
    for i in range(n+1):
        phi=a+(b-a)*i/n
        for radial in (r-width/2,r+width/2):
            v.append((center[0]+radial*math.cos(phi),center[1]+radial*math.sin(phi),.0003))
    return mesh(name,v,[(2*i,2*i+1,2*i+3,2*i+2) for i in range(n)],mat)

def court():
    wall=material( 'Cream stucco, soft grain','f4e0ac',.85,.045,17)
    trim=material('Warm limestone trim','fff2d0',.8,.06)
    plinth=material('Tan masonry base','ae8c61',.91,.18,21)
    deep=material('Dark recessed metal','252739',.46,metallic=.34)
    iron=material('Iron grilles','444253',.42,metallic=.37)
    pane=material('Cool grey-blue glazing','4f7185',.28,metallic=.12)
    frame=material('Painted window wood','c9ac88',.68)
    green=material('Green court acrylic','149b51',.72,.10,105)
    terracotta=material('Burnt orange court acrylic','fc691f',.76,.11,110)
    paint=material('Ivory lining paint','f6edda',.7,.04,120)
    sidewalk=material('Blush paving','bd9b81',.82,.13,35)
    pad=material('Ochre red protective padding','c94327',.86,.07)
    post=material('Blue powder coated steel','275b9a',.46,metallic=.20)
    shutter=[material('Shutter '+c,h,.76) for c,h in [('teal','2b957e'),('rust','ba562f'),('blue','527fb0'),('ochre','d5ae47')]]
    box('Court slab',(0,0,-.0905),(30,19,.18),green)
    box('Painted key and adjoining orange court',(5.2,.1,-.013),(10.4,13,.026),terracotta)
    for x in (-11.6,0,11.6): box('Regulation vertical paint stripe',(x,0,-.00025),(.062,12.5,.001),paint)
    for y in (-6.2,6.2): box('Regulation horizontal paint stripe',(0,y,-.00025),(23.2,.062,.001),paint)
    for x in (2.27,):
        flat_mark('Key semicircle',(x,0),2.34,.056,-math.pi/2,math.pi/2,paint)
    flat_mark('Midcourt ring',(0,0),2.1,.050,0,math.tau,paint)
    box('Backdrop paved sidewalk',(4.5,6.80,-.01),(40,1.16,.11),sidewalk,.018)
    for i in range(-29,30):
        box('Paver seam',(i*.52,6.8,.047),(.011,1.12,.004),plinth)
    box('Stucco facade',(4.5,7.65,5.8),(40,.95,11.6),wall,.05)
    box('Foundation band',(4.5,7.11,.30),(40,.19,.57),plinth,.026)
    for z in (.63,3.84,7.51,10.93):
        box('Continuous limestone cornice',(4.5,7.08,z),(40,.33,.14),trim,.032)
    for k in range(3):
        z=2.12+k*3.63
        for j in range(-6,11):
            x=2.23*j+.2
            box('Inset dark window recess',(x,7.14,z),(1.25,.075,1.66),deep,.036)
            box('Blue glass set back',(x,7.091,z),(1.01,.052,1.41),pane,.01)
            for dx in (-.59,.59,0): box('Window side and meeting stile',(x+dx,7.045,z),(.092,.095,1.63),frame,.01)
            for dz in (-.79,.78,.17): box('Window framed cross-member',(x,7.02,z+dz),(1.19,.105,.084),frame,.01)
            box('Stone sill',(x,6.98,z-.867),(1.45,.36,.13),trim,.024)
            if k==0:
                for v in range(-4,5):
                    box('Ground-level vertical grille',(x+v*.117,6.943,z),(.031,.038,1.42),iron,.006)
                for dz in (-.42,.43):
                    box('Ground-level grille brace',(x,6.94,z+dz),(1.12,.043,.043),iron,.006)
            else:
                for direction in (-1,1):
                    cx=x+direction*.875
                    shutter_mat=shutter[(j+2*k+int(direction>0))%4]
                    box('Shutter stile and solid backing',(cx,6.985,z),(.49,.07,1.62),shutter_mat,.025)
                    for n in range(-8,9):
                        o=box('Shutter pitched louvre',(cx,6.937,z+n*.084),(.381,.071,.041),shutter_mat,.009)
                        o.rotation_euler.x=.35
    for center,z in ((-.86,4.78),(5.70,8.42)):
        box('Cantilever balcony deck',(center,6.66,z),(4.2,1.42,.21),trim,.035)
        for sz in (z+.25,z+1.08):
            box('Balcony rail top/bottom',(center,5.99,sz),(4.16,.052,.059),iron,.012)
            for side in (-1,1): box('Balcony rail return',(center+side*2.05,6.65,sz),(.052,1.35,.059),iron,.012)
        for j in range(-13,14):
            box('Balcony baluster',(center+j*.154,5.99,z+.64),(.025,.033,.825),iron,.006)
        for dx,mat in ((-.8,shutter[1]),(1.26,shutter[0])):
            box('Tinted balcony planter',(center+dx,5.98,z+.99),(.66,.23,.21),mat,.025)
    # Backstop assembly and full rim/net geometry. X is court length.
    x,y=8.75,.42
    box('Backstop post',(x,y,2.32),(.18,.18,4.64),post,.035)
    box('Foam post sleeve',(x,y,.79),(.39,.42,1.56),pad,.078)
    box('Backboard arm',(x-.75,y,4.49),(1.68,.10,.10),post,.023)
    b=box('Solid warm backboard',(x-1.7,y,4.45),(.111,1.76,1.05),trim,.027)
    xface=x-1.77
    for sy in (-.27,.27): box('Backboard target vertical',(xface,y+sy,4.31),(.014,.032,.38),pad,.002)
    for sz in (4.12,4.50): box('Backboard target horizontal',(xface,y,sz),(.014,.55,.032),pad,.002)
    z=4.00; rx=x-2.05; ry=y; radius=.229
    path('Regulation rim',[(rx+radius*math.cos(i*math.tau/64),ry+radius*math.sin(i*math.tau/64),z) for i in range(64)],.019,pad,True)
    for i in range(12):
        a=i*math.tau/12
        verts=[(rx+r*math.cos(a+j*.18),ry+r*math.sin(a+j*.18),z-.039-j*.086) for j,r in enumerate((.219,.173,.139,.139,.158))]
        path('Diagonal cotton net strand',verts,.006,paint)
        verts=[(rx+r*math.cos(a-j*.18),ry+r*math.sin(a-j*.18),z-.039-j*.086) for j,r in enumerate((.219,.173,.139,.139,.158))]
        path('Counter-diagonal cotton net strand',verts,.006,paint)
    # Fence near visible far/right edges. Thin silhouettes and clipped reflections.
    fence=material('Dark green steel fence','315847',.56,metallic=.28)
    for x in range(-15,16,2):
        box('Far fence pier',(x,5.79,.57),(.055,.061,1.13),fence,.01)
    for z in (.18,1.12): box('Far fence horizontal rail',(0,5.79,z),(30,.035,.043),fence,.006)
    for i in range(-57,58):
        box('Far fence vertical bar',(i*.255,5.79,.64),(.017,.018,.93),fence)
    for i in range(47):
        x=3.1+i*.231
        box('Foreground cropped fence bar',(x,-6.8,.52),(.020,.023,.91),fence)
    box('Foreground top rail',(8.43,-6.8,.984),(10.78,.046,.047),fence,.008)
    return b

def ball():
    orange=material('Orange basketball pebbled rubber','ff8b16',.54,.055,210)
    black=material('Basketball recessed black channels','2a2024',.86)
    radius=.134
    count=72
    v=[(0,0,radius)]
    for k in range(1,36):
        t=k*math.pi/36
        v.extend((radius*math.sin(t)*math.cos(i*math.tau/count),radius*math.sin(t)*math.sin(i*math.tau/count),radius*math.cos(t)) for i in range(count))
    v.append((0,0,-radius)); f=[(0,1+i,1+(i+1)%count) for i in range(count)]
    for ring in range(34):
        u=1+ring*count
        f.extend((u+i,u+count+i,u+count+(i+1)%count,u+(i+1)%count) for i in range(count))
    bot=len(v)-1; start=bot-count
    f.extend((bot,start+(i+1)%count,start+i) for i in range(count))
    ob=mesh('Original basketball',v,f,orange)
    for p in ob.data.polygons: p.use_smooth=True
    r=radius+.0007
    for phase in (0,math.pi/2):
        path('Molded main channel',[(r*math.cos(i*math.tau/144)*math.cos(phase),r*math.cos(i*math.tau/144)*math.sin(phase),r*math.sin(i*math.tau/144)) for i in range(144)],.0021,black,True,ob)
    for sign in (-1,1):
        pts=[]
        for i in range(144):
            t=i*math.tau/144; z=sign*(.056+.025*math.cos(2*t)); rr=(r*r-z*z)**.5; pts.append((rr*math.cos(t),rr*math.sin(t),z))
        path('Curved side channel',pts,.0021,black,True,ob)
    return ob

def lighting(scene):
    world=bpy.data.worlds.new('Blue midday environment'); scene.world=world; world.use_nodes=True
    nd=world.node_tree.nodes; lk=world.node_tree.links; out=nd.get('World Output')
    ambient=nd.get('Background'); ambient.inputs['Color'].default_value=(*srgb('b5cef4'),1); ambient.inputs['Strength'].default_value=.46
    sky=nd.new('ShaderNodeBackground'); sky.inputs['Color'].default_value=(*srgb('267ff0'),1); sky.inputs['Strength'].default_value=1
    ray=nd.new('ShaderNodeLightPath'); mix=nd.new('ShaderNodeMixShader')
    lk.new(ray.outputs['Is Camera Ray'],mix.inputs[0]); lk.new(ambient.outputs[0],mix.inputs[1]); lk.new(sky.outputs[0],mix.inputs[2]); lk.new(mix.outputs[0],out.inputs[0])
    sun=bpy.data.lights.new('Warm high-left sunlight','SUN'); sun.energy=3.5; sun.angle=math.radians(4); sun.color=(1,.94,.82)
    ob=bpy.data.objects.new('Warm high-left sunlight',sun); bpy.context.collection.objects.link(ob); ob.rotation_euler=Vector((.65,.57,-.50)).to_track_quat('-Z','Y').to_euler()
    fill=bpy.data.lights.new('Wide cool bounce','AREA'); fill.energy=175; fill.shape='DISK'; fill.size=7; fill.color=(.68,.80,1)
    o=bpy.data.objects.new('Wide cool bounce',fill); bpy.context.collection.objects.link(o); o.location=(3,-5,5); o.rotation_euler=(Vector((0,0,.8))-o.location).to_track_quat('-Z','Y').to_euler()
