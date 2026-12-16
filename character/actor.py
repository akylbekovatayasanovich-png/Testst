"""Courtside, an original articulated red-hoodie player for Blender 4.x.

All coordinates (m) are rest-armature coordinates, -Y forward, +Z up.
No external texture files, reference geometry, render calls, UI, or network.
The 'Pace' shoe stripe, tag and seam shapes are original.
"""
from math import sin, cos, pi, sqrt, copysign
from mathutils import Vector
import bpy, bmesh
from rig.actor_rig import bind_mesh, build_rig, smooth_pair

# Palette anchors: sRGB light/mid/dark, not physical albedo measurements.
# The hero's identity and the local contrast of jersey/sole/shoe are separate knobs.
RED = {
 'Fleece':('ff6355','e62c35','9b1f49'),
 'Hem':('ee3947','ca2136','8c2045'),
 'Lining':('c62839','ac1b30','731633'),
 'Stitch':('ff8c69','ff6253','d63c4e'),
}
BLUE = {
 'Fleece':('0877ff','0752ed','1035bf'),
 'Hem':('1566f3','0147df','102692'),
 'Lining':('094bdc','1635b5','25197d'),
 'Stitch':('5de6ff','25bbff','1072e6'),
}
BASE = dict(
 RED,
 Porcelain=('fffefd','fff8fe','dfd6fa'),
 Indigo=('384b77','24325b','182045'),
 Selvage=('435782','33406a','181d42'),
 Ceramic=('f7f7ff','e8e9ff','c8bedf'),
 Sole=('fffaf4','e6dff0','aea8d0'),
 Foam=('aee8ff','7ccaff','5684eb'),
 Cord=('fffefb','ffefdd','edd8d6'),
 Tab=('ffd860','ffb947','ea5b40'),
 Tread=('343277','21184d','171039'),
 Ink=('270f50','270f50','270f50'),
 Details=('4d3973','4d3973','4d3973'),
 Iris=('341655','30144c','220d40'),
 Spark=('fffefa','fffefa','fffefa'))
SUN=(-.52,-.38,.77)
ZERO=(0.,0.,0.)
TAU=2*pi

def rgba(c):
    c=c.lstrip('#')
    if len(c)!=6: raise ValueError("Expected six-digit sRGB")
    v=[int(c[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(k/12.92 if k<=.04045 else ((k+.055)/1.055)**2.4 for k in v)+(1.,)

def materials(name,palette=None,sun=SUN):
    """Cycles/EEVEE share geometry-normal ramps; no Shader-to-RGB dependence.
    Tune Key Direction in each material to the *world space* vector toward the sun.
    """
    table=dict(BASE)
    if palette:
        for k,ramp in palette.items():
            if k not in BASE or isinstance(ramp,str) or len(ramp)!=3:
                raise ValueError("Pass character.actor.BLUE or a material name mapped to a triple of sRGB swatches")
        table.update(palette)
    out={}
    for key,colors in table.items():
        m=bpy.data.materials.new(name+'::'+key)
        m.diffuse_color=rgba(colors[1]); m.use_nodes=True
        tree=m.node_tree; nodes=tree.nodes; link=tree.links.new; nodes.clear()
        def node(kind,x,y,label):
            n=nodes.new('ShaderNode'+kind)
            n.location=(x,y); n.label=n.name=label; return n
        op=node('OutputMaterial',775,0,'Surface')
        em=node('Emission',215,60,'Pigment'); em.inputs['Color'].default_value=rgba(colors[1])
        shader=em.outputs[0]
        if len(set(colors))>1:
            g=node('NewGeometry',-1120,100,'Normal')
            d=node('VectorMath',-900,160,'Key Direction'); d.operation='DOT_PRODUCT'
            d.inputs[1].default_value=Vector(sun).normalized()
            link(g.outputs['Normal'],d.inputs[0])
            scale=node('Math',-690,160,'Normalize'); scale.operation='MULTIPLY_ADD'
            scale.inputs[1].default_value=.5; scale.inputs[2].default_value=.5
            link(d.outputs['Value'],scale.inputs[0])
            r=node('ValToRGB',-430,165,'Printed values')
            ramps=r.color_ramp; ramps.interpolation='LINEAR'
            values=[(.04,2),(.30,2),(.35,1),(.66,1),(.76,0),(.96,0)]
            if key=='Porcelain': values=[(.02,2),(.21,2),(.26,1),(.36,1),(.62,0),(.95,0)]
            while len(ramps.elements)>1: ramps.elements.remove(ramps.elements[-1])
            for j,(t,idx) in enumerate(values):
                el=ramps.elements.new(t) if j else ramps.elements[0]; el.position=t
                el.color=rgba(colors[idx])
            link(scale.outputs[0],r.inputs[0]); link(r.outputs[0],em.inputs[0])
            # Modest scene response without depending on the renderer's toon nodes.
            dif=node('BsdfDiffuse',150,-160,'Bounce'); link(r.outputs[0],dif.inputs['Color'])
            dif.inputs['Roughness'].default_value=.72 if key in ('Fleece','Indigo') else .4
            mix=node('MixShader',510,10,'Pigment + sky')
            mix.inputs[0].default_value=.045 if key=='Porcelain' else .095
            link(em.outputs[0],mix.inputs[1]); link(dif.outputs[0],mix.inputs[2])
            shader=mix.outputs[0]
        link(shader,op.inputs[0]); out[key]=m
    # Inverted hull: only the INNER, far-facing side is colored. Near-side, back-facing
    # polygons are transparent; distant front-facing polygons form the border. The hull cannot darken the object by casting shadows.
    m=bpy.data.materials.new(name+'::Contour'); m.use_nodes=True
    m.diffuse_color=rgba(table['Ink'][0]); tree=m.node_tree; nodes=tree.nodes
    nodes.clear(); link=tree.links.new
    op=node('OutputMaterial',750,10,'Surface')
    g=node('NewGeometry',-650,210,'Backfaces')
    lp=node('LightPath',-650,-150,'Camera')
    front=node('Math',-380,215,'1 minus Backfacing'); front.operation='SUBTRACT'
    front.inputs[0].default_value=1.; link(g.outputs['Backfacing'],front.inputs[1])
    mul=node('Math',-180,120,'Camera-facing only'); mul.operation='MULTIPLY'
    link(front.outputs[0],mul.inputs[0]); link(lp.outputs['Is Camera Ray'],mul.inputs[1])
    em=node('Emission',-10,-140,'Ink'); em.inputs['Color'].default_value=rgba(table['Ink'][0])
    tr=node('BsdfTransparent',-10,40,'Clear')
    mix=node('MixShader',390,70,'Inner faces'); link(mul.outputs[0],mix.inputs[0])
    link(tr.outputs[0],mix.inputs[1]); link(em.outputs[0],mix.inputs[2]); link(mix.outputs[0],op.inputs[0])
    if hasattr(m,'use_backface_culling'): m.use_backface_culling=True
    if hasattr(m,'use_transparent_shadow'): m.use_transparent_shadow=True
    if hasattr(m,'use_backface_culling_shadow'): m.use_backface_culling_shadow=True
    # viewport material preview may not expose camera ray; keep material swatches.
    out['Contour']=m
    return out

def set_sun(actor,direction):
    v=Vector(direction)
    if not v.length: raise ValueError('Light direction is zero')
    for m in actor['materials'].values():
        n=m.node_tree.nodes.get('Key Direction')
        if n: n.inputs[1].default_value=v.normalized()

def sp(v,p): return copysign(abs(v)**p,v)

def mix2(a,b,t):
    return Vector(a).lerp(Vector(b),t)

def blend(a,b,t): return smooth_pair(a,b,t)

def weighted(row,point):
    return {row:1.} if isinstance(row,str) else row(point) if callable(row) else dict(row)

def spine(pt):
    z=pt[2]
    if z<=.90: return blend('pelvis','spine',(z-.70)/.20)
    return blend('spine','thorax',(z-.90)/.155)

def joints():
    j={'pelvis':(0,0,.654),'waist':(0,0,.815),'chest':(0,0,1.),
       'neck':(0,.005,1.101),'skull':(0,-.008,1.269),'crown':(0,-.018,1.8)}
    for s,side in ((1,'.L'),(-1,'.R')):
        def point(n,x,y,z): j[n+side]=(s*x,y,z)
        point('collar',.033,0,1.034); point('shoulder',.214,0,1.048)
        point('elbow',.321,.024,.831); point('wrist',.394,-.048,.602)
        point('palm',.412,-.077,.510)
        point('hip',.103,0,.654); point('knee',.112,-.031,.382)
        point('ankle',.121,0,.087); point('ball',.121,-.137,.046)
        point('toe',.121,-.232,.043)
        for n,offset,length in [('index',-.043,.086),('middle',.002,.10),('ring',.047,.081)]:
            for i,(f,dy,dx) in enumerate([(0,0,0),(.40,-.002,.005),(.77,-.012,.003),(1,-.032,-.007)]):
                point(f'{n}.{i+1:02d}',.412+offset+dx+.13*f*offset,-.078+dy+.16*offset,.514-length*f)
        for i,(x,y,z) in enumerate([(.37,-.073,.566),(.347,-.118,.55),(.33,-.135,.536),(.317,-.148,.525)]):
            point(f'thumb.{i+1:02d}',x,y,z)
    return j

class Mesh:
    """Closed profile surfaces, chord-length tube frames & explicit skinning."""
    def __init__(self):
        self.v=[];self.w=[];self.f=[];self.idx=[];self.slots=[]
    def emit(self,points,faces,mat,bone):
        n=len(self.v)
        if mat not in self.slots: self.slots.append(mat)
        self.v.extend(tuple(p) for p in points)
        self.w.extend(weighted(bone,p) for p in points)
        self.f.extend(tuple(i+n for i in f) for f in faces)
        self.idx.extend([self.slots.index(mat)]*len(faces))
    def rings(self,rows,mat,bone,cyclic=False):
        n=len(rows[0]); k=len(rows)
        assert n>2 and k>1 and all(len(a)==n for a in rows)
        f=[]
        for i in range(k if cyclic else k-1):
            a,b=i*n,((i+1)%k)*n
            for h in range(n):
                t=(h+1)%n
                f.append((a+h,a+t,b+t,b+h))
        if not cyclic:
            f += [tuple(reversed(range(n))), tuple(range((k-1)*n,k*n))]
        self.emit([p for row in rows for p in row],f,mat,bone)
    def loft(self,profiles,mat,bone,n=24,power=1,shape=None):
        """Z rings: (x, y, z, x-radius, y-radius)."""
        rows=[]
        for i,(x,y,z,rx,ry) in enumerate(profiles):
            row=[]
            for h in range(n):
                a=h*TAU/n; pt=(x+rx*sp(cos(a),power), y+ry*sp(sin(a),power),z)
                row.append(shape(pt,i,a) if shape else pt)
            rows.append(row)
        self.rings(rows,mat,bone)
    def bead(self,o,r,mat,bone,n=12,m=9):
        x,y,z=o; rx,ry,rz=r
        self.loft([(x,y,z+rz*sin(a),rx*cos(a),ry*cos(a)) for a in
                   [-pi/2+.1+(pi-.2)*i/(m-1) for i in range(m)]],mat,bone,n)
    def tube(self,path,r,mat,bone,n=10,caps=True,up=(0,1,0)):
        pts=list(map(Vector,path)); rad=([r]*len(pts) if isinstance(r,(float,int)) else r)
        assert len(rad)==len(pts)
        if caps:
            # hemispherical shaped support loops, shared edge directions.
            d=(pts[1]-pts[0]).normalized(); e=(pts[-1]-pts[-2]).normalized()
            pts=[pts[0]-d*rad[0]*.98,pts[0]-d*rad[0]*.73]+pts+[pts[-1]+e*rad[-1]*.73,pts[-1]+e*rad[-1]*.98]
            rad=[rad[0]*.15,rad[0]*.7]+list(rad)+[rad[-1]*.7,rad[-1]*.15]
        rows=[]; u=Vector(up)
        for i,c in enumerate(pts):
            axis=(pts[min(i+1,len(pts)-1)]-pts[max(i-1,0)]).normalized()
            u=u-axis*u.dot(axis)
            if u.length<.0001: u=axis.orthogonal()
            u.normalize(); v=axis.cross(u)
            rows.append([c+(u*cos(k*TAU/n)+v*sin(k*TAU/n))*rad[i] for k in range(n)])
        self.rings(rows,mat,bone)
    def create(self,actor,key,sub=1,ink=.007):
        name=actor['name']+' · '+key
        m=bpy.data.meshes.new(name)
        m.from_pydata(self.v,[],self.f); m.update()
        for s in self.slots: m.materials.append(actor['materials'][s])
        for p,idx in zip(m.polygons,self.idx): p.material_index=idx; p.use_smooth=True
        # Recalculate disconnected mirrored shells topologically before weighting.
        bm=bmesh.new(); bm.from_mesh(m); bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(m); bm.free()
        m.update()
        obj=bpy.data.objects.new(name,m); actor['collection'].objects.link(obj)
        actor['objects'][key]=obj
        if actor['rig']:
            obj.parent=actor['rig']
            bind_mesh(obj,actor['rig'],self.w)
        if sub:
            md=obj.modifiers.new('Tailored surfaces','SUBSURF')
            md.levels=md.render_levels=sub; md.quality=3
        if ink:
            m.materials.append(actor['materials']['Contour'])
            md=obj.modifiers.new('Outward ink hull','SOLIDIFY')
            md.offset=-1.0; md.thickness=-ink
            md.use_flip_normals=True; md.use_rim=False; md.material_offset=len(self.slots)
        return obj

def head_and_face(a):
    c=(0,-.018,1.475)
    def shape_rad(w):
        return (.313*(1-.025*w+.015*cos(w*pi)),.303*(1+.012*cos(w*pi)))
    h=Mesh(); rows=[]
    for i in range(39):
        q=-pi/2+.032+(pi-.064)*i/38; w=sin(q)
        x,y=shape_rad(w)
        rows.append((0,c[1],c[2]+.315*w,x*cos(q),y*cos(q)))
    h.loft(rows,'Porcelain','head',64); h.create(a,'Head',1,.011)
    def mask(x,z,offset=0):
        w=z/.315; rx,ry=shape_rad(w)
        return (x,c[1]-ry*sqrt(max(.01,1-(x/rx)**2-w*w))-offset,c[2]+z)
    def make(blink=0,effort=0,smile=0,look=0):
        ink=Mesh()
        for s in (-1,1):
            # Raised, rounded illustrated brow. Outer end gets its own arc.
            line=[]
            for j in range(12):
                t=j/11
                x=s*(.045+.140*t)
                z=.099+.012*sin(pi*t)-.017*t+.01*s + effort*(.060*t-.044)+.017*smile*t
                line.append(mask(x,z,.009))
            ink.tube(line,[.014-.004*j/11 for j in range(12)],'Ink','head',10)
            # Lens under a heavy lid; pupil and glint move across the face.
            ex=s*.111+look*.015
            ez=-.018+.011*s*smile
            lid=[mask(s*(.032+.155*t)+look*.005,
                      ez-.008*t+.004*sin(pi*t)+effort*(t-.5)*.042-.015*blink,.010)
                 for t in [i/16 for i in range(17)]]
            ink.tube(lid,.012,'Ink','head',10)
            # Horizontal elliptical slices, beveled supported upper edge.
            eye=[]
            for j in range(12):
                t=j/11
                depth=.057*(1-.95*blink)
                width=.057*sqrt(1-(.989*(1-t))**2)
                row=[]
                for i in range(20):
                    x=ex+width*cos(i*TAU/20)
                    z=ez-.004-(1-t)*depth-.015*blink+effort*(abs(x)-.11)*.255
                    row.append(mask(x,z,.005+.004*cos((t-.5)*2.8)*sin(i*TAU/20)))
                eye.append(row)
            ink.rings(eye,'Iris','head')
            xx=ex-.017; zz=ez-.021-.001*blink+effort*(abs(xx)-.11)*.255
            rr=.009*(1-.94*blink)
            ink.bead(mask(xx,zz,.012-.01*blink),(rr,rr*.55,rr),'Spark','head',12)
        mouth=[]
        for j in range(17):
            t=(j-8)/8
            x=.058*t*(1+.17*smile-.18*effort)
            z=-.131+.008*t+.011*t*t+.029*smile*t*t-.012*effort*t
            mouth.append(mask(x,z,.008))
        ink.tube(mouth,.0095,'Ink','head',12)
        return ink
    face=make().create(a,'Expression',1,None)
    face.shape_key_add(name='Basis',from_mix=False)
    for key,kwargs in [('Blink',dict(blink=1)),('Focus',dict(effort=1)),('Smile',dict(smile=1)),
                       ('Frown',dict(smile=-1)),('Look.L',dict(look=1)),('Look.R',dict(look=-1))]:
        block=face.shape_key_add(name=key,from_mix=False); vs=make(**kwargs).v
        assert len(vs)==len(block.data)
        for v,p in zip(block.data,vs): v.co=p
    a['face']=face

def expression(actor,frame=None,blink=0,effort=0,smile=0,look=0):
    """Readably broad poses. Negative smile frowns; positive look = actor's left."""
    keys=actor['face'].data.shape_keys.key_blocks
    for k,v in (('Blink',blink),('Focus',effort),('Smile',smile),('Frown',-smile),
                ('Look.L',look),('Look.R',-look)):
        keys[k].value=min(1.,max(0.,v))
        if frame is not None: keys[k].keyframe_insert(data_path='value',frame=frame,group='Face')

def body(a):
    d=Mesh()
    def fold(pt,i,t):
        x,y,z=pt
        f=1+(.006+.016*max(0,1-abs(z-.71)/.19))*sin(t*7+z*12)
        return (x*f,y*f,z+.006*sin(3*t+.7)*(i<5))
    d.loft([(0,0,z,rx,ry) for z,rx,ry in [
             (.608,.226,.136),(.63,.257,.148),(.662,.27,.16),(.692,.259,.164),
             (.716,.261,.170),(.765,.256,.173),(.847,.247,.169),(.95,.249,.158),
             (1.039,.253,.15),(1.084,.236,.139),(1.119,.191,.117),
             (1.146,.133,.094),(1.154,.092,.081)]],'Fleece',spine,32,.94,fold)
    d.create(a,'Sweatshirt',2,.0085)
    hem=Mesh()
    hem.loft([(0,0,z,r,r*.631) for z,r in [(.593,.227),(.594,.249),(.618,.249),(.641,.250),(.652,.252),(.66,.248)]],
             'Hem',spine,32,.91)
    hem.create(a,'Ribbed hem',1,.0055)
    seams=Mesh()
    for i in range(33):
        t=i*TAU/33
        seams.tube([(.249*sp(cos(t),.91),.1573*sp(sin(t),.91),.605),
                    (.251*sp(cos(t),.91),.1585*sp(sin(t),.91),.644)],.00125,'Lining',spine,6)
    seams.create(a,'Hem rib stitches',0,None)
    hood=Mesh()
    # Shield-shaped drop hood with a gathered centre and rolled facing.
    hood.loft([(0,y,z,w,t) for z,y,w,t in [(.888,.165,.025,.024),(.916,.173,.091,.05),
         (.97,.175,.162,.092),(1.054,.151,.198,.115),(1.13,.134,.243,.124),
         (1.195,.122,.266,.125),(1.218,.116,.244,.113),(1.223,.113,.219,.10),
         (1.192,.108,.205,.08)]],'Fleece','thorax',32,.93)
    hood.create(a,'Hood',2,.0095)
    trim=Mesh()
    trim.tube([(0,.196,.906),(0,.262,.978),(0,.272,1.028),(.002,.261,1.139),
               (.001,.246,1.18)],.003,'Hem','thorax',8)
    trim.create(a,'Back seam',1,None)
    collar=Mesh()
    for s in (-1,1):
        collar.tube([(s*x,y,z+(.017 if s==1 and i>4 else 0)) for i,(x,y,z) in enumerate([
              (.228,.109,1.182),(.247,.048,1.173),(.235,-.026,1.15),(.19,-.098,1.127),
              (.116,-.151,1.09),(.051,-.169,1.052),(-.018,-.173,1.024)])],
              [.039,.041,.044,.044,.045,.045,.036],'Fleece','thorax',14)
    collar.create(a,'Wrapped collar',2,.0075)
    def pocket_front(x,z):
        return -.177*sqrt(max(.1,1-(x/.264)**2))-.010 # includes allowance for bevel
    pouch=Mesh(); rows=[]
    # Cushion-shaped pocket with a bent front; reverse path forms the back.
    for z,w in [(.693,.156),(.696,.17),(.704,.17),(.731,.157),(.836,.123),
                (.862,.11),(.868,.102),(.871,.092)]:
        rows.append([(w*sp(cos(i*TAU/28),.8),
                     pocket_front(w*sp(cos(i*TAU/28),.8),z)+.026*sp(sin(i*TAU/28),.55),z)
                     for i in range(28)])
    pouch.rings(rows,'Fleece',spine); pouch.create(a,'Kangaroo',1,.005)
    st=Mesh(); cord=Mesh()
    for s in (-1,1):
        def pc(t):
            x=s*(.149-.046*t); z=.707+.143*t
            return (x,pocket_front(x,z)-.017,z)
        for i in range(7):
            st.tube([pc((i+.13)/7),pc((i+.63)/7)],.0024,'Stitch',spine,7)
        st.tube([(s*.083,-.205,1.057),(s*.083,-.209,1.043)],.017,'Lining','thorax',14)
        cord.tube([(s*x,y,z+.01*s) for x,y,z in [(.081,-.21,1.052),(.09,-.221,1.012),
            (.1,-.226,.975),(.09,-.235,.943),(.075,-.234,.921),(.083,-.227,.887)]],.011,'Cord',spine,12)
        cord.tube([(s*.083,-.227,.888+.01*s),(s*.09,-.227,.854+.01*s)],
                  .014,'Tab',spine,12)
    st.create(a,'Pocket stitches and grommets',1,None)
    cord.create(a,'Tipped cord',2,.004)

def limbs(a,side):
    s=1 if side=='.L' else -1; j=a['joints']
    shoulder,elbow,wrist=[Vector(j[k+side]) for k in ('shoulder','elbow','wrist')]
    def arm(pt):
        return blend('forearm'+side,'upper_arm'+side,(pt[2]-.737)/.192)
    sleeve=Mesh()
    profile=[(-.26,.028),(-.2,.061),(-.09,.081),(0,.088),(.18,.092),
             (.56,.090),(.82,.088),(.93,.092),(1,.090),(1.07,.09),(1.19,.09),
             (1.46,.089),(1.75,.083),(1.82,.085),(1.86,.087),(1.94,.075),(1.98,.063)]
    def arm_at(t):
        return mix2(shoulder,elbow,t) if t<=1 else mix2(elbow,wrist,t-1)
    sleeve.tube([arm_at(t) for t,r in profile],[r for t,r in profile],
                'Fleece',arm,24,caps=False)
    sleeve.create(a,'Sleeve'+side,2,.0085)
    cuff=Mesh(); c=[(1.89,.069),(1.90,.078),(1.94,.079),(2.04,.076),(2.06,.072),(2.071,.064)]
    cuff.tube([arm_at(t) for t,r in c],[r for t,r in c],'Hem','forearm'+side,24,caps=False)
    cuff.create(a,'Cuff'+side,1,.0055)
    threads=Mesh()
    tangent=(wrist-elbow).normalized(); u=tangent.cross(Vector((0,0,1))).normalized(); v=tangent.cross(u)
    for i in range(17):
        t=TAU*i/17; radial=u*cos(t)+v*sin(t)
        threads.tube([arm_at(1.945)+radial*.078,arm_at(2.027)+radial*.076],.0015,'Lining','forearm'+side,6)
    threads.create(a,'Cuff rib'+side,0,0.)
    # Three plump illustrated fingers + articulated thumb, as in a cartoon hand.
    palm=Mesh()
    palm.loft([(s*x,y,z,w,d) for x,y,z,w,d in [
             (.413,-.078,.486,.042,.019),(.414,-.075,.494,.064,.036),
             (.410,-.070,.512,.075,.049),(.405,-.066,.547,.076,.053),
             (.397,-.055,.580,.064,.047),(.395,-.05,.606,.047,.037),
             (.386,-.045,.627,.044,.036)]],'Porcelain','hand'+side,20,.86)
    palm.create(a,'Palm'+side,2,.005)
    fingers=Mesh()
    for label in ('index','middle','ring','thumb'):
        pts=[Vector(j[f'{label}.{i:02d}'+side]) for i in (1,2,3,4)]
        # Nearest segment assignment with graded transitions at each knuckle.
        def skin(p):
            dist,t=min((((Vector(p)-mix2(pts[i],pts[i+1],v)).length_squared,i+v)
                 for i in range(3) for v in [0,.25,.5,.75,1]),key=lambda e:e[0])
            bones=['hand'+side]+[f'{label}.{i:02d}'+side for i in (1,2,3)]
            idx=max(0,min(2,round(t)))
            return blend(bones[idx],bones[idx+1],t-idx+.5)
        path=[mix2(p,q,t) for p,q in zip(pts,pts[1:]) for t in (0,.5)]+[pts[-1]]
        r=.0245 if label!='thumb' else .027
        fingers.tube(path,[r*f for f in [1,.974,1,.966,.941,.912,.887]],'Porcelain',skin,14)
    fingers.create(a,'Digits'+side,1,.004)
    pants=Mesh()
    def leg(pt):
        z=pt[2]
        if z>.555: return blend('thigh'+side,'pelvis',(z-.555)/.169)
        return blend('shin'+side,'thigh'+side,(z-.294)/.181)
    p=[(.107,.121,0,.061,.061),(.119,.121,0,.069,.068),(.145,.121,-.003,.075,.072),
       (.160,.121,0,.079,.077),(.186,.121,.003,.093,.094),(.217,.119,-.006,.096,.103),
       (.29,.116,-.019,.096,.102),(.343,.114,-.03,.098,.103),
       (.375,.112,-.031,.099,.105),(.397,.111,-.032,.098,.104),
       (.437,.110,-.025,.10,.106),(.54,.106,-.009,.101,.108),(.62,.103,0,.101,.116),
       (.677,.103,.002,.104,.113),(.705,.102,.003,.092,.095)]
    def crease(pt,i,t):
        x,y,z=pt
        return (x+.002*s*sin(2*t),y+.002*cos(5*t),z+(.012*sin(t*2+i*.3) if i in (3,4,7,8) else 0))
    pants.loft([(s*x,y,z,rx,ry) for z,x,y,rx,ry in p],'Indigo',leg,22,.91,crease)
    pants.create(a,'Track pants'+side,1,.006)
    piping=Mesh()
    piping.tube([(s*(x+rx*.982),y+.014,z) for z,x,y,rx,ry in p[1:-2]],.004,'Selvage',leg,8)
    piping.create(a,'Trouser piping'+side,1,None)

def build_actor(name='Courtside',palette=None,with_rig=True,sun=SUN,collection=None):
    """Construct one actor at origin. Pass a unique name for every new instance."""
    coll=bpy.data.collections.new(name)
    (collection or bpy.context.scene.collection).children.link(coll)
    j=joints()
    rig=build_rig(name+'.Rig',j,collection=coll) if with_rig else None
    a={'name':name,'height':1.8,'rig':rig,'collection':coll,'joints':j,
       'materials':materials(name,palette,sun),'objects':{}}
    head_and_face(a); body(a)
    for side in ('.L','.R'):
        limbs(a,side); shoes(a,side)
    a['meshes']=list(a['objects'].values())
    bpy.context.view_layer.update()
    return a

def shoes(a,side):
    """Pace high-tops, lofted along the length of the sole and separately skinned."""
    s=1 if side=='.L' else -1
    center=.121*s
    def skin(p): return blend('foot'+side,'toe'+side,(-p[1]-.112)/.05)
    def pt(x,y,z): return (center+s*x,y,z)
    # y stations, lateral half-width, z_min, z_max; power < 1 = softened box.
    def upper(mesh,profile,mat,power=.72,n=24):
        rows=[]
        for y,w,base,top in profile:
            row=[]
            for i in range(n):
                t=TAU*i/n; x=sp(cos(t),power); zn=sp(sin(t),power)
                taper=1-max(zn,0)*.1
                row.append(pt(x*w*taper,y,base+(1+zn)*.5*(top-base)))
            rows.append(row)
        mesh.rings(rows,mat,skin)
    base=[(-.244,.014,.031,.054),(-.238,.049,.023,.055),
      (-.22,.072,.014,.052),(-.197,.081,.008,.05),(-.171,.083,.006,.051),
      (-.139,.083,.006,.051),(-.118,.081,.006,.051),(-.07,.075,.006,.051),
      (-.013,.078,.006,.051),(.055,.08,.006,.054),(.078,.077,.007,.056),
      (.094,.068,.013,.057),(.101,.044,.016,.057),(.104,.017,.022,.057)]
    foam=Mesh()
    upper(foam,base,'Sole',.41)
    foam.create(a,'Sole'+side,1,.0032)
    lugs=Mesh()
    for i in range(17):
        y=-.177+.015*i
        w=.077-abs(y+.168)*.026
        # broad flat contact patches with side grooves, no ink below grade
        lugs.loft([(center,y,z,w*fac,.0067*fac) for z,fac in
                   [(0,.94),(0,.975),(.001,.999),(.004,1),(.01,1),(.011,.94)]],
                   'Tread',skin,20,.31)
    lugs.create(a,'Tread'+side,1,None)
    sneaker=Mesh()
    profile=[(-.239,.022,.043,.062),(-.23,.052,.041,.079),(-.213,.072,.04,.091),
            (-.19,.078,.039,.102),(-.171,.079,.04,.107),(-.143,.078,.04,.113),
            (-.117,.076,.04,.121),(-.096,.074,.04,.142),(-.079,.074,.04,.174),
            (-.060,.077,.04,.183),(-.039,.080,.04,.163),(-.01,.081,.04,.15),
            (.052,.081,.041,.16),(.083,.077,.042,.172),(.097,.057,.044,.172),
            (.100,.032,.045,.157)]
    upper(sneaker,profile,'Ceramic',.62,30)
    sneaker.create(a,'Pace shoe upper'+side,1,.0044)
    uppercap=Mesh()
    upper(uppercap,[(-.243,.02,.046,.058),(-.239,.042,.043,.071),
            (-.225,.066,.042,.09),(-.211,.076,.04,.096),
            (-.203,.079,.041,.10),(-.199,.079,.042,.10)],'Hem',.62)
    # heel counter and a reinforced achilles tab
    upper(uppercap,[(.043,.08,.044,.083),(.054,.082,.04,.102),
           (.084,.081,.043,.125),(.098,.067,.04,.129),
           (.104,.047,.042,.12),(.106,.021,.047,.115)],'Indigo',.62)
    uppercap.create(a,'Pace two caps'+side,1,.0031)
    collar=Mesh()
    # Rolled lip around ankle opening; attached to foot, not the shin.
    arcs=[]
    for i in range(32):
        t=TAU*i/32; row=[]
        for k in range(10):
            v=TAU*k/10; dr=.012*cos(v)
            row.append(pt((.079+dr)*cos(t),.009+(.080+dr)*sin(t),
                          .159+.012*sin(v)+.009*sin(t)+.005*cos(t*2)))
        arcs.append(row)
    collar.rings(arcs,'Foam',skin,cyclic=True)
    # Tongue with widened, embossed crest.
    upper(collar,[(-.18,.028,.098,.109),(-.142,.034,.107,.12),
          (-.114,.038,.111,.136),(-.096,.039,.129,.154),(-.079,.041,.16,.184),
          (-.073,.044,.175,.198),(-.068,.044,.179,.203),
          (-.062,.042,.18,.206),(-.059,.038,.179,.204)],'Indigo',.65)
    collar.create(a,'Pace collar and tongue'+side,1,.0026)
    eyelets=Mesh()
    laces=Mesh()
    zips=Mesh()
    coords=[(-.18,.108),(-.154,.116),(-.13,.123),(-.107,.139),(-.094,.155),(-.082,.178)]
    for i,(y,z) in enumerate(coords):
        for d in (-1,1):
            eyelets.bead(pt(d*.043,y,z-.006),(.0073,.0081,.0061),'Details',skin,10,7)
            eyelets.bead(pt(d*.043,y-.0022,z-.0035),(.0045,.0044,.0046),'Tab',skin,9,6)
        # A broad bar with an alternating crossover at the medial eyelet.
        laces.tube([pt(-.043,y,z-.004),pt(-.028,y-.001,z+.003),pt(0,y-.002,z+.004),
                    pt(.03,y-.001,z+.003),pt(.043,y,z-.004)],.0035,'Cord',skin,9)
        if i:
            d=1 if i%2 else -1; yl,zl=coords[i-1]
            laces.tube([pt(d*.043,yl,zl-.005),pt(d*.047,(y+yl)*.5,(z+zl)*.5-.006),
                        pt(d*.043,y,z-.005)],.003,'Cord',skin,8)
    eyelets.create(a,'Pace eyelets'+side,1,None)
    laces.create(a,'Pace lacing'+side,1,.0012)
    # Stylized open two-stripe mark, curved seam stitching, sidewall support.
    a1=Mesh()
    for d in (-1,1):
        a1.tube([pt(d*x,y,z) for x,y,z in
          [(.077,.041,.098),(.082,.016,.084),(.082,-.018,.067),
            (.08,-.041,.066),(.079,-.084,.083),(.081,-.119,.088),(.082,-.154,.084)]],
                [.010,.010,.009,.009,.008,.008,.006],'Fleece',skin,12)
        a1.tube([pt(d*x,y,z) for x,y,z in
          [(.077,.037,.115),(.082,.018,.108),(.082,-.006,.093),
           (.080,-.028,.089),(.078,-.045,.09)]],
                [.006,.006,.006,.006,.004],'Tab',skin,12)
        a1.tube([pt(d*x,y,z) for x,y,z in
          [(.076,.07,.030),(.081,.02,.027),(.077,-.05,.025),
            (.08,-.095,.025),(.083,-.14,.025),(.083,-.178,.027)]],.008,'Foam',skin,12)
        for k in range(13):
            y=-.179+k*.015
            x=.079+.003*cos((y+.17)*35)
            zips.tube([pt(d*x,y,.054),pt(d*x,y+.006,.054)],.0013,'Details',skin,6)
    # A floating fabric pull loop with a narrow reflective stitched tag.
    a1.tube([pt(0,.095,.14),pt(0,.112,.164),pt(0,.105,.187),
            pt(0,.092,.187),pt(0,.085,.157)],.007,'Tab',skin,10)
    a1.create(a,'Pace chevrons'+side,1,.0018)
    zips.create(a,'Pace stitched welt'+side,0,None)
