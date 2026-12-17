"""Editable street and fair scenery for the one-minute animation.

Everything is built in scene space: the inset is a hollow, camera-local case,
not a baked frame. Night stage has its own enclosed lighting volume. No images,
render calls, or external resources. Coordinates are metres, Z up.
"""
import bpy
import math
from math import pi, sin, cos, tau, copysign
from mathutils import Vector
import random
import court

_PALETTE = {}
def pigment(h, gloss=.73, metal=0., glow=0., grain=0.):
    """Reuse one slot per pigment/finish combination."""
    key=h, gloss, metal, glow, grain
    m=_PALETTE.get(key)
    if m:
        return m
    m=court.material('Neighbourhood / '+h, h, gloss, grain, 38, metal)
    _PALETTE[key]=m
    if glow:
        tree=m.node_tree
        node=tree.nodes.new('ShaderNodeEmission')
        node.inputs['Color'].default_value=(*court.srgb(h),1)
        node.inputs['Strength'].default_value=glow
        tree.links.new(node.outputs[0],tree.nodes.get('Material Output').inputs[0])
        if hasattr(m,'cycles') and hasattr(m.cycles,'emission_sampling'):
            # The scenic tiny bulbs are luminous silhouettes; only actual light
            # objects, not thousands of points, should be sampled for illumination.
            m.cycles.emission_sampling='NONE'
    return m

def flat(h, strength=1.):
    return pigment(h,glow=strength)

def add(ob, parent=None, pos=None):
    bpy.context.collection.objects.link(ob)
    if parent: ob.parent=parent
    if pos is not None: ob.location=pos
    return ob

def group(n, pos=(0.,0.,0.), parent=None):
    ob=add(bpy.data.objects.new(n,None),parent,pos)
    ob.empty_display_type='PLAIN_AXES'; ob.empty_display_size=.12
    return ob

def _pow(x,t):
    return copysign(abs(x)**t,x)

def text3(n,words,p,size,mat,yaw=0.,parent=None,ui=False):
    cv=bpy.data.curves.new(n,'FONT'); cv.body=words
    cv.size=size; cv.align_x='CENTER'; cv.align_y='CENTER'
    cv.extrude=0 if ui else .002; cv.resolution_u=4
    cv.offset=.00015 if ui else .002
    ob=add(bpy.data.objects.new(n,cv),parent,p)
    ob.rotation_euler=(0 if ui else pi*.5,0,yaw)
    ob.data.materials.append(mat)
    return ob

def k(ob,prop,f):
    ob.keyframe_insert(data_path=prop,frame=f)

class Form:
    """Batched quad strips with per-face material slots and smooth flags."""
    def __init__(self):
        self.v=[]; self.f=[]; self.ids=[]; self.mats=[]; self.sm=[]
    def put(self,vs,fs,m,smooth=False):
        base=len(self.v); self.v.extend(vs)
        if isinstance(m,str): m=pigment(m)
        if m not in self.mats: self.mats.append(m)
        slot=self.mats.index(m)
        for face in fs:
            self.f.append(tuple(base+i for i in face))
            self.ids.append(slot); self.sm.append(smooth)
    def emit(self,n,p=(0,0,0),parent=None):
        me=bpy.data.meshes.new(n)
        me.from_pydata(self.v,[],self.f)
        for m in self.mats: me.materials.append(m)
        me.polygons.foreach_set('material_index',self.ids)
        me.polygons.foreach_set('use_smooth',self.sm)
        me.update()
        return add(bpy.data.objects.new(n,me),parent,p)
    def box(self,p,d,m):
        x,y,z=p; a,b,c=(v*.5 for v in d)
        vs=[(x-a,y-b,z-c),(x+a,y-b,z-c),(x+a,y+b,z-c),(x-a,y+b,z-c),
            (x-a,y-b,z+c),(x+a,y-b,z+c),(x+a,y+b,z+c),(x-a,y+b,z+c)]
        self.put(vs,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m)
    def strips(self,rows,m,smooth=True,caps=True):
        n=len(rows[0]); h=len(rows); last=n*(h-1)
        f=[(a*n+i,a*n+(i+1)%n,a*n+(i+1)%n+n,a*n+i+n) for a in range(h-1) for i in range(n)]
        if caps:
            f += [tuple(reversed(range(n))),tuple(range(last,last+n))]
        self.put([tuple(p) for row in rows for p in row],f,m,smooth)
    def loft(self,profiles,m,n=14,power=1.,smooth=True):
        self.strips([[(x+rx*_pow(cos(i*tau/n),power),y+ry*_pow(sin(i*tau/n),power),z)
            for i in range(n)] for x,y,z,rx,ry in profiles],m,smooth)
    def bead(self,p,r,m,n=12,h=7,power=1.):
        x,y,z=p;rx,ry,rz=r
        self.loft([(x,y,z+rz*_pow(sin(t),power),rx*_pow(cos(t),power),ry*_pow(cos(t),power))
                   for t in [-pi/2+.045+(pi-.09)*i/(h-1) for i in range(h)]],m,n,power)
    def tube(self,ps,r,m,n=8,smooth=True):
        pts=list(map(Vector,ps)); rows=[]; u=Vector((0.,1.,0.))
        for j,c in enumerate(pts):
            t=(pts[min(j+1,len(pts)-1)]-pts[max(j-1,0)]).normalized()
            u=u-t*u.dot(t)
            if u.length<1.e-5: u=t.orthogonal()
            u.normalize(); v=t.cross(u)
            radius=r[j] if isinstance(r,(list,tuple)) else r
            rows.append([c+radius*(u*cos(i*tau/n)+v*sin(i*tau/n)) for i in range(n)])
        self.strips(rows,m,smooth=smooth)
    def ring(self,p,r,rim,m,plane='xy',n=28):
        x,y,z=p
        if plane=='xz':
            ps=[(x+r*cos(i*tau/n),y,z+r*sin(i*tau/n)) for i in range(n+1)]
        else:
            ps=[(x+r*cos(i*tau/n),y+r*sin(i*tau/n),z) for i in range(n+1)]
        self.tube(ps,rim,m,6)
    def star(self,p,r,m,points=5):
        x,y,z=p;vs=[(x,y,z)]
        for j in range(points*2):
            a=j*pi/points+.5*pi
            f=.47 if j%2 else 1
            vs.append((x+r*f*cos(a),y,z+r*f*sin(a)))
        self.put(vs,[(0,i+1,(i+1)%(points*2)+1) for i in range(points*2)],m)
    def rect(self,x,y,z,w,h,r,m,cut=0.,res=6):
        """Rounded XY plane, optionally a ring with a real cutout."""
        def points(inset):
            a,b,t=w*.5-inset,h*.5-inset,max(.00002,r-inset)
            pts=[]
            for i,(cx,cy) in enumerate([(a-t,b-t),(-a+t,b-t),(-a+t,-b+t),(a-t,-b+t)]):
                for j in range(res+1):
                    arc=(i+j/res)*pi*.5
                    pts.append((x+cx+t*cos(arc),y+cy+t*sin(arc),z))
            return pts
        v=points(0); n=len(v)
        if cut:
            v+=points(cut)
            self.put(v,[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)],m)
        else:
            self.put(v,[tuple(range(n))],m)

def _repaint(o,m):
    if o.data and len(o.data.materials): o.data.materials[0]=m

def _townhouse():
    """Retain window spacing; seat the washing balcony behind the flight arc."""
    enamel=pigment('fffbee',.47,.12)
    cornice=pigment('fffbea',.76,grain=.035)
    pop=[pigment(h,.73) for h in ('08b87c','f35323','1978db','efbf1b','07a1a2')]
    glass=pigment('726d75',.38,.07)
    wood=pigment('e5dcc7',.75)
    pad=pigment('ea4024',.70,grain=.03)
    blue=pigment('1161db',.36,.2)
    objects=list(bpy.context.scene.objects)
    balconies=('Cantilever balcony deck','Balcony rail','Balcony baluster','Tinted balcony planter')
    for o in objects:
        n=o.name; x,y,z=o.location
        if n.startswith(balconies):
            lower=z<7.9
            o.location.x+=5.46 if lower else -5.3
            if n.startswith('Tinted balcony planter'):
                if lower and x<-.9:
                    bpy.data.objects.remove(o,do_unlink=True); continue
                _repaint(o,pigment('f6672b',.64))
                if lower:
                    o.location.x=6.025; o.location.y=5.895
                    o.scale=(1.31,1.21,1.13)
            elif n.startswith('Cantilever'): _repaint(o,cornice)
            elif lower: _repaint(o,enamel)
        elif n.startswith('Far fence'):
            # House wall is the backstop; front rail borders the road only.
            bpy.data.objects.remove(o,do_unlink=True)
        elif n.startswith('Shutter'):
            c=round((x-.20)/2.23)
            col=(2*c+(x>(c*2.23+.2))+int(z>7.7)*3)%5
            _repaint(o,pop[col])
        elif n.startswith('Window '): _repaint(o,wood)
        elif n.startswith('Blue glass'): _repaint(o,glass)
        elif n.startswith('Foam post'): _repaint(o,pad)
        elif n.startswith('Backstop post') or n.startswith('Backboard arm'): _repaint(o,blue)
    g=Form()
    g.box((4.5,7.159,7.73),(39.89,.048,7.64),cornice)
    g.box((4.5,7.55,11.625),(40.4,1.4,.18),wood)
    g.box((4.5,7.49,11.82),(40.6,1.64,.21),'786971')
    g.box((8.75,.42,.025),(.67,.62,.05),'525073')
    # Bracing and bent steel face band on all four edges of the backboard.
    for y in (-.438,1.278):
        g.box((7.05,y,4.45),(.13,.044,1.06),pad)
    for z in (3.945,4.955):
        g.box((7.05,.42,z),(.13,1.74,.047),pad)
    for d in (-1,1):
        g.tube([(8.72,.42,3.41),(7.13,.42+d*.42,4.20)],.038,blue)
        g.tube([(8.72,.42,4.49),(7.13,.42+d*.42,4.73)],.031,blue)
    for j in range(-5,10):
        x=.2+j*2.23
        if 0<=j<5:
            # Soft vertical sheers seen behind the two hanging towels.
            for i in range(17):
                g.box((x-.46+i*.0575,7.055,5.75),(.017,.012,1.38),'958e8d')
        if j%3!=0: continue
        for c in (5.02,8.61):
            if abs(c-5.02)<.1 and abs(x-4.60)<2.7: continue
            if abs(c-8.61)<.1 and abs(x-.40)<2.7: continue
            g.box((x,6.788,c),(.92,.235,.143),'cf5520')
            g.box((x,6.788,c+.087),(.968,.264,.038),'e57725')
            for t in range(9):
                q=x-.37+t*.093
                g.bead((q,6.78,c+.128),(.115,.09,.09+.02*sin(t)),'419237',8,5)
                g.bead((q,6.746,c+.211+.014*cos(t)),(.052,.059,.054),('ffae19','fa897f','ffe538')[t%3],7,5)
    g.emit('Townhouse accents and steel rig')
    # Distant upper floors. Sloped mansard and alternating pilasters.
    h=Form()
    for x in (-11.,-2.2,6.6,15.4,24.2):
        h.box((x,8.12,12.26),(8.78,2.04,1.15),'7c737c')
        h.box((x,8.11,12.84),(8.80,2.08,.11),'423d52')
        for dx in (-3.1,-1.0,1.0,3.1):
            h.box((x+dx,7.04,12.25),(.82,.37,.90),cornice)
            h.box((x+dx,6.835,12.26),(.68,.07,.69),glass)
            h.box((x+dx,7.07,12.71),(.96,.58,.11),'4c4b60')
        h.box((x+.1,7.62,13.14),(.52,.54,.69),wood)
        h.box((x+.1,7.62,13.49),(.66,.6,.12),'a5351b')
    h.emit('Dormers and long roof line')

def _laundry():
    g=Form()
    cream=pigment('fff9e8',.59); metal=pigment('9395a4',.26,.65)
    for x in (2.61,6.59):
        g.tube([(x,6.015,5.05),(x,6.015,6.71)],.022,cream,12)
        g.tube([(x,6.015,6.59),(x,5.95,6.59)],.016,metal)
    g.tube([(2.61,5.95,6.59),(6.59,5.95,6.59)],.0107,cream,16)
    # Woven hamper with alternating wicker weft, handle and folded laundry.
    x,y=3.45,6.27
    for j in range(7):
        g.ring((x,y,4.92+j*.041),.173+.009*j,.012,'317fb3',n=30)
    for j in range(21):
        a=j*tau/21
        g.tube([(x+.168*cos(a),y+.168*sin(a),4.904),(x+.229*cos(a),y+.229*sin(a),5.18)],.012,'68b6c6')
    g.ring((x,y,5.19),.23,.017,'337aad')
    for j,col in enumerate(('e28eae','80c8ff','fff7c2','7675cf')):
        g.bead((x+.076*sin(3*j),y+.079*cos(3*j),5.08+.047*j),(.125,.12,.076),col)
    # Only the right side carries a planter; do not cover the acting space.
    for i in range(10):
        x=5.66+i*.08; z=5.915+.035*sin(i*1.615)
        g.bead((x,5.86,z),(.116,.114,.095),('308e3b','5fba47','2ea646')[i%3])
        for h in range(2):
            g.bead((x+.042*h,5.824+.07*h,z+.072+.02*h),(.050,.043,.052),('e74f6b','ff8392','ff425e')[(i+h)%3])
    g.emit('Balcony | enamel line posts, hamper and potted flowers')
    for i,(x,c) in enumerate(((2.80,'fa3223'),(3.39,'f9ce25'),(3.55,'337bf0'),(4.01,'ff5354'),
                              (4.16,'24b7ab'),(5.75,'ffd115'),(6.24,'f57eab'),(6.48,'3aaeee'))):
        g=Form()
        # Tapered split leaves, steel fulcrum and two spring legs.
        for side in (-1,1):
            g.loft([(0,side*d,z,.016,w) for z,d,w in [
                (-.051,.008,.007),(-.021,.010,.009),(-.006,.016,.009),
                (.009,.016,.009),(.022,.013,.009),(.050,.014,.0085),(.108,.020,.008)]],
                pigment(c,.51),12,.28,False)
        g.tube([(-.021,0,.047),(.021,0,.047)],.0066,metal,12)
        for side in (-1,1):
            g.tube([(side*.018,-.023,.036),(side*.018,-.021,.061),(side*.018,.003,.066),
                    (side*.018,.022,.053),(side*.018,.021,.036)],.002,metal,7)
        g.tube([(-.018,-.023,.036),(.018,-.023,.036)],.0018,metal,7)
        ob=g.emit('Line pin | gold' if i==5 else 'Line pin',(x,5.95,6.59))
        ob.rotation_euler=(.057*sin(i),-.085+.042*cos(i*2),-.29 if i==5 else .07*sin(i))
        if i==5: ob.name='Gold spring | hero insert'
    for ni,(x,width,height,cs) in enumerate(((3.092,.637,.83,('2766bf','4a8bdd','93c6ef')),
                                               (3.783,.501,.612,('f43226','fb6248','fffada')))):
        # Checker cloth geometry follows a rolled hanging hem, with light wind.
        g=Form(); m=[pigment(h,.94) for h in cs]
        nx=22; nz=26
        def pt(u,v):
            return (width*(u-.5)+.027*v*v, .011*sin(4*tau*u)+
                    .035*v*sin(6*pi*u+v*4)+.037*v*v, -v*height-.012*sin(pi*u)*(1-v)-.01*v*cos(6*pi*u))
        for i in range(nx):
            for j in range(nz):
                shade=(i%2)+(j%2)
                g.put([pt(i/nx,j/nz),pt(i/nx,(j+1)/nz),pt((i+1)/nx,(j+1)/nz),pt((i+1)/nx,j/nz)],
                      [(0,1,2,3)],m[shade],True)
        g.tube([pt(i/nx,1.) for i in range(nx+1)],.0065,m[0],6)
        ob=g.emit('Wind | checked linen',(x,5.936,6.588))
        for frame in range(1,1560,24):
            ob.rotation_euler.x=-.081+.084*sin(.061*frame+ni*2.)
            k(ob,'rotation_euler',frame)

def _prizes():
    ink=pigment('291e46',.59)
    blue=pigment('1854ba',.84,grain=.045)
    gold=pigment('ffbf22',.33,.21)
    amber=pigment('ff8a24',.61)
    trim=pigment('fff9df',.67)
    speaker=pigment('242336',.54)
    g=Form()
    # The little blue stall folds up on the street side of the post.
    g.box((11.35,3.60,.482),(2.27,1.01,.94),blue)
    g.box((11.35,3.6,.053),(2.21,.94,.09),ink)
    g.box((11.35,3.6,.976),(2.34,1.08,.09),'4588ef')
    for j in range(16):
        x=10.272+j*.144
        z=.925-.032*cos(j*2.5)
        g.put([(x-.07,3.081,.99),(x-.068,3.050,z),(x+.066,3.050,z+.01),(x+.071,3.081,.99)],[(0,1,2,3)],blue)
    for j in range(30):
        a,b=(j*7)%15,j//15
        g.star((10.34+a*.145,3.086,.185+b*.33+.089*sin(j*1.2)),.026+.014*(j%3==0),trim,4)
    x,y=11.35,3.58
    g.loft([(x,y,1.015,.25,.25),(x,y,1.066,.265,.265),(x,y,1.10,.217,.217),(x,y,1.152,.229,.229)],ink,24)
    g.ring((x,y,1.077),.24,.015,gold)
    g.box((x,y-.235,1.084),(.28,.028,.076),gold)
    # Original duck trophy: drawn profile to tail, curved beak, separate wings.
    g.loft([(x+.02,y,1.15,.145,.13),(x+.01,y,1.191,.286,.21),(x,y,1.30,.346,.24),
            (x,y,1.431,.302,.199),(x-.065,y,1.474,.166,.14),(x-.085,y,1.5,.075,.086)],gold,24)
    g.bead((x-.125,y-.031,1.60),(.195,.188,.187),gold,20,10)
    g.bead((x-.251,y-.182,1.575),(.123,.084,.044),amber,14,7,.75)
    g.bead((x-.229,y-.191,1.65),(.026,.023,.031),ink)
    g.bead((x-.236,y-.21,1.662),(.008,.009,.009),trim)
    g.bead((x+.049,y-.194,1.338),(.18,.071,.087),'f0a317')
    g.tube([(x+.19,y,1.29),(x+.331,y,1.37),(x+.409,y,1.477)],(.127,.064,.01),gold,14)
    # Medal boxes and sashes.
    for j,c in enumerate(('ba4f41','fff1d2','6895ec')):
        h=1.067+j*.051
        g.box((10.641,3.43,h),(.407,.284,.052),c)
        g.box((10.641,3.427,h+.024),(.067,.303,.011),gold)
    g.bead((10.64,3.4,1.216),(.085,.083,.027),gold)
    for x in (9.72,14.02):
        for j in range(3):
            a=tau*j/3.
            g.tube([(x+.45*cos(a),4.2+.45*sin(a),.036),(x,4.2,.66)],.024,speaker)
        g.tube([(x,4.2,.03),(x,4.2,1.81)],.03,speaker)
        g.box((x,4.2,2.03),(.59,.43,.891),speaker)
        for z,r in ((1.88,.185),(2.25,.094)):
            g.ring((x,3.978,z),r,.018,'505165','xz')
            g.bead((x,3.967,z),(.95*r,.038,.95*r),'151524',18,9)
            g.bead((x,3.939,z),(.4*r,.019,.4*r),'3f4056',16,7)
        g.tube([(x,4.3,1.68),(x+.168,4.312,1.35),(x+.16,4.33,.38),
                (x+.18,4.36,.02),(x+.33,4.74,.012),(x+.30,5.54,.012)],.009,speaker,6)
    # Ball badges, show banner and a double door for depth behind the prize.
    for x in (9.18,14.10):
        g.tube([(x,5.59,.0),(x,5.59,3.42)],.038,'a79786')
        g.bead((x,5.59,3.42),(.064,.064,.064),'c3beac')
    g.box((11.64,5.565,2.92),(4.91,.045,.73),trim)
    for z in (2.57,3.27): g.box((11.64,5.526,z),(4.91,.018,.038),blue)
    for x in (9.574,13.706):
        g.bead((x,5.506,2.926),(.254,.044,.253),amber,22,14)
        g.ring((x,5.461,2.926),.247,.011,ink,'xz')
        g.tube([(x-.244,5.449,2.926),(x+.244,5.449,2.926)],.008,ink)
        for j in (-1,0,1):
            g.tube([(x+j*(.132+.048*cos(a*pi/2)),5.45,2.926+a*.244*(1-abs(j)*.179))
                    for a in [k/8 for k in range(-8,9)]],.009,ink)
    text3('Courtyard | banner','GRANDE FINALE   /   DUNK', (11.64,5.520,2.929),.237,ink)
    x=11.35
    g.box((x,6.88,1.304),(2.15,.251,2.609),'dfd0b9')
    for side in (-1,1):
        dx=x+side*.485
        g.box((dx,6.73,1.24),(.955,.103,2.405),'195eae')
        for z in (1.98,1.50):
            g.box((dx,6.669,z),(.785,.025,.387),'254563')
        g.tube([(x+.099*side,6.63,1.051),(x+.099*side,6.63,1.341)],.02,gold)
    g.emit('Street event | sound, trophies and blue double door')

def _streets():
    g=Form(); rng=random.Random(624)
    asphalt=pigment('585773',.86,grain=.138)
    base=pigment('9a6f61',.81)
    paving=[pigment(h,.89,grain=.04) for h in ('ddad85','f1c496','e9b891','d49c7a','e6ba93')]
    # Shorten the orange pass to the padded support. Brick coursing begins
    # outside the landing pad, well beyond the basketball key.
    core=bpy.data.objects.get('Painted key and adjoining orange court')
    if core: core.scale.x=9.04/10.4; core.location.x=4.52
    g.box((0,-.4,-.257),(78,39,.43),asphalt)
    g.box((16.05,-1.19,-.093),(14.01,14.34,.181),base)
    for j in range(42):
        y=-8.176+j*.345
        for i in range(19):
            x=9.385+i*.674+(.337 if j%2 else 0)
            g.box((x,y,-.012),(.663,.333,.026),rng.choice(paving))
        if j%2: g.box((9.212,y,-.012),(.324,.333,.026),rng.choice(paving))
    g.box((9.04,-.95,.0025),(.045,10.60,.007),'fff6e5')
    g.box((-3.10,-8.115,-.068),(24.24,2.55,.17),'c4a481')
    for i in range(-27,28):
        g.box((i*.759,-9.36,-.025),(.751,.22,.17),'e3c8ad')
        if i%3==0: g.box((i*.759,-11.61,-.038),(1.08,.103,.013),'dfdccf')
    g.box((0,-15.27,-.008),(64,3.5,.148),'c5a996')
    for i in range(-23,23):
        g.box((i*1.3,-13.52,.04),(1.286,.23,.143),'d4bba8')
    # Curbs, grating and rails wrap the foreground and the far end.
    for i in range(9):
        x=-15+i*2.22
        g.box((x,-6.804,.544),(.082,.096,1.088),'1f593e')
        if i==8: break
        for j in range(1,12):g.box((x+j*.185,-6.804,.536),(.034,.034,.942),'225240')
    for z in (.091,.984):g.box((-6.0,-6.805,z),(18.18,.055,.057),'275242')
    g.emit('Court and road | brick paving, curbs and end rails')
    _prizes()
    # The street opposite the court: a different roofline, pastel window rhythm
    # and small street-level shops. The front wall is on +Y looking at the court.
    g=Form()
    for j in range(-4,5):
        x=j*7.48
        ztop=(10.59,12.68,11.16,10.74)[j%4]
        g.box((x,-17.84,ztop/2),(7.46,2.30,ztop),('f2dab8','e3c3a7','d4d9dd','f1e6bc')[j%4])
        g.box((x,-17.81,ztop+.196),(7.61,2.57,.427),'796878')
        for z in (.48,3.31,6.54,9.71,ztop):
            g.box((x,-16.575,z),(7.49,.331,.15),'fff0d8')
        for i in range(3):
            q=x+(i-1)*2.32
            for floor in range(3):
                z=1.91+floor*3.18
                if not floor and i!=2 and j%3!=0: continue
                g.box((q,-16.602,z),(1.267,.23,1.68),'fef1d3')
                g.box((q,-16.451,z),(1.072,.081,1.504),'625c71')
                g.box((q,-16.391,z),(.064,.063,1.467),'dfdae5')
                g.box((q,-16.393,z+.19),(1.064,.064,.067),'dfdae5')
                g.box((q,-16.406,z-.839),(1.434,.39,.12),'fff1d3')
                for d in (-1,1):
                    g.box((q+d*.873,-16.508,z),(.399,.216,1.573),
                          ('3268b8','d26037','35997b','ae6d44','bc3932')[(j+floor+i)%5])
        if j%3!=0:
            c=('bc4034','1f6577','e9894a')[j%3]
            g.box((x-1.08,-16.56,1.37),(4.29,.33,2.61),c)
            g.box((x-1.08,-16.291,1.32),(3.975,.258,2.355),'37344c')
            g.box((x-1.08,-16.144,.65),(3.97,.10,.79),'b27b5f')
            for j2 in range(13):
                xx=x-3.08+j2*.3333
                g.put([(xx-.166,-16.638,2.94),(xx-.166,-15.76,2.52),(xx+.166,-15.76,2.52),(xx+.166,-16.638,2.94)],
                      [(0,1,2,3)],c if j2%2==0 else 'ffdec4')
                g.box((xx,-15.76,2.45),(.333,.041,.16),c if j2%2==0 else 'ffdec4')
    g.emit('Opposite shops | mullions, cornices and striped awnings')
    # A shallow distant city, behind the square's smaller park.
    g=Form()
    for i in range(-6,7):
        h=2.53+rng.random()*5
        for d in (-1,1):
            g.box((32*d,-6+i*3.12,h*.5),(3.12,3.18,h),'d7d6d6' if i%2 else 'b8ccdc')
    g.emit('Distant rooftops')
    # Lamp heads and overhead festival ribbons.
    g=Form()
    for x,y in ((-13.4,-8.8),(1.0,-8.8),(10.81,-8.63),(17.4,-4.86),(17.4,4.46)):
        g.tube([(x,y,0),(x,y,.32),(x,y,.481),(x,y,4.07),(x,y+.154,4.38),(x,y+.55,4.47)],
               [.102,.116,.057,.059,.051,.04],'242940',10)
        g.bead((x,y+.527,4.395),(.161,.213,.139),'37344b')
        g.bead((x,y+.541,4.298),(.138,.157,.063),'fff2ce')
    for x in (12.6,18.7):
        g.tube([(x,6.7,4.32),(x,-1.0,3.48),(x,-8.8,4.23)],.012,'443545')
        for i in range(33):
            t=(i+.5)/33; y=6.7-t*15.5; z=3.48+abs(t-.5)*1.655
            g.put([(x,y+.186,z+.017),(x,y-.186,z-.017),(x+.084,y,z-.336)],
                [(0,1,2)],('f34b37','ffcd2b','3269ca','ee8ace','fdf3ea','17b595')[i%6])
    g.emit('Bronze street lights and party garlands')

def _trees():
    rng=random.Random(7219)
    places=[(-11.,-7.8),(-7.8,-8.6),(-.04,-14.18),(5.8,-14.24),(13.05,-14.15),(20.10,-14.12),
            (16.94,-6.68),(18.91,.67),(21.75,5.33),(-15.7,.23),(-18.33,3.12)]
    ink=pigment('5d4b45',.88,grain=.09)
    for i,(x,y) in enumerate(places):
        g=Form();h=3.95+rng.random()*.73
        g.tube([(x,y,.02),(x+.06,y,1.04),(x-.02,y+.035,2.39),(x+.206,y+.052,h)],(.20,.16,.15,.064),ink,11)
        for j in range(5):
            a=tau*j/5+.7
            g.tube([(x+.01,y,2.21+.185*j),(x+.42*cos(a),y+.42*sin(a),h-.65),
                    (x+1.33*cos(a),y+1.33*sin(a),h+.27)],[.119,.097,.029],ink,9)
        g.ring((x,y,.039),.432,.026,'8a857c')
        g.emit('Plane tree | trunk and stone surround')
        g=Form()
        for j in range(10):
            a=tau*j/10
            r=1.42 if j%2==0 else .921
            z=.211 if j%2==0 else .901
            g.bead((r*cos(a),r*sin(a),z+rng.uniform(-.28,.17)),
                   (1.05+rng.random()*.38,1.14,1.03+rng.random()*.37),
                   ('277936','458c35','459739','28732c','317342')[j%5],10,8,.925)
        g.bead((.02,.17,1.241),(1.46,1.51,1.193),'418e2b',10,7)
        o=g.emit('Plane tree | breeze in crown',(x,y,h))
        for f in range(1,1600,43):
            o.rotation_euler=(.01*sin(i+f*.051),.026*sin(i*.6+f*.022),.019*cos(i+f*.04))
            k(o,'rotation_euler',f)

def _extra(name, pos, theta, s, variant, night=False):
    """Reusable crowd puppets; local -Y faces the action."""
    ink=pigment('292141',.8); ivory=pigment('ffefde',.79)
    hair=pigment(('482735','6f534c','854c39','cd8134','2f2936','9e785a')[variant%6])
    coat=pigment(('dc455d','6b62bc','3a92dc','dbac24','26957f','c5613c','9f488f','f398af','74a051')[variant%9])
    trousers=pigment(('252647','414269','263f62','554168')[variant%4])
    body=Form()
    body.loft([(0,0,z,rx,ry) for z,rx,ry in [(.514,.149,.118),(.549,.197,.128),(.69,.191,.119),
             (.833,.176,.115),(.953,.197,.101),(1.007,.158,.092),(1.022,.093,.087)]],coat,10,.86)
    body.loft([(0,0,z,rx,ry) for z,rx,ry in [(.50,.155,.119),(.526,.177,.128),(.55,.185,.121)]],trousers,10)
    body.ring((0,0,1.017),.072,.019,ivory,'xy',12)
    body.tube([(0,0,.96),(0,0,1.109)],.058,ivory)
    body.bead((0,-.032,1.221),(.216,.202,.222),ivory,14,9)
    for side in (-1,1):
        body.bead((.194*side,-.022,1.217),(.035,.04,.051),ivory,8,5)
        body.bead((side*.077,-.225,1.233),(.016,.011,.032),ink,8,5)
        body.tube([(side*.031,-.220,1.278),(side*.089,-.208,1.295),
                   (side*.125,-.192,1.282)],.008,ink,5)
        if variant%4==0:
            body.ring((.074*side,-.235,1.226),.049,.007,ink,'xz',10)
            body.tube([(0,-.24,1.226),(.03*side,-.24,1.226)],.006,ink,6)
        if variant%3==2: body.bead((side*.207,.027,1.097),(.071,.098,.188),hair,9,7)
        if variant%3==1: body.bead((side*.154,.115,1.305),(.076,.11,.113),hair,9,6)
        if variant%5==3:
            body.bead((side*.163,.108,1.375),(.123,.103,.104),hair,9,7)
            body.bead((side*.176,.124,1.497),(.081,.066,.079),hair,9,6)
    if variant%3==0:
        body.bead((0,-.223,1.16),(.029,.012,.031),ink,8,5)
    else:
        body.tube([(-.05,-.219,1.175),(-.012,-.225,1.147),(.018,-.225,1.148),(.054,-.213,1.175)],.009,ink,6)
    body.loft([(0,.015,z,rx,ry) for z,rx,ry in [(1.323,.208,.211),(1.363,.221,.208),
              (1.439,.167,.149),(1.463,.107,.093),(1.469,.033,.03)]],hair,12,.9)
    body.bead((0,.066,1.257),(.213,.182,.211),hair,12,8)
    if variant%4==2:
        body.bead((0,-.091,1.369),(.226,.242,.044),coat,12,6)
        body.bead((0,.01,1.408),(.223,.214,.106),coat,12,7)
        body.bead((0,0,1.506),(.031,.033,.027),ivory,7,5)
    elif variant%4==3:
        body.tube([(-.143,-.134,1.346),(-.062,-.184,1.365),(.119,-.112,1.391)],[.031,.041,.056],hair)
    if variant%2==1:
        body.star((0,-.13,.785),.079,ivory)
        body.tube([(-.099,-.092,.683),(.0,-.13,.67),(.099,-.092,.683)],.011,ivory,6)
    else:
        body.tube([(0,-.094,.999),(0,-.125,.829),(0,-.131,.555)],.007,ivory,6)
    for side in (-1,1):
        # Joggers, turned feet and lace badges.
        dx=.093*side
        body.tube([(dx,0,.53),(dx+.016*side,-.018,.329),(dx+.019*side,0,.086)], [.093,.084,.067],trousers,9)
        body.bead((dx+.018*side,-.054,.064),(.084,.153,.064),ink,9,6,.82)
        body.bead((dx+.018*side,-.06,.029),(.087,.156,.025),ivory,9,5,.75)
    root=body.emit(name,pos); root.rotation_euler.z=theta
    frames=list(range(1456,1515,11)) if night else list(range(1,1510,21))
    for f in frames:
        amp=.008 if night else (.029 if 856<f<988 else .008)
        v=amp*sin(.213*f+variant*4.67)
        root.scale=(s*(1-v/3),s,s*(1+v)); k(root,'scale',f)
    for side in (-1,1):
        arm=Form()
        cheer=(not night and (variant+side)%3!=0)
        if cheer:
            pts=[(0,0,0),(.101*side,-.032,.109),(.15*side,-.062,.285)]
        else:
            pts=[(0,0,0),(.046*side,.024,-.183),(.07*side,-.080,-.335)]
        arm.tube(pts,[.071,.062,.049],coat,8)
        pt=Vector(pts[-1])
        arm.bead(tuple(pt+Vector((0,-.01,.046 if cheer else -.045))),(.056,.053,.069),ivory,8,6)
        arm.bead(tuple(pt+Vector((-.046*side,-.016,.018 if cheer else -.025))),(.028,.03,.042),ivory,7,5)
        ob=arm.emit('Applause' if cheer else 'Resting hand',(.177*side,0,.953),root)
        for f in frames:
            phase=f*.146+variant+.22*side
            amp=.084 if not cheer else (.87 if 850<f<996 else .28)
            ob.rotation_euler=(.06+.09*sin(phase),side*amp*cos(phase),.019*sin(phase))
            k(ob,'rotation_euler',f)
    return root

def _crowd():
    rng=random.Random(123)
    for j in range(19):
        for row in range(2):
            if row and j%4==2: continue
            y=-7.069+.632*j+row*.294; x=15.47+.67*row+.095*rng.random()
            _extra('Gallery | east',(x,y,.003),-pi/2+rng.uniform(-.2,.2),.889+.25*rng.random(),3*j+4*row+1)
    for j in range(8):
        _extra('Gallery | street',(9.41+j*.704,-7.569-.10*cos(j),.003),pi-.374+.19*sin(j),.94+.18*rng.random(),j+3)

def _area(n,p,target,h,energy,size):
    d=bpy.data.lights.new(n,'AREA'); d.shape='DISK'; d.size=size
    d.energy=energy; d.color=court.srgb(h)
    o=add(bpy.data.objects.new(n,d),pos=p)
    o.rotation_euler=(Vector(target)-Vector(p)).to_track_quat('-Z','Y').to_euler()
    return o

def _claw():
    # The jaw endpoints, unlike a card effect, are actual pivoted linkages.
    light=flat('fff8ed',1.21); dark=pigment('6e5766',.33,.65)
    crimson=pigment('ff4649',.30,.14)
    crown=group('Crane | sliding cab',(100.,5.92,2.27))
    g=Form()
    g.tube([(0,0,.0),(0,0,.63)],.014,dark,14)
    g.loft([(0,0,z,r,r) for z,r in [(-.036,.053),(-.018,.065),(.015,.065),(.037,.041)]],light,16)
    g.tube([(0,.008,-.035),(0,.008,-.32)],.014,'efd9cd',12)
    g.bead((0,.008,-.323),(.026,.026,.027),crimson,16,9)
    g.emit('Steel carriage and spindle',parent=crown)
    for side in (-1,1):
        g=Form(); dx=side
        g.tube([(0,0,0),(.087*dx,0,-.085),(.115*dx,0,-.181),(.084*dx,0,-.278),(.038*dx,0,-.324)],
                (.018,.022,.023,.018,.014),light,12)
        g.bead((.038*dx,0,-.324),(.029,.029,.028),crimson,14,9)
        g.bead((0,0,0),(.021,.024,.021),dark,12,7)
        o=g.emit('Left gripper' if side<0 else 'Right gripper',(side*.056,0,-.018),crown)
        for f,t in ((1457,-.128),(1464,.019),(1471,-.095),(1487,-.023),(1500,.07)):
            o.rotation_euler.y=t*side; k(o,'rotation_euler',f)
    for f,x,z in ((1457,99.995,2.293),(1463,100.,2.271),(1472,100.014,2.263),(1489,100.06,2.1),(1500,100.08,2.012)):
        crown.location=(x,5.92,z); k(crown,'location',f)

def _cabinet():
    g=Form();rng=random.Random(27)
    jewel=flat('fff1e1',1.36); gold=flat('ffd956',1.12)
    magenta=flat('ff8eca',1.23); lilac=flat('a858fc',.78)
    pink='af387c'
    g.box((100,6.73,1.513),(4.96,1.49,3.10),'4d2446')
    # Deep lilac inset. The foremost crane floats in front of this plane.
    for i,c in enumerate(('1c8d94','b33983','d7772f')):
        x=98.49+1.51*i
        g.box((x,6.029,1.49),(1.495,.26,2.894),c)
        g.box((x,5.884,1.919),(1.338,.059,1.408),'4b3064' if i!=1 else flat('9651dd',.68))
        for side in (-1,1):
            g.box((x+side*.663,5.805,1.917),(.056,.098,1.408),gold)
            for j in range(9):
                g.bead((x+side*.665,5.735,1.316+.155*j),(.025,.024,.028),jewel,7,4)
        for j in range(12):
            g.bead((x-.551+j*.10,5.845,2.603),(.018,.013,.018),jewel,8,5)
        for j in range(22):
            g.star((x+rng.uniform(-.609,.609),5.841,rng.uniform(1.478,2.589)),
                   rng.uniform(.012,.061),rng.choice([jewel,magenta,gold]),4+(j%2))
        g.box((x,5.811,1.034),(1.433,.32,.312),c)
        g.box((x,5.797,1.192),(1.42,.46,.084),'ff9e63')
        g.tube([(x+.26,5.67,1.23),(x+.26,5.67,1.345)],.018,'404258',10)
        g.bead((x+.26,5.67,1.366),(.055,.055,.052),pink,12,7)
        g.bead((x+.055,5.66,1.243),(.049,.05,.028),jewel)
        g.box((x,5.884,.425),(.69,.082,.369),'30213b')
        g.box((x,5.842,.59),(.701,.099,.052),'ffcd8c')
        g.box((x,5.831,2.807),(1.35,.132,.347),('08aba6','dc448c','ef8c3c')[i])
        text3('Arcade / marquee',('LUNE','ÉTOILES','SOLEIL')[i],(x,5.952,2.814),.214,jewel)
        for j in range(5):
            dx=x-.49+j*.233
            # Plush prizes with ears and embroidered faces.
            h=1.412+.033*sin(j)
            toy=rng.choice(['db8e3a','d378ab','9662aa','f4cb71','31a094'])
            g.bead((dx,5.777,h-.112),(.096,.079,.117),toy,8,5)
            g.bead((dx,5.777,h+.02),(.123,.104,.116),toy,9,6)
            for side in (-1,1):
                g.bead((dx+side*.076,5.768,h+.115),(.051,.046,.049),toy,7,6)
                g.bead((dx+side*.041,5.669,h+.025),(.012,.013,.017),'271a38',6,4)
            g.bead((dx,5.669,h),(.018,.017,.016),'493350',6,4)
    # A stepped blue-violet lintel with independent awning scallops.
    g.box((100,6.262,3.236),(5.01,1.59,.32),'46254e')
    for i in range(15):
        x=97.746+.322*i
        m='b73341' if i%2==0 else 'ffdbb8'
        g.put([(x-.161,6.61,3.548),(x-.161,5.23,3.143),(x+.161,5.23,3.143),(x+.161,6.61,3.548)],
              [(0,1,2,3)],m)
        g.bead((x,5.234,3.087),(.164,.073,.169),m,10,6,.71)
        g.bead((x,5.15,3.103),(.032,.032,.032),jewel,8,6)
    g.box((100,5.89,4.013),(4.83,.21,.806),'362049')
    g.box((100,5.763,4.013),(4.65,.064,.661),'88398d')
    for i in range(27):
        for side in (-1,1):
            g.bead((97.764+i*.172,5.69,4.012+.327*side),(.031,.028,.029),
                   jewel if i%3 else magenta,7,4)
    text3('Prizes / title','PÊCHE AUX ÉTOILES',(100,5.90,4.013),.382,flat('ffedc8',1.13))
    # Close insert: foreground opening with +Y depth behind the actual claw.
    g.emit('Carnival | kinetic crane arcade',(0,.21,0))
    _claw()

def _night():
    """A blacked-out soundstage; no world light changes in the day scenes."""
    g=Form();rng=random.Random(663)
    dark=pigment('1f172f',.92)
    g.box((100,1,-.083),(43,34,.166),pigment('6e5148',.95,grain=.18))
    g.box((100,1,15),(44,35,.2),dark)
    g.box((100,-15,7.5),(44,.2,15),dark)
    g.box((100,17,7.5),(44,.2,15),flat('29223f',.77))
    for d in (-1,1):
        g.box((100+d*21,1,7.5),(.3,35,15),dark)
    for j in range(28):
        x=80+j*1.49; h=2.01+1.31*rng.random()
        g.box((x,13.,h*.5),(1.502,.23,h),'393346')
        g.bead((x,13,h),(1.63,1.05,1.53),dark,10,7)
    bulbs=['ff6d71','ffdf9c','ffda47','e789de','fff3dc']
    for j,y in enumerate((-.91,1.66,4.08,6.88)):
        h=4.12+j*.36
        pts=[(100+i*.294,y,h+.037*i*i/4) for i in range(-27,28)]
        g.tube(pts,.013,'493641',5)
        for t,(x,y,z) in enumerate(pts):
            if t%6==0:
                c=flat(rng.choice(bulbs),1.34); r=.086
            else:
                c=flat('fff4e5',1.37); r=.029
            g.bead((x,y,z-.074),(r,r,r*1.08),c,7,5)
    # Distant ferris wheel; lights carry its silhouette in a deep blue dome.
    rim=flat('9473bc',.62); lamps=flat('ffd7a0',1.14)
    cx,cy,cz=106.07,12.43,5.962
    for r in (3.10,3.38):g.ring((cx,cy,cz),r,.023,rim,'xz',64)
    for i in range(24):
        a=tau*i/24; x=cx+3.24*cos(a); z=cz+3.24*sin(a)
        g.tube([(cx,cy,cz),(x,cy,z)],.013,rim,5)
        g.bead((x,cy-.045,z),(.055,.031,.051),lamps,7,5)
        if i%3==0:
            g.bead((x,cy-.076,z-.17),(.245,.14,.14),'962e4a',9,6,.68)
    for d in (-1,1):g.tube([(cx+d*1.63,cy,.119),(cx,cy,cz)],.079,'44354a')
    g.emit('Fair | tent, lantern arcs, wheel and canopy')
    for side in (-1,1):
        g=Form()
        cx=100+side*5.08;cy=1.27
        red='ad3347' if side>0 else 'dc6096'; pale='ffe2d0'
        g.box((0,.317,.53),(6.0,1.56,1.05),red)
        g.box((0,-.47,.54),(5.88,.122,.747),pale)
        g.box((0,-.031,1.093),(6.12,1.06,.091),'e5bd8c')
        g.box((0,.94,1.91),(6.0,.3,1.89),'695064')
        for d in (-1,1):
            g.box((d*2.84,-.38,1.6),(.123,.13,3.17),'714640')
        for i in range(19):
            x=-2.834+i*.315;c=red if i%2==0 else pale
            g.put([(x-.1575,1.002,3.73),(x-.1575,-.81,3.021),(x+.1575,-.81,3.021),(x+.1575,1.002,3.73)],
               [(0,1,2,3)],c)
            g.bead((x,-.819,2.938),(.157,.085,.175),c,9,6,.69)
            g.bead((x,-.86,2.744),(.031,.034,.039),flat('ffdfa6',1.23),7,5)
        for i in range(11):
            x=-2.5+i*.50
            c=('f5bfd2','f399bf','efb98e','cf7bbb')[i%4]
            g.tube([(x,-.154,1.11),(x,-.154,1.54)],.016,pale,6)
            if side<0:
                g.bead((x,-.154,1.623),(.189,.198,.252),c,10,7)
                g.bead((x+.042,-.153,1.77),(.154,.196,.237),c,10,7)
            else:
                g.bead((x,-.154,1.245),(.144,.161,.137),'b82944',10,7)
        g.box((0,-.16,3.921),(4.43,.23,.711),pale)
        g.box((0,-.296,3.921),(4.316,.081,.604),red)
        parent=group('Confectioner' if side<0 else 'Toffee apples',(cx,cy,0))
        parent.rotation_euler.z=-side*pi*.5
        g.emit('Candy stall | awning and sweets',parent=parent)
        text3('Candy stall | fascia','Barbe à papa' if side<0 else "Pommes d'amour",
              (0,-.355,3.93),.412,flat('ffeacd',1.12),parent=parent)
    for j,(x,y,theta,scale) in enumerate(((96.5,.57,1.29,1.07),(97.16,3.37,2.64,1.04),
                                           (102.51,-.31,-1.35,1.25),(103.32,-.27,1.48,1.17),
                                           (97.26,6.94,2.87,.97),(103.01,6.53,-2.9,1.06),
                                           (98.47,5.07,3.18,.95),(96.78,-1.93,-1.64,1.06))):
        _extra('After dark | visitors',(x,y,.002),theta,scale,j+5,True)
    _cabinet()
    _area('Arcade | warm festoons',(100,1.22,6.54),(100,2,0),'ffc999',602,6.)
    _area('Arcade | lavender fill',(100,-4.12,3.71),(100,2.,1.29),'acaaff',410,4.5)
    _area('Arcade | booth light',(100,4.22,3.26),(100,5.92,1.74),'ffacd7',117,1.87)
    _area('Candy | pink bounce',(97.3,.59,2.86),(95.07,.67,1.14),'ff9eae',72,1.77)
    _area('Candy | amber bounce',(102.5,1.63,2.69),(105.,1.1,1.45),'ff9949',67,1.87)

# Camera-local units are fractions of sensor width: the visible image is
# [-.5,.5] by [-.28125,.28125]. The plate has no sampled picture or baked sky.
def _plate(camera,first,last,label):
    from animation_compat import iter_curves
    radius=max(.34,3*camera.data.clip_start)
    root=group(label,(0,0,-radius),camera)
    lens=next((c for c in iter_curves(camera.data) if c.data_path=='lens'),None)
    if lens is not None:
        for f in range(first,last+1,3):
            root.scale=(radius*camera.data.sensor_width / lens.evaluate(f),)*3
            k(root,'scale',f)
        root.scale=(radius*camera.data.sensor_width / lens.evaluate(last),)*3
        k(root,'scale',last)
    else:
        root.scale=(radius*camera.data.sensor_width/camera.data.lens,)*3
    return root

def _isolate(plate,first,last):
    # Camera-space accessories are only visible to their own lens and dates.
    for ob in plate.children_recursive:
        if ob.type=='EMPTY': continue
        for attr in ('visible_shadow','visible_glossy','visible_diffuse','visible_volume_scatter','visible_transmission'):
            if hasattr(ob,attr): setattr(ob,attr,False)
        for f,q in ((first-1,True),(first,False),(last,False),(last+1,True)):
            ob.hide_render=q; k(ob,'hide_render',f)
            ob.hide_viewport=q; k(ob,'hide_viewport',f)

def _interp(f,keys):
    if f<=keys[0][0]: return keys[0][1]
    for a,b in zip(keys,keys[1:]):
        if f<=b[0]:
            u=(f-a[0])/(b[0]-a[0]);return a[1]+(b[1]-a[1])*u
    return keys[-1][1]

def phone(camera,first,last,slow=False):
    """Original playback indicator and shell surrounding a live 3D view."""
    root=_plate(camera,first,last,'Handheld | viewfinder')
    rim=flat('201c36');glint=flat('ffe18a');amber=flat('f0a633')
    white=flat('fffaf3');bar=flat('ece3da',.74); red=flat('eb405c')
    g=Form()
    g.rect(0,0,0,.873,.511,.057,rim,cut=.036,res=11)
    g.rect(0,0,.0008,.856,.498,.048,amber,cut=.008,res=11)
    g.rect(0,0,.0011,.854,.495,.047,glint,cut=.003,res=11)
    g.rect(0,.001,.0013,.805,.445,.025,flat('313045'),cut=.005,res=11)
    # Simplified glove, tangent to the shell. Double contour layers.
    for x,y,w,h,a in ((.497,.004,.134,.137,.057),(.425,.087,.041,.029,.014),(.421,-.001,.056,.039,.019)):
        g.rect(x,y,.0018,w,h,a,rim)
        g.rect(x,y,.0021,w-.0055,h-.0055,a-.0026,white)
    # Playback markers. A hollow interior keeps the actual animated court visible.
    g.rect(.018,-.1828,.002,.638,.005,.0019,bar)
    if slow:
        for s in (-1,1):
            g.rect(-.347+s*.005,-.181,.002,.006,.025,.001,white)
        g.rect(.337,.171,.002,.089,.037,.016,flat('392e49'))
        text3('Playback speed','×0.25',(.337,.171,.0029),.024,white,parent=root,ui=True)
    else:
        for x,d in ((-.355,.02),(-.329,.012)):
            g.put([(x,-.195,.002),(x+d,-.183,.002),(x,-.171,.002)],[(0,1,2)],white)
        g.rect(-.313,-.183,.002,.0035,.021,.0007,white)
    g.emit('Handheld | gold seam, case, controls and grip',parent=root)
    g=Form()
    g.rect(.5,0,0,1,.0054,.002,red)
    track=g.emit('Replay | played duration',(-.301,-.1828,.0023),root)
    g=Form()
    g.rect(0,0,0,.027,.027,.0133,rim);g.rect(0,0,.0004,.023,.023,.0114,white)
    cursor=g.emit('Replay | playhead',parent=root)
    keys=[(1090,.19),(1104,.32)] if slow else [(1203,.30),(1227,.37),(1234,.62),(1248,.89),(1261,.42),(1270,.46),(1292,.53)]
    for f,u in keys:
        x=.638*u
        track.scale.x=x; k(track,'scale',f)
        cursor.location=(-.301+x,-.1828,.0026); k(cursor,'location',f)
    _isolate(root,first,last)

def caption(camera,first,last):
    root=_plate(camera,first,last,'Flashback | date bug')
    g=Form();ink=flat('211449')
    g.rect(-.384,.226,0,.166,.057,.026,ink)
    g.rect(-.384,.226,.001,.16,.050,.025,flat('fffdfc'))
    g.emit('Flashback | date plaque',parent=root)
    text3('Flashback | date','Hier soir',(-.384,.226,.0016),.032,ink,parent=root,ui=True)
    _isolate(root,first,last)

def reaction(camera,first,last):
    """A tiny independent cutout puppet and a thumb button bounce across cuts."""
    root=_plate(camera,first,last,'Cutaway | reaction badge')
    ink=flat('251348'); ivory=flat('fffaf5'); red=flat('dc3542')
    g=Form();g.rect(0,-.016,0,.029,.033,.007,ink)
    g.rect(0,-.016,.0001,.025,.029,.006,red)
    for d in (-1,1):
        g.rect(.009*d,-.036,.0003,.011,.016,.004,ink)
        g.rect(.01*d,-.042,.0004,.016,.007,.003,ink)
        g.rect(.01*d,-.042,.0005,.013,.004,.002,ivory)
        g.rect(.017*d,-.016,.0005,.015,.012,.005,ink)
        g.rect(.017*d,-.016,.0006,.012,.009,.004,red)
        g.rect(.025*d,-.015,.0007,.011,.010,.0045,ink)
        g.rect(.025*d,-.015,.0008,.008,.007,.003,ivory)
    g.rect(0,.012,.0008,.047,.047,.023,ink,0,8)
    g.rect(0,.012,.0009,.043,.043,.021,ivory,0,8)
    for d in (-1,1):
        g.rect(.008*d,.013,.001,.004,.008,.002,ink)
        g.rect(.009*d,.021,.001,.009,.002,.001,ink)
    g.rect(0,.004,.001,.008,.003,.001,ink)
    hero=g.emit('Cheer | tiny supporter',parent=root)
    thumb=[]
    for shade in (ivory,flat('3985fa')):
        g=Form()
        for m,z,pad in ((ink,0,.002),(shade,.0002,0)):
            g.rect(-.021,-.005,z,.009+pad*2,.023+pad*2,.003,m)
            g.rect(.003,-.005,z,.031+pad*2,.027+pad*2,.005,m)
            g.rect(.001,.011,z,.010+pad*2,.023+pad*2,.0047,m)
            for h in range(3):
                g.rect(.018-h*.0015,.004-.008*h,z+.00001*h,.007+pad*2,.009+pad*2,.003,m)
        thumb.append(g.emit('Cheer | approval',parent=root))
    for f in range(first,last+1):
        x=_interp(f,[(566,-.307),(583,-.367),(636,-.363),(654,-.397),(671,-.431),(690,-.43),(728,-.461)])
        y=_interp(f,[(566,-.295),(575,-.232),(642,-.232),(650,-.209),(655,-.236),
                     (669,-.241),(681,-.231),(712,-.232),(724,-.229),(728,-.33)])
        hero.location=(x,y+.0033*sin(.51*f),.002)
        hero.rotation_euler.z=.095*sin(.31*f)
        k(hero,'location',f);k(hero,'rotation_euler',f)
        xp=_interp(f,[(566,-.428),(642,-.428),(658,-.407),(676,-.305),(701,-.279),(728,-.214)])
        yp=_interp(f,[(566,-.30),(574,-.218),(650,-.218),(660,-.16),(673,-.215),(707,-.23),(728,-.319)])
        size=_interp(f,[(566,.14),(578,1.),(645,1.),(651,1.25),(681,1.07),(704,1.),(720,.98),(728,.13)])
        for j,ob in enumerate(thumb):
            ob.location=(xp,yp,.001); k(ob,'location',f)
            ob.rotation_euler.z=.094*cos(f*.31);k(ob,'rotation_euler',f)
            ob.scale=(size if j==int(f>=651) else .00001,)*3;k(ob,'scale',f)
    _isolate(root,first,last)

def build(scene):
    _PALETTE.clear()
    _townhouse()
    _laundry()
    _streets()
    _trees()
    _crowd()
    _night()
