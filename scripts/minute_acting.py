"""Baked performance for the minute cut. All times are 1-based at 25 fps.
The editorial blocking is available without loading Blender. Coordinates here
are in metres; yaw zero looks down -Y, 90 looks down the length of the court.
"""
from math import sin,cos,radians,pi
from bisect import bisect_right

PARK=(0.,0.,-40.)
LEDGE=(4.60,6.30,4.885)
RADIUS=.134
CUTS=(1,67,139,193,211,227,333,391,441,483,501,525,569,609,686,706,
      733,793,821,850,894,944,986,1037,1090,1105,1123,1203,1293,1311,
      1329,1369,1401,1420,1457,1473,1501)


def _s(t,a,b):
    f=max(0.,min(1.,(t-a)/(b-a)))
    return f*f*(3-2*f)


def _window(t,a,b,c,d):
    return _s(t,a,b)*(1-_s(t,c,d))


def _mix(a,b,u):
    return tuple(x+(y-x)*u for x,y in zip(a,b))


def _sample(f,keys):
    """Hermite interpolation with shape-preserving tangents at every extreme."""
    if f<=keys[0][0]: return keys[0][1:]
    if f>=keys[-1][0]: return keys[-1][1:]
    i=bisect_right(keys,(f,float("inf")))-1
    a,b=keys[i],keys[i+1]
    if f==a[0]: return a[1:]
    dt=b[0]-a[0]; t=(f-a[0])/dt
    def slope(j,k):
        m,n=keys[j],keys[j+1]
        return (n[k]-m[k])/(n[0]-m[0])
    def tangent(j,k):
        if not (0<j<len(keys)-1): return 0.
        u,v=slope(j-1,k),slope(j,k)
        return 2*u*v/(u+v) if u*v>0 else 0.
    return tuple(a[k]+(b[k]-a[k])*t*t*(3-2*t)+dt*t*(1-t)*(
                 (1-t)*tangent(i,k)-t*tangent(i+1,k)) for k in range(1,len(a)))


def _v(t,*k):
    return _sample(t,k)[0]


def _world(p,yaw,v):
    x,y,z=v; a=radians(yaw)
    return (p[0]+x*cos(a)-y*sin(a),p[1]+x*sin(a)+y*cos(a),p[2]+z)


# Distinct curves in the two takes: the first drifts and stalls, the second
# bends toward the railing, then carves a diagonal on the way to the hoop.
FIRST=((224,.370,.004,1.188,90),(225,.385,.004,1.3288,90),
 (226,.402,.004,1.463,90),(234,.71,.278,2.36,88),
 (250,2.22,1.76,3.54,81),(268,3.98,3.62,4.21,79),
 (287,4.76,4.52,4.48,82),(317,4.94,4.68,4.565,89),
 (346,4.97,4.72,4.52,92),(372,4.98,4.74,4.50,111),
 (391,5.02,4.72,4.48,138),(410,5.04,4.70,4.46,170),
 (438,5.02,4.70,4.49,184),(471,5.03,4.72,4.44,188),
 (505,5.01,4.68,4.39,186),(524,5.04,4.65,4.31,182),
 (530,5.75,4.29,4.05,132),(538,7.48,3.10,2.98,94),
 (545,9.02,2.26,1.36,74),(549,9.52,2.01,.165,68),
 (551,9.55,2.00,-.219,67),(555,9.55,2.,-.105,67),
 (563,9.55,2.,-.023,67),(580,9.55,2.,-.035,67),
 (596,9.55,2.,-.019,164),(612,9.55,2.,-.020,216),
 (654,9.55,2.,-.020,216),(671,9.55,2.,-.022,90),
 (693,9.55,2.,-.024,90),(701,9.55,2.,-.329,90),(705,9.55,2.,-.175,90))

SECOND=((706,.37,0,-.055,-90),(716,-.16,0,-.064,-90),
 (722,-.445,0,-.056,-64),(731,-.46,0,-.029,86),(734,-.46,0,-.025,90),
 (791,-.46,0,-.027,90),(795,-.243,0,-.067,90),
 (802,.568,.016,-.065,90),(806,1.05,.021,-.07,90),
 (809,1.292,.038,-.184,92),(811,1.382,.051,-.052,93),
 (812,1.413,.072,.055,95),(815,1.52,.264,.823,99),
 (820,1.898,1.31,2.273,108),(826,2.86,3.98,3.49,109),
 (834,3.822,5.22,4.48,98),(841,4.018,5.32,4.571,93),
 (848,4.16,5.25,4.53,87),(855,4.62,3.02,4.44,66),
 (862,5.27,1.08,4.25,63),(869,5.69,.57,3.86,79),
 (874,5.988,.435,3.424,89),(877,6.17,.42,3.106,90),
 (880,6.27,.42,2.779,90),(883,6.275,.42,2.598,90),
 (888,6.25,.42,2.66,90),(899,6.20,.42,2.619,90),
 (906,6.243,.42,2.637,90),(913,6.24,.42,2.593,90),
 (917,6.215,.42,2.24,90),(924,6.154,.42,.594,90),
 (926,6.12,.42,.025,90),(928,6.12,.42,-.197,90),
 (934,6.12,.42,-.006,90),(942,6.12,.42,-.028,90),
 (959,6.12,.42,-.016,90),(979,6.12,.42,-.024,90),
 (1000,6.12,.42,-.021,90),(1036,6.28,0,-.026,70))

# Two editorial inserts are independent shots of the same actor. The second
# shot reverses time, holds and then advances several frames at a time.
SCRUB=((1203,793),(1230,810),(1231,812),(1234,823),(1236,832),(1238,842),
       (1240,851),(1243,872),(1245,926),(1248,935),(1252,935),(1254,870),
       (1259,839),(1261,832),(1271,832),(1286,846),(1292,846))


def _time(f):
    if 1090<=f<1105: return 808+(f-1090)*.43
    if 1203<=f<1293: return _sample(f,SCRUB)[0]
    return f


def _hero(t):
    if t<226:
        # Approximate only for editorial pre-roll. The opening bake owns 1-225.
        return (max(-.46,.385-(225-t)*.022),0.,-.025,90.) if t<224 else _sample(t,FIRST)
    if t<706: return _sample(t,FIRST)
    if t<1037: return _sample(t,SECOND)
    if t<1457: return (6.28,0.,-.026,70.)
    if t<1473: return (*PARK,180.)
    return (100,4.85,-.022,180.)


def _carry(t):
    return _sample(t,((225,0,-.432,.945),(260,-.02,-.424,.94),
      (332,.003,-.425,.912),(349,-.053,-.45,.911),(366,-.36,-.411,.94),
      (383,-.557,-.239,.938),(391,-.582,-.253,.924),
      (404,-.332,-.304,.796),(445,-.335,-.286,.796),
      (478,-.30,-.297,.82),(503,-.345,-.248,.775),
      (525,-.325,-.257,.782),(538,-.27,-.386,.73),
      (705,-.30,-.336,.79),(715,-.294,-.39,.76),
      (733,-.361,-.263,.781),(791,-.335,-.292,.769),
      (800,-.235,-.344,.846),(809,-.276,-.423,.743),
      (815,-.315,-.36,.885),(842,-.351,-.27,.804),
      (850,-.312,-.322,.793),(863,-.268,-.382,.831),
      (870,-.20,-.464,.91),(875,-.114,-.493,1.085),(877,-.051,-.523,1.158)))


def _bounce(t,first,hit,p,q,impacts):
    u=(t-first)/(hit-first)
    x,y,z=_mix(p,q,min(1.,u))
    if u<1: return (x,y,p[2]+(RADIUS-p[2])*(u*.68+u*u*.32))
    last=hit; a=q
    for end,x,y,h in impacts:
        if t<end:
            v=(t-last)/(end-last)
            return (*_mix(a,(x,y),v), RADIUS+h*4*v*(1-v))
        last=end; a=(x,y)
    return (*a,RADIUS)


def _basketball(t,p,yaw):
    if t>=1457: return PARK
    if t>=877:
        if t<882: return _sample(t,((877,6.693,.369,4.264),(879,6.70,.42,4.140),
                            (880,6.70,.42,4.012),(882,6.7,.42,3.70)))
        return _bounce(t,882,905,(6.7,.42,3.70),(6.96,.34,RADIUS),
           ((928,8.17,-.634,1.24),(943,9.14,-.922,.47),
            (953,9.712,-.447,.157),(967,10.212,.412,.057),(998,10.55,1.38,.011)))
    if 538<=t<706:
        x,y,z,q=_hero(538)
        return _bounce(t,538,550,_world((x,y,z),q,_carry(538)),(9.942,1.51,RADIUS),
            ((566,10.63,1.09,.57),(577,11.035,1.00,.218),(593,11.40,.91,.058)))
    return _world(p,yaw,_carry(t))


def _phone(f,g,yaw):
    if not 944<=f<1457 or _time(f)!=f: return PARK
    u=_s(f,1296,1298)
    return _world(g,yaw,(-.021,-.434+.189*u,.795-.363*u))


def blocking(frame):
    """Sole reference positions for camera checks. Includes the replay edits."""
    f=frame; t=_time(f)
    x,y,z,yaw=_hero(t)
    hero=(x,y,z)
    witness=LEDGE if f<1457 else PARK
    gyaw=-64.
    if f<944 or f>=1457 or f!=t: girl=PARK
    elif f<1037: girl=(13.9,-5.,-.022)
    else: girl=(7.94,0,-.021)
    return {'hero':hero, 'hero_yaw':yaw, 'witness':witness, 'witness_yaw':0.,
       'girl':girl, 'girl_yaw':gyaw, 'ball':_basketball(t,hero,yaw),
       'phone':_phone(f,girl,gyaw)}


# Relative rotations for spine, head (pitch, yaw, roll) and chest twist.
GAMES=((225,1,-5,-12,0,0),(247,-3,-7,-16,3,-2),(270,-2,-11,-19,6,-4),
 (299,2,6,-8,3,1),(310,3,9,-4,-4,1),(326,1,3,4,0,4),
 (339,2,16,-7,2,-1),(357,2,13,-13,0,-4),(375,-6,8,12,8,3),
 (388,-4,4,16,4,1),(397,0,-2,19,1,6),(413,3,1,23,-8,6),
 (429,2,3,14,-6,4),(448,1,3,7,-4,1),(461,-1,0,3,6,2),
 (482,-2,-1,1,0,0),(501,1,2,7,-1,2),(510,4,7,8,8,2),
 (519,0,-4,11,2,0),(527,-2,7,12,-2,-5),(540,4,12,-3,-6,0),
 (550,27,21,-3,3,-6),(556,23,29,1,5,-3),(566,2,9,-3,2,0),
 (583,3,5,27,4,15),(600,4,-19,33,-3,17),(619,0,-32,14,-3,6),
 (666,1,18,-9,3,0),(681,2,29,-8,4,-4),(693,4,39,-12,4,-6),
 (701,74,55,-21,0,-17),(705,51,50,-13,2,-11),
 (706,9,8,2,1,1),(719,4,5,19,1,4),(727,0,1,19,-2,4),(736,2,-15,8,3,4),
 (777,0,-18,7,4,2),(789,0,2,4,1,1),(801,13,2,2,-4,-8),
 (809,19,4,2,-7,-8),(815,-5,-15,12,3,7),(825,3,-18,25,5,8),
 (840,3,2,31,6,9),(848,2,-3,27,0,5),(856,-2,5,2,0,1),
 (864,3,14,-5,7,0),(876,11,25,1,1,0),(881,-6,7,0,0,0),
 (884,-18,-4,0,0,0),(892,-10,1,-5,-4,0),(908,-12,3,-4,-5,0),
 (916,-7,11,-12,1,1),(928,24,26,-13,0,0),(937,2,-7,-9,8,-6),
 (949,-3,-15,-3,1,2),(974,-5,-9,5,2,1),(1008,2,8,-9,1,-1),
 (1037,0,8,11,-1,3),(1048,2,11,14,1,3),(1062,19,26,14,3,5),
 (1089,17,25,15,2,5),(1107,15,27,10,1,3),(1121,15,24,8,4,2),
 (1293,9,26,11,3,2),(1315,12,32,5,-2,-1),(1329,2,14,7,-3,-1),
 (1375,3,10,12,1,3),(1398,2,3,8,3,1),(1404,3,4,6,0,1),
 (1411,1,-14,18,-17,6),(1419,1,-15,18,-15,6),(1473,3,-5,1,1,1),
 (1485,6,-10,4,-3,2),(1500,5,-5,1,2,1))
OBSERVER=((1,1,1,0,0,0),(180,2,5,-6,-3,0),(225,0,-4,7,1,3),
 (350,3,-7,8,1,0),(393,1,-9,11,-3,0),(415,3,1,14,6,1),
 (480,3,2,15,3,1),(487,2,4,9,1,1),(499,2,6,18,-8,4),
 (524,1,7,16,-6,4),(546,11,26,36,-1,14),(580,21,34,35,-5,8),
 (615,26,33,31,3,8),(642,19,24,30,3,6),(653,24,32,39,-3,9),
 (686,18,27,35,-2,9),(728,9,24,-25,-2,-9),(812,13,21,-31,2,-4),
 (833,15,7,-19,1,0),(846,16,7,-21,-2,-1),(870,5,19,8,-6,4),
 (985,13,23,8,0,0),(997,6,15,0,-8,2),(1011,4,9,0,9,0),
 (1036,4,15,-2,-4,0),(1117,2,-2,2,0,0),(1124,0,-9,1,-2,0),
 (1203,0,-9,1,-2,0),(1370,4,12,16,2,2),(1420,1,-6,4,-1,0),
 (1457,1,-5,6,2,0))
REPORTER=((944,2,-8,-5,3,-1),(1037,3,-11,-16,-3,-4),
 (1048,2,-8,-16,2,-6),(1060,7,-6,-17,5,-4),
 (1077,4,-12,-15,3,-5),(1293,5,-10,-16,8,-4),
 (1297,3,13,-12,-5,-5),(1306,4,14,-9,-1,-4),
 (1328,3,6,-12,1,-4),(1338,6,-8,-14,-7,-4),
 (1346,3,-12,-15,-1,-4),(1356,1,1,-13,4,-3),
 (1364,2,-8,-16,-6,-4),(1379,3,-11,-15,-3,-4),
 (1397,2,-6,-14,-2,-4),(1420,2,-6,-12,2,-4))

# Lofted shell and bands on the dropped lost property. Static geometry in its
# own object frame; handoff animation below retimes it independently of the rig.
def _props():
    import bpy,court
    def holder(name):
        o=bpy.data.objects.new(name,None)
        bpy.context.collection.objects.link(o)
        o.rotation_mode='QUATERNION'
        return o
    def mat(tag,col,rough=.69): return court.material(tag,col,rough)
    ink=mat('Rubber bumper','17193d')
    phone=holder('Replay | hand prop')
    blue=mat('Reporter case','438ed0',.45); glaze=mat('Cool smoked screen','273b52',.16)
    stripe=mat('Glass edge','b6e5f3',.27)
    for name,p,d,m,r in [
       ('Shell',(0,0,0),(.248,.040,.141),ink,.017),
       ('Case',(0,.007,0),(.238,.036,.132),blue,.014),
       ('Display',(0,-.021,0),(.225,.005,.121),glaze,.002),
       ('Glass trim',(0,-.024,.055),(.211,.002,.003),stripe,.001),
       ('Dual lens',(-.081,.024,.042),(.053,.011,.024),ink,.004),
       ('Lens glint',(-.091,.03,.044),(.011,.004,.012),stripe,.002)]:
        o=court.box('Pocket camera · '+name,p,d,m,r); o.parent=phone
    sock=holder('Tangerine sock | catch')
    cream=court.material('Knitted dove grey','9b9ba9',.86,.13,144)
    orange=court.material('Toe and heel','eb7a24',.92,.11,141)
    cream2=court.material('Turned cuff','bdbbca',.94,.075,155)
    # Centreline, tangent angle and radius.
    rows=[(0,.017,-90,.031),(0,.014,-90,.032),(0,-.004,-90,.032),
          (0,-.009,-90,.029),(-.001,-.036,-90,.029),(.001,-.050,-79,.031),
          (.008,-.062,-46,.032),(.021,-.068,-17,.029),(.044,-.070,-3,.026),
          (.051,-.070,0,.025),(.124,-.069,1,.024),(.128,-.069,1,.024),
          (.155,-.068,2,.022),(.175,-.068,1,.015),(.18,-.068,0,.004)]
    pts=[]; faces=[]; slots=[]; n=20
    for i,(x,z,u,r) in enumerate(rows):
        u=radians(u)
        for h in range(n):
            a=2*pi*h/n
            pts.append((x-r*sin(a)*sin(u),r*cos(a),z+r*sin(a)*cos(u)))
            if i:
                j=(h+1)%n; a0=(i-1)*n; b0=i*n
                faces.append((a0+h,a0+j,b0+j,b0+h))
                slots.append(2 if i<4 else 1 if 5<i<=9 or i>11 else 0)
    faces += [tuple(reversed(range(n))),tuple(range(len(pts)-n,len(pts)))]
    slots.extend([2,1])
    o=court.mesh('Found sock · orange and grey',pts,faces,cream)
    o.data.materials.append(orange); o.data.materials.append(cream2)
    for p,k in zip(o.data.polygons,slots): p.material_index=k; p.use_smooth=True
    o.parent=sock
    sub=o.modifiers.new('Knit curves','SUBSURF'); sub.render_levels=sub.levels=2
    for i in range(14):
        a=2*pi*i/14
        court.path('Cuff rib',[(.031*cos(a),.031*sin(a),z) for z in (-.001,.014)],.0011,cream2,parent=sock)
    drop=holder('Hesitation | bead of sweat')
    vs=[]; fs=[]; n=24
    water=mat('Turquoise glint','80ddff',.31)
    for i,(z,r) in enumerate([(-.041,.005),(-.037,.021),(-.021,.036),
                              (-.005,.033),(.022,.018),(.05,.006),(.065,.001)]):
        for j in range(n):
            ang=2*pi*j/n
            vs.append((r*cos(ang),r*sin(ang),z))
            if i:
                a=(i-1)*n; b=i*n; k=(j+1)%n
                fs.append((a+j,a+k,b+k,b+j))
    tear=court.mesh('Cel bead',vs,fs,water);tear.parent=drop
    for v in tear.data.polygons: v.use_smooth=True
    mod=tear.modifiers.new('Rounded glint','SUBSURF');mod.render_levels=2
    court.path('Edge glint',[(.01,-.036,-.016),(.012,-.031,-.003),(.011,-.024,.013)],
               .0033,mat('Catchlight','f6ffff',.42),parent=drop)
    clip=holder('Laundry | violet pin')
    violet=mat('Lilac hinge','9151d5')
    for side in (-1,1):
        leaf=court.box('Split grip',(.009*side,0,.013),(.015,.034,.133),violet,.005)
        leaf.rotation_euler.y=.038*side; leaf.parent=clip
    court.path('Pin spring',[(0,-.022,.007),(0,.022,.007)],.01,ink,parent=clip)
    return phone,sock,drop,clip


def _legs(t,b,s,sign,z,moving):
    from acting import X,Y,Z,V,Q
    ankle=b.joints['foot'+s]
    lift=pitch=step=out=0.
    if moving:
        if t<550 or 812<=t<926:
            hang=1-_s(t,537,550) if t<550 else _window(t,811,817,918,926)
            depart=1-_s(t,225,244)
            pedal=.7*sin((t-247)*.048+sign)+.3*sin(.151*t+sign)
            jump=_window(t,812,830,853,871)
            step=hang*(.058+.079*sign*pedal)+jump*(.137*sign-.02)
            lift=hang*(.105+.033*pedal+.043*sign*pedal)+jump*(.105-.054*sign)
            out=.022*hang*(1+.3*sign*sin(t*.19))
            pitch=hang*(28+10*pedal+7*sign)+jump*(9-15*sign)
            if t<550:
                step=step*(1-depart)-depart*(.069-.0355*sign)
                out*=1-depart
                lift=lift*(1-depart)+depart*.083
                pitch=pitch*(1-depart)+depart*40.
            lift=max(lift,-z)
        elif 706<=t<732 or 792<=t<812:
            # Feet alternate a planted phase, a controlled tuck and heel-first
            # arrival. Subtract root travel while the sole is planted.
            back=t<732
            st=706 if back else 791
            cadence=4.0 if back else 2.9
            q=(t-st)/cadence+.5*(1-sign)
            drive=_window(t,st-1,st+3,718 if back else 805,728 if back else 811)
            j=int(q//2); phase=q-2*j; center=st+(2*j+.5-.5*(1-sign))*cadence
            planted=_hero(center)[0]
            if phase>1:
                v=phase-1
                planted+=( _hero(center+2*cadence)[0]-planted)*_s(v,0,1)
                lift=.12*sin(pi*v)**2*drive; pitch=19*sin(2*pi*v)*drive
            step=(planted-_hero(t)[0])*(1 if back else -1)*drive
            step=max(-.177,min(.177,step))
            lift-=z
        else:
            lift=-z
            if s=='.R':
                pitch=_v(t,(685,0),(690,-3),(696,1),(700,0),(705,0))
                lift+=max(0,-pitch*.0024,pitch*.0035)
                lift+=.015*_window(t,687,691,692,697)
        if t>=1457: lift=.022
    else: lift=-z if abs(z)<.1 else 0
    return (V((ankle.x+out*sign,step,ankle.z+lift)),Q(X,radians(pitch)))


def _limb(b,names,target,pole,q):
    # Clamp only the unreachable component, not the bend plane. This prevents
    # an IK flip when the hands reach out or when fast steps fully extend.
    from acting import V
    a0,m0,c0=(b.joints[n] for n in names)
    parent=b.rig.data.bones[names[0]].parent.name
    o,r=b.pose[parent]; a=o+r@(a0-b.joints[parent])
    d=target-a; l=(m0-a0).length; h=(c0-m0).length
    length=max(abs(l-h)+.001,min(l+h-.001,d.length))
    if d.length<.0001: d=V((0,-1,0))
    dest=a+d.normalized()*length
    if d.normalized().cross(pole).length<.002: pole=V((1,.5,.2))
    b.limb(names,dest,pole,q)
    return dest


def _bare(b,s,pad,finger,inward):
    from acting import V,_align
    q=_align(V(finger),V(inward))
    return V(pad)-q@(b.hand_points[s]-b.joints['hand'+s]),q


def _blend(a,b,k):
    return a[0].lerp(b[0],k),a[1].slerp(b[1],k)


def _ballhold(b,s,k,t):
    from acting import V,_align
    side=_s(t,345,374) if t<525 else 1-_s(t,854,874)
    normal=V((-k,-.21,-.09)).lerp(V((-k*.44,-.10,-.85)),side)
    q=_align(V((-.08*k,-1,-.035)).lerp(V((-.30*k,-1,-.22)),side),normal)
    r=V((.10*k,-1.,.035)).normalized()*RADIUS
    return V(_carry(t))-q@(r+b.hand_points[s]-b.joints['hand'+s]),q


HANDOVER=(4.269,5.911,5.744)


def _hero_arm(t,b,s,k,p,yaw,local):
    from acting import X,Y,Z,V,Q
    idle=_bare(b,s,(.332*k,-.093,.54),(.034*k,-.12,-1),(-k,-.25,.08))
    carry=_ballhold(b,s,k,t)
    if t<538:
        if k<0: return carry
        open_palm=_bare(b,s,(.617,-.224,.94),(.65,-.72,.23),(-.28,-.61,.82))
        hip=_bare(b,s,(.279,-.112,.765),(-.21,-.3,-1),(-1,-.18,.01))
        return _blend(_blend(_blend(carry,open_palm,_window(t,343,366,392,412)),
                        hip,_s(t,392,412)),idle,_s(t,404,423))
    if t<706:
        fall=_bare(b,s,(.652*k,-.188,1.124+.05*k),(.65*k,-.4,.53),(-.56*k,-.7,.42))
        hand=_blend(idle,fall,_window(t,537,545,549,562))
        if k<0: hand=_blend(hand,carry,1-_s(t,538,545))
        if k<0:
            pick=_bare(b,s,local((9.462,1.722,.112)),(.10,-.43,-1),(-.08,-1,.42))
            hand=_blend(hand,pick,_s(t,692,701))
        return hand
    if t<927:
        if k<0: hand=carry
        else:
            hip=_bare(b,s,(.331,-.162,.762),(-.33,-.41,-1),(-1,-.35,.30))
            free=_bare(b,s,(.421,-.252,.965+.112*sin(t*.76)),
                       (-.35,-1,.33),(-1,-.23,.17))
            catch=_bare(b,s,local(HANDOVER),(.04,-.82,.85),(-.88,-.35,-.28))
            hand=_blend(hip,free,_window(t,788,799,817,830))
            hand=_blend(hand,catch,_window(t,815,837,846,854))
            arc=_bare(b,s,(.506,-.32,1.36),(.08,-.5,.86),(-.83,-.57,-.16))
            hand=_blend(hand,arc,_window(t,845,853,867,878))
            hand=_blend(hand,carry,_window(t,861,872,875,879))
        # Grasp both accessible quarter points on the front of the actual ring.
        rim=_bare(b,s,local((6.535,.42+.159*k,4.018)),(.03*k,-1,.68),(-.15*k,-.33,-1))
        hand=_blend(hand,rim,_s(t,876,881))
        loose=_bare(b,s,(.493*k,-.195,1.50),(.49*k,-.13,1),(-.86*k,-.3,.22))
        hand=_blend(hand,loose,_s(t,913,918))
        return _blend(hand,idle,_s(t,918,927))
    if t<1037:
        excite=_window(t,934,945,982,999)
        wide=_bare(b,s,(.666*k,-.055,1.361+.044*sin(t*.19+.5*k)),(.823*k,-.13,.61),
                   (-.10*k,-1,.026))
        return _blend(idle,wide,excite)
    if t>=1473:
        use=_bare(b,s,(.19*k,-.495,.955+.03*sin(t*.45)),(-.1*k,-1,-.18),(-k,-.31,-.12))
        return _blend(idle,use,.89 if k>0 else .68)
    thoughtful=_bare(b,s,(.261*k,-.283,.709),(-.22*k,-.43,-1),(-k,-.21,.24))
    return _blend(idle,thoughtful,.6*_window(t,1049,1064,1120,1150))


def _elder_arm(t,b,s,k,local):
    from acting import V
    wash=_bare(b,s,(k*.37,-.309,1.555+.028*sin(.074*t+.52*k)),
                (-.27*k,-.14,1),(-k,-.33,-.13))
    rail=_bare(b,s,(.343*k,-.467,1.207+.013*sin(t*.066+k)),
               (-.09*k,-1,-.39),(-.18*k,.40,-1))
    lower=_window(t,490 if k<0 else 527,499 if k<0 else 545,1037,1082)
    if t>1200: lower=_window(t,1201,1221,1389,1410)
    hand=_blend(wash,rail,lower)
    if k<0:
        point=_bare(b,s,(-.358,-.547,.834-.048*sin(t*.32)),(-.12,-.24,-1),(.95,-.19,.14))
        hand=_blend(hand,point,_window(t,552,598,683,712))
        receive=_bare(b,s,local(HANDOVER),(.11,-.97,-.22),(.94,-.3,.16))
        hand=_blend(hand,receive,_window(t,817,837,849,871))
    smell=_bare(b,s,(k*.112,-.377,1.301),(-.42*k,-.89,.26),(-k,.53,.22))
    return _blend(hand,smell,_window(t,984,992,1037,1073))


def _girl_arm(t,b,s,k,local,phone):
    from acting import V
    hand=_bare(b,s,local(phone)+V((.168*k,.012,.006)),(-.62*k,-.73,-.29),(-k,.87,.04))
    explain=_bare(b,s,(.325*k,-.38,.946),(-.47*k,-1,.38),(-.15*k,.18,1))
    if k>0: hand=_blend(hand,explain,_window(t,1333,1340,1347,1358))
    return hand

def _expression_shapes(actor):
    """Dilation and small visemes sculpted in the existing face mesh.
    Correct depth for the rounded head rather than scaling the entire face.
    """
    import math
    face=actor['face']
    speak=face.shape_key_add(name='Speech oval',from_mix=False)
    wide=face.shape_key_add(name='Eyes wide',from_mix=False)
    def y0(x,z):
        u=(z-1.475)/.315
        rx=.313*(1-.025*u+.015*cos(pi*u))
        return -.018-.303*(1+.012*cos(pi*u))*math.sqrt(max(.002,1-u*u-(x/rx)**2))
    for v in face.data.vertices:
        x,y,z=v.co
        if z<1.380:
            a=max(-1.,min(1.,x/.058))
            xx=.87*x
            zz=1.342+(z-(1.344+.008*a+.011*a*a))*(2.45-.92*a*a)
            speak.data[v.index].co=(xx,y+y0(xx,zz)-y0(x,z)-.002,zz)
        elif z<1.517:
            zz=1.434+(z-1.434)*1.61+.027
            wide.data[v.index].co=(x,y+y0(x,zz)-y0(x,z)-.001,zz)
        else:
            zz=z+.024
            wide.data[v.index].co=(x,y+y0(x,zz)-y0(x,z)-.001,zz)
    return speak,wide


def _faces(hero,witness,girl):
    from character.actor import expression
    def acting(a,beats,blinks,voice,wide):
        shapes=_expression_shapes(a)
        for f,focus,smile,look in beats:
            expression(a,f,effort=focus,smile=smile,look=look)
        b=a['face'].data.shape_keys.key_blocks['Blink']
        for f in blinks:
            for d,v in ((-2,0),(0,1),(1,.96),(3,0)):
                b.value=v; b.keyframe_insert(data_path='value',frame=f+d,group='Face')
        for shape,data in zip(shapes,(voice,wide)):
            for f,v in data:
                shape.value=v
                shape.keyframe_insert(data_path='value',frame=f,group='Face')
    acting(hero,[
       (226,.48,.11,.53),(260,.16,.43,.32),(295,.2,.21,-.15),(314,.04,-.54,-.55),
       (334,.38,-.71,-.7),(356,.67,-.74,-.85),(382,.72,-.42,.18),(403,.32,-.81,.94),
       (414,.49,-.87,.78),(447,.16,-.81,.33),(465,.66,-.44,.28),(481,.17,-.44,.3),
       (501,.09,.46,.31),(514,.07,.97,.49),(524,.1,.71,.31),(533,.89,-.79,-.53),
       (551,.92,-.84,-.39),(562,.61,-.48,-.02),(595,.32,.06,.68),(630,.13,.42,.87),
       (692,.83,-.6,-.48),(713,.59,-.55,-.32),(741,.4,.3,.77),(788,.77,.58,.01),
       (809,.95,-.16,.4),(823,.41,.63,.71),(841,.07,.97,.82),(858,.66,.76,.26),
       (875,.83,.55,-.32),(894,.32,.81,-.63),(915,.09,.85,-.46),(927,.76,-.07,.26),
       (943,.14,.92,.21),(971,.11,.93,.03),(1037,.02,.79,.51),(1049,.18,.48,.4),
       (1056,.63,-.66,.17),(1070,.9,-.73,-.15),(1089,.83,-.86,.24),
       (1090,.86,.21,.17),(1104,.41,.49,.44),(1105,.96,-.81,.05),(1122,.73,-.63,-.25),
       (1203,.69,.33,.18),(1239,.11,.94,.81),(1246,.37,.81,.31),(1260,.14,.95,.81),
       (1292,.45,.81,.42),(1293,.85,-.54,-.05),(1314,.69,-.65,-.13),(1369,.63,-.48,.27),
       (1401,.07,-.23,.14),(1413,.31,-.45,.84),(1419,.17,-.52,.9),(1473,.32,.27,.14)],
       [280,308,375,412,454,468,500,552,703,732,810,875,929,1051,1117,1405],
       [(225,0),(312,0),(321,.61),(333,.13),(359,0),(406,.32),(445,.19),(460,0),
        (506,0),(509,.95),(511,.17),(514,.81),(517,.55),(520,0),(530,.74),
        (541,.96),(551,0),(808,0),(811,.53),(818,0),(944,.5),(974,.45),(987,0),
        (1402,0),(1409,.45),(1419,.32),(1473,0)],
       [(225,0),(300,0),(313,.85),(344,.8),(362,.11),(393,.01),(405,.68),
        (430,.28),(455,0),(527,0),(536,.98),(547,.83),(551,0),(1381,0),
        (1402,.94),(1404,0),(1408,.91),(1419,.94),(1456,0)])
    acting(witness,[(226,.04,.31,.18),(390,.04,.09,.51),(411,.17,-.03,.83),
        (483,.31,-.46,.49),(498,.13,-.51,.72),(545,.21,-.48,.82),
        (613,.59,-.41,.7),(644,.39,-.59,.8),(678,.41,-.62,.73),
        (813,.18,-.25,-.76),(841,.06,.22,-.7),(877,.07,.55,.63),
        (986,.19,.19,.46),(991,.02,.91,.16),(1036,.02,.94,.17),
        (1123,.14,.06,.21),(1202,.14,.17,.16),(1257,.05,.49,-.44),
        (1420,.07,-.14,.13),(1456,.08,-.24,.24)],
        [394,492,570,625,680,827,1137,1441],
        [(1,0),(608,0),(618,.75),(622,.21),(628,.62),(634,.25),(639,.81),
         (643,.39),(650,.87),(656,.05),(666,.74),(672,.11),(683,0)],
        [(1,0),(477,0),(493,.52),(521,.32),(532,.21),(549,.76),(608,.04),
         (826,0),(843,.39),(860,0)])
    b=witness['face'].data.shape_keys.key_blocks['Blink']
    for f,v in ((986,0),(989,1),(1036,1),(1040,0)):
        b.value=v; b.keyframe_insert(data_path='value',frame=f,group='Face')
    acting(girl,[(944,.09,.62,-.36),(1037,.13,.87,-.55),(1046,.17,.76,-.42),
        (1061,.18,.81,-.72),(1089,.16,.74,-.48),(1293,.29,.34,-.31),
        (1298,.65,-.22,-.27),(1309,.57,-.29,-.41),(1329,.71,-.57,-.26),
        (1337,.52,-.23,-.52),(1345,.37,-.33,-.4),(1357,.69,-.73,.19),
        (1363,.59,-.26,-.49),(1372,.51,-.47,-.31),(1400,.41,-.41,-.54)],
        [1045,1297,1365,1387],[(944,0),(1334,0),(1336,.83),(1339,.37),
        (1342,1),(1345,.21),(1348,.69),(1351,.42),(1353,0),(1360,0),(1362,.91),
        (1366,.55),(1369,0)],[(944,0),(1064,.22),(1089,.12),(1293,0),
        (1331,0),(1344,.32),(1351,.11),(1353,0)])


def _place(o,p,q,f):
    o.location=p
    if o.rotation_quaternion.dot(q)<0: q=-q
    o.rotation_quaternion=q
    for c in ('location','rotation_quaternion'):
        o.keyframe_insert(data_path=c,frame=f,group='Blocking')


def _pose(b,f,role,data):
    from acting import X,Y,Z,V,Q
    t=_time(f)
    b.f=f
    p=V(data[role]); yaw=data[role+'_yaw']; rot=Q(Z,radians(yaw))
    _place(b.rig,p,rot,f)
    if p.z<-10: return {}
    scale=b.rig.scale.copy()
    def local(w):
        a=rot.inverted() @ (V(w)-p)
        return V(tuple(v/sc for v,sc in zip(a,scale)))
    def world(l): return p+rot @ V(tuple(v*sc for v,sc in zip(l,scale)))
    curve={'hero':GAMES,'witness':OBSERVER,'girl':REPORTER}[role]
    lean,pitch,turn,roll,twist=_sample(t,curve)
    pitch+=.60*sin(t*.083+.05); twist+=.52*sin(t*.085+.61)
    if role=='hero' and 790<t<812: twist+=4*sin(.85*t)
    b.pose={'root':(V((0,0,0)),Q())}
    b.apply('pelvis',Q())
    for s,k in (('.L',1),('.R',-1)):
        target,angle=_legs(t,b,s,k,p.z,role=='hero')
        _limb(b,('thigh'+s,'shin'+s,'foot'+s),target,V((.10*k,-1,0)),angle)
    b.apply('spine',Q(Z,radians(twist*.46))@Q(X,radians(lean*.55)))
    chest=Q(Z,radians(twist))@Q(X,radians(lean))
    b.apply('thorax',chest)
    clear=_window(t,873,881,916,924) if role=='hero' else 0.
    # Draw the head behind the raised wrists; clear the wire and net.
    pitch-=23*clear
    b.apply('neck',Q(Z,radians(turn*.34))@Q(X,radians(lean*.63-21*clear)))
    head=Q(Z,radians(turn))@Q(Y,radians(roll))@Q(X,radians(pitch))
    skull=b.apply('head',head)
    points={'temple':world(skull+head@V((.214,-.251,.305-.031*_s(t,419,480)))),
            'head_rotation':rot@head}
    for s,k in (('.L',1),('.R',-1)):
        shoulder=Q(Y,radians(1.2*sin(.15*t+k)))@chest
        b.apply('clavicle'+s,shoulder)
        if role=='hero': target,q=_hero_arm(t,b,s,k,p,yaw,local)
        elif role=='witness': target,q=_elder_arm(t,b,s,k,local)
        else: target,q=_girl_arm(f,b,s,k,local,data['phone'])
        pole=V((.65*k,.37,-1))
        if role=='witness': pole=V((.79*k,.18,-.65))
        if role=='hero' and 875<=t<=927: pole=V((.85*k,.34,-.53))
        actual=_limb(b,('upper_arm'+s,'forearm'+s,'hand'+s),target,pole,q)
        points[s]=world(actual+q@(b.hand_points[s]-b.joints['hand'+s]))
        # Independent knuckles; allow relaxed poses and a tighter rim grip.
        amount=.17+.035*sin(.16*t+k)
        if role=='girl': amount=.68
        if role=='witness': amount=.63+.12*_window(t,825,837,1028,1037)
        if role=='hero':
            if k<0 and (t<538 or 706<=t<=878): amount=.61
            if k>0: amount+=.43*(1-_s(t,342,366)+_window(t,475,505,525,537)+
                                      _window(t,702,706,840,844))
            amount+=1.61*_window(t,876,882,913,918)
        if f%3==0 or f in CUTS or f+1 in CUTS or f==226:
            for j,n in enumerate(('index','middle','ring','thumb')):
                for i in (1,2,3):
                    name=f'{n}.{i:02d}'+s
                    if name not in b.bind: continue
                    basis=b.bind[name]
                    flex=-(amount+.036*sin(.29*t-.45*j))*(6,18,15)[i-1]
                    b.quat(name,basis.inverted()@Q(X,radians(flex*(.50 if j==3 else 1)))@basis)
    return points


def _sock_pose(t,player,elder):
    from acting import X,Y,Z,V,Q
    foot=V((9.465,1.718,.095))
    line=V((6.242,5.925,6.562))
    if t<706:
        if t<527:
            return line,Q(Y,radians(64+3*sin(.08*t)))
        if t<550:
            u=(t-527)/23
            x,y,_=line.lerp(foot,_s(t,527,550))
            pos=V((x+.21*sin(pi*u),y+.09*sin(pi*u),line.z+(foot.z-line.z)*u*u))
            return pos,Q(Y,radians(64*(1-u)+28*sin(2*pi*u)))
        if t<698: return foot,Q()
        k=_s(t,698,702)
        return foot.lerp(player['.R'],k),Q(Y,radians(35*k))
    if 706<=t<1040:
        if t<841: pos=player['.L']
        elif t<848: pos=player['.L'].lerp(elder['.R'],_s(t,841,848))
        elif t>981:
            pos=elder['.R'].lerp(elder['.L'],.1*_s(t,981,992))
        else: pos=elder['.R']
        a=_v(t,(706,55),(780,74),(807,62),(817,76),(843,83),(868,62),
             (977,69),(994,-9),(1014,2),(1037,-8))
        return pos,Q(Z,radians(17*sin(.11*t)))@Q(Y,radians(a+5*sin(.3*t)))
    if 1119<=t<=1202 or 1419<=t<1457:
        return line,Q(Y,radians(68+2*sin(.08*t)))
    return V(PARK),Q()


def animate_minute(hero,ball,witness,girl,*,start=226,end=1500):
    """Append a continuous performance to the audited 225-frame opening."""
    from acting import _Bake,V,Q,X,Y,Z
    from animation_compat import iter_curves
    p,w,g=(_Bake(a['rig'],ball,RADIUS) for a in (hero,witness,girl))
    for b in (p,w,g): b.rig.rotation_mode='QUATERNION'
    phone,sock,drop,clip=_props()
    _faces(hero,witness,girl)
    # Interpolate the stationary witness on twos/fours; keep contact shots on
    # ones. The clothespin closeups, bounce, fall, handoff and both phone shots
    # use explicit frame-level samples and no constraints in render workers.
    for f in range(1,end+1):
        data=blocking(f); t=_time(f)
        if f%4==1 or f in CUTS or f+1 in CUTS or 388<=f<=713 or 790<=t<=1052 or 1118<=f<=1295:
            elder=_pose(w,f,'witness',data)
            pinned=t<493 or (1118<=t<=1202) or (1401<=t<1457)
            pg=elder['.L'] if pinned else V(PARK)
            _place(clip,pg,Q(Y,radians(-14-6*sin(t*.05))),f)
        if f==1 or f>=944:
            if f%3==1 or f in CUTS or f+1 in CUTS or 1031<=f<=1091 or 1291<=f<=1402:
                _pose(g,f,'girl',data)
            tilt=.38*_s(f,1296,1298)
            _place(phone,data['phone'],Q(Z,radians(data['girl_yaw']))@Q(X,tilt),f)
        if f==1:
            pos,orient=_sock_pose(t,{},elder)
            _place(sock,pos,orient,f)
        if f<start: continue
        player=_pose(p,f,'hero',data)
        if 405<=t<=484 or f==226:
            u=_window(t,405,412,478,484)
            drop.scale=(max(.0001,u),)*3
            drop.keyframe_insert(data_path='scale',frame=f)
            _place(drop,player['temple'],player['head_rotation'],f)
        ball.location=data['ball']
        spin=.12+4.16*_s(t,537,594)+8.92*_s(t,876,994)
        ball.rotation_euler=(14.936+.17*sin((t-225)*.053),-7.728+spin-.12,4.14+.17*sin((t-225)*.041))
        for channel in ('location','rotation_euler'):
            ball.keyframe_insert(data_path=channel,frame=f)
        pos,orient=_sock_pose(t,player,elder)
        _place(sock,pos,orient,f)
    for ob in (p.rig,w.rig,g.rig,phone,sock,drop,clip,ball):
        for curve in iter_curves(ob):
            for q in curve.keyframe_points: q.interpolation='LINEAR'
    return {'range':[start,end], 'actors':3, 'handoff':[841,848],
            'rim_contact':[881,913], 'second_bounce':905, 'replay_scrub':[1203,1292]}
