"""Bake the Courtyard movement study without rendering.

Inputs: the calibrated original actor and an unparented ball at object origin.
Only observed event frames are copied from measurement. Positions, sub-beats,
joint poses, timing between events and contact offsets are our own reconstruction.
The ball retains independent spin keys. Blender frame = source index + 1.
"""
import math
from math import sin, cos, pi, radians, sqrt
import bpy
from mathutils import Vector as V, Quaternion as Q, Matrix
from rig.actor_rig import Contact, audit_motion

IMPACTS = (7,22,36,51,65,80,94,109,123,138)
TOPS = (0,14,29,43,58,72,87,101,116,130,145)
X,Y,Z = V((1,0,0)),V((0,1,0)),V((0,0,1))
YAW = Q(Z, pi/2)
ORIGIN = -.46
# t start of swing, t landing, ankle X at landing. In-between stands stay fixed.
STEPS = {'.L': ((187,193,-.269), (198,203,.123), (207,210,.212)),
         '.R': ((193,198,-.076), (203,209,.283))}


def ramp(t, a, b):
    q = max(0., min(1., (t-a)/(b-a)))
    return q*q*(3-2*q)


def tween(t, keys):
    if t <= keys[0][0]:
        return keys[0][1]
    for (a,u),(b,v) in zip(keys,keys[1:]):
        if t <= b:
            return u+(v-u)*ramp(t,a,b)
    return keys[-1][1]


def _bounce(t):
    """Piecewise parabolic drift, exact contact indices even with odd intervals."""
    if t >= TOPS[-1]:
        return 1., 0.
    if t < 0:
        return 1.,0.
    for i,impact in enumerate(IMPACTS):
        if TOPS[i] <= t <= TOPS[i+1]:
            top = TOPS[i] if t <= impact else TOPS[i+1]
            u = (t-top)/abs(impact-top)
            return 1-u*u,u
    raise ValueError("Out of study range")


def _stand(t):
    if t < 187:
        return ORIGIN
    if t < 191:
        u = (t-187)/4
        return ORIGIN+.074*u*u
    if t < 207:
        return ORIGIN+.074+.037*(t-191)
    if t < 211:
        u = (t-207)/4
        return .206+.074*u*(2-u)-.035*ramp(t,207,211)
    return .245+.004*(t-211)+.011*max(0,t-216)


def _shoe(t, s):
    x = ORIGIN+(.016 if s=='.L' else -.016)
    lift = pitch = 0.
    for a,b,landing in STEPS[s]:
        if t >= b:
            x = landing
        elif t > a:
            u = (t-a)/(b-a)
            x += (landing-x)*ramp(u,0,1)
            lift = (.065 if a==207 else .102)*sin(pi*u)**2
            pitch = radians(14)*sin(2*pi*u)*sin(pi*u)
            break
        else:
            break
    if t >= 213:
        pitch = radians(tween(t,[(213,0),(215,16),(217,36),(221,43),(224,40)]))
    return x,lift,pitch


def _body(t, quality):
    speed = ramp(t,185,193)*(1-ramp(t,207,210))
    stride = sin(2*pi*(t-190)/5.5)
    calm = (1-ramp(t,138,148))
    z = -.022-.006*quality*calm + .002*sin(t*.15)
    z += speed*(-.049+.019*stride)
    z -= .022*ramp(t,184,189)*(1-ramp(t,189,194))
    if t >= 208:
        z = tween(t,[(208,-.065),(210,-.165),(211,-.172),(213,-.125),
                     (214,-.079),(215,-.025),(216,.044)])
        if t >= 217:
            dt=t-216
            z=.044+.183*dt-.0028*dt*dt
    y = .007*sin(.087*t) + speed*.015*sin((t-193)*pi/5.4)
    lean = 3.8+1.0*quality*calm + 1.2*sin(t*.083)
    lean += 6.7*speed+.8*stride*speed
    if t >= 208:
        lean = tween(t,[(208,10),(211,17),(213,10),(216,0),(219,-3),(224,1)])
    twist = 1.2*sin(.071*t)+speed*3.1*sin((t-193)*pi/5.4)
    return V((_stand(t),y,z)),lean,twist,speed


def _axis(delta, normal):
    y = delta.normalized()
    z = normal.cross(y).normalized()
    if z.length < .9:
        raise ValueError("Degenerate IK basis")
    return Matrix((y.cross(z), y, z)).transposed()


def _align(finger, inward):
    # Rest fingers point down, flex toward -Y. Retain thumb chirality.
    forward = finger.normalized()
    x = inward.cross(forward).normalized()
    y = forward.cross(x).normalized()
    return Matrix((x,-y,-forward)).transposed().to_quaternion()


class _Bake:
    """Direct FK quaternion conversion; no mesh reevaluation per link."""
    def __init__(self, rig, ball, radius):
        self.rig,self.ball,self.r = rig,ball,radius
        self.joints = {b.name:b.head_local.copy() for b in rig.data.bones}
        self.bind = {b.name:b.matrix_local.to_quaternion() for b in rig.data.bones}
        self.cache = {}
        self.max_reach = {'leg':0.,'arm':0.}
        self.contacts = []
        self.hand_points = {}
        for s in ('.L','.R'):
            # Measured from our deformed palm and finger meshes; ink excluded.
            self.hand_points[s] = V((.429 if s=='.L' else -.429,-.117,.522))
        self.lowest = 99.
        self.max_floor_correction = 0.
        self.max_wrist_correction = 0.
        self.clearance = 99.

    def quat(self,n,q):
        pb = self.rig.pose.bones[n]
        if n in self.cache and self.cache[n].dot(q)<0:
            q.negate()
        self.cache[n] = q.copy()
        pb.rotation_quaternion = q
        pb.keyframe_insert(data_path='rotation_quaternion',frame=self.f,group=n)

    def apply(self,n,q):
        """q maps rest armature vectors to world vectors."""
        b = self.rig.data.bones[n]
        parent = b.parent.name
        origin, p = self.pose[parent]
        head = origin + p @ (self.joints[n]-self.joints[parent])
        self.pose[n] = (head,q)
        basis = self.bind[n]
        self.quat(n,(basis.inverted() @ p.inverted() @ q @ basis).normalized())
        return head

    def limb(self,chain,target,pole,orientation):
        upper,lower,terminal=chain
        a0,b0,c0=(self.joints[n] for n in chain)
        parent=self.rig.data.bones[upper].parent.name
        origin,orient=self.pose[parent]
        a=origin+orient @ (a0-self.joints[parent])
        l1,l2=(b0-a0).length,(c0-b0).length
        d=(target-a).length
        name='leg' if upper.startswith('thigh') else 'arm'
        if d>=l1+l2-.0001 or d<=abs(l1-l2)+.0001:
            raise ValueError(f"Unreachable {upper} at {self.f}: {d:.5f} outside {abs(l1-l2):.5f}..{l1+l2:.5f}")
        self.max_reach[name]=max(self.max_reach[name],d/(l1+l2))
        direction=(target-a).normalized()
        normal=direction.cross(pole).normalized()
        axial=(l1*l1+d*d-l2*l2)/(2*d)
        mid=a+axial*direction+sqrt(max(0,l1*l1-axial*axial))*normal.cross(direction)
        rest=(c0-a0).cross(b0-a0).normalized()
        for bone,old,new in ((upper,b0-a0,mid-a),(lower,c0-b0,target-mid)):
            self.apply(bone, (_axis(new,normal) @ _axis(old,rest).transposed()).to_quaternion())
        actual=self.apply(terminal,orientation)
        if (actual-target).length>1e-5:
            raise ValueError(f"Kinematic residual {terminal} at frame {self.f}")

    def step(self,t):
        self.f=t+1
        height,phase=_bounce(t)
        pos,lean,twist,speed=_body(t,height)
        legs={}
        max_z=pos.z
        for s,sign in (('.L',1),('.R',-1)):
            x,lift,pitch=_shoe(t,s)
            local=self.joints['foot'+s]
            # Positive pitch pivots at the leading outsole; swing lift is separate.
            pivot=.198 if pitch>=0 else -.087
            q=Q(Y,pitch) @ YAW
            toe=V((local.x,-pivot,0))
            ankle=V((x+pivot,local.x,lift)) + q @ (local-toe)
            if t>216:
                # Retain the takeoff spacing, then draw both heels up in flight.
                ankle += V((pos.x-_stand(216)-.018*ramp(t,216,222),0,
                            pos.z-.044+.020*ramp(t,216,222)))
            hip=self.joints['thigh'+s]
            knee=self.joints['shin'+s]
            root_hip=pos+YAW @ hip
            length=(knee-hip).length+(local-knee).length
            reach=math.sqrt(max(0,(length-.002)**2-(root_hip.xy-ankle.xy).length_squared))
            max_z=min(max_z,ankle.z+reach-hip.z)
            legs[s]=(ankle,q)
        self.max_floor_correction=max(self.max_floor_correction,pos.z-max_z)
        pos.z=max_z
        self.rig.location=pos
        self.rig.keyframe_insert(data_path='location',frame=self.f,group='Court travel')
        self.pose={'root':(pos,YAW)}
        self.apply('pelvis',YAW)
        for s,sign in (('.L',1),('.R',-1)):
            ankle,q=legs[s]
            self.limb(('thigh'+s,'shin'+s,'foot'+s),ankle,V((1,.10*sign,0)),q)
        self.apply('spine',Q(Z,radians(twist*.46)) @ Q(Y,radians(lean*.55)) @ YAW)
        chest=Q(Z,radians(twist)) @ Q(Y,radians(lean)) @ YAW
        self.apply('thorax',chest)
        self.apply('neck',Q(Y,radians(lean*.63)) @ YAW)
        look=tween(t,[(0,2),(60,4),(78,1),(135,3),(141,9),(155,1),
                      (174,-5),(192,0),(209,6),(213,-4),(218,-9),(224,-5)])
        head_q=Q(Z,radians(-12+.55*twist)) @ Q(Y,radians(look+.22*lean)) @ YAW
        skull=self.apply('head',head_q)
        head_center=skull+head_q @ (V((0,-.018,1.475))-self.joints['head'])
        for s,sign in (('.L',1),('.R',-1)):
            roll=2.5*sin(.15*t+sign)
            self.apply('clavicle'+s,Q(X,radians(roll*.4)) @ chest)
        gather=ramp(t,141,154)
        # Keep a slight lateral arc independent of spin during each bounce.
        dribble=V((.006*sin(pi*phase),-.16+.012*sin(pi*phase),
                   self.r+(.872-self.r)*height))
        carry_z=.805+.009*sin(.23*t)+speed*.019*cos(.95*t)
        carry_x=.395
        if t>=207:
            carry_z=tween(t,[(207,.795),(211,.749),(214,1.018),(216,.88),(219,.90),(224,.945)])
            carry_x=tween(t,[(207,.395),(211,.423),(214,.458),(217,.402),(224,.432)])
        carry=pos+V((carry_x,0,carry_z))
        position=dribble.lerp(carry,gather)
        self.lowest=min(self.lowest,position.z-self.r)
        self.clearance=min(self.clearance,(position-head_center).length-self.r-.325)
        self.ball.location=position
        self.ball.keyframe_insert(data_path='location',frame=self.f,group='Bounce and gather')
        for s,sign in (('.R',-1),('.L',1)):
            wrist0=self.joints['hand'+s]
            pad=self.hand_points[s]
            # Palm contact anchor is in rest-armature space, not the wrist pivot.
            inward=V((.21,-sign,-.09)).normalized()
            grip=_align(V((1,.08*-sign,-.035)),inward)
            sphere_in_hand=pad+V((.10*sign,-1.,.035)).normalized()*self.r
            if s=='.R':
                # Follow a descending stroke only partway; a ball drops faster than a wrist.
                punch=tween(phase,[(-1,.128),(-.50,.078),(-.15,.004),(0,0),
                                   (.15,.012),(.48,.107),(1,.128)])
                q=_align(V((1,.075,-.06-.6*punch)),V((0,.23,-1)))
                apex=V((position.x-.035*punch,-.16+.012*sin(pi*phase),
                        max(position.z,.872-punch)))
                # The right hand rolls from top to side as the ball is gathered.
                if gather>0:
                    q=q.slerp(grip,gather)
                    apex=apex.lerp(position,ramp(t,141,145))
                wrist=apex-q @ (sphere_in_hand-wrist0)
            else:
                q=YAW @ Q(X,radians(-7+2*sin(.12*t)))
                wrist=pos+V((.111+.008*height,.306+.006*sin(.16*t),.618+.008*sin(.14*t)))
                close=ramp(t,135,154)
                wrist=wrist.lerp(carry-grip @ (sphere_in_hand-wrist0),close)
                q=q.slerp(grip,close)
            clav,q_clav=self.pose['clavicle'+s]
            origin=clav+q_clav @ (self.joints['upper_arm'+s]-self.joints['clavicle'+s])
            upper=self.joints['upper_arm'+s]
            elbow=self.joints['forearm'+s]
            reach=(upper-elbow).length+(elbow-wrist0).length-.004
            if (wrist-origin).length>reach:
                self.max_wrist_correction=max(self.max_wrist_correction,(wrist-origin).length-reach)
                wrist=origin+(wrist-origin).normalized()*reach
            self.limb(('upper_arm'+s,'forearm'+s,'hand'+s),wrist,V((-.45,(.49+.55*(1-gather))*sign,-1)),q)
            # Flex the digits independently, delayed on the lighter outside fingers.
            for n,k in (('index',0),('middle',1),('ring',2),('thumb',3)):
                amount=(.15+.08*sin(.29*t-.37*k))
                if s=='.R':
                    amount+=.23*height*(1-gather)
                amount+=.41*ramp(t,140+k*.45,154+k*.45)
                for i in (1,2,3):
                    name=f'{n}.{i:02d}'+s
                    if name not in self.bind:
                        continue
                    angle=radians(-amount*(5,16,13)[i-1]*(.5 if k==3 else 1))
                    base=self.bind[name]
                    self.quat(name,base.inverted() @ Q(X,angle) @ base)

    def checks(self,start,end):
        def add(label,bone,anchor,first,last,target,prop=None,radius=0,tol=.0015):
            a,b=max(start,first+1),min(end,last+1)
            if a<=b:
                self.contacts.append(Contact(label,bone,anchor,a,b,target,tol,prop,radius))
        for s in ('.L','.R'):
            foot='foot'+s
            rest=self.joints[foot]
            p=(rest.x,0,0)
            prev=0
            for i,(a,b,x) in enumerate((*STEPS[s],(213,213,0))):
                xx=_shoe(prev,s)[0]
                add(f"plant{s}:{i}",foot,p,prev,a,(xx,rest.x,0))
                prev=b
            xx=_shoe(213,s)[0]
            add('toe-off'+s,'toe'+s,(rest.x,-.198,0),213,216,(xx+.198,rest.x,0))
            add('grip'+s,'hand'+s,self.hand_points[s],154,224,(0,0,0),self.ball,self.r,.003)
        for t in TOPS[:-1]:
            add(f"dribble:{t}",'hand.R',self.hand_points['.R'],t,t,(0,0,0),self.ball,self.r,.003)
        return audit_motion(self.rig,self.contacts,start,end)


def animate_actor(rig, ball, *, start=1, end=225, radius=.134, audit=True):
    """Bake once to a fresh, unparented compatible rig in a 25 fps scene."""
    if not 1<=start<=end<=225 or not (0<radius<.3):
        raise ValueError("Expected Blender frames 1–225 and radius in metres")
    if rig.parent or ball.parent:
        raise ValueError("Expected unparented rig/ball; keep ball channels independent")
    if any(abs(s-1.)>1e-6 for s in rig.scale):
        raise ValueError("Apply actor scale and calibrate joints before baking")
    scene=bpy.context.scene
    if abs(scene.render.fps/scene.render.fps_base-25)>1e-5:
        raise ValueError("Observed timing requires 25 fps")
    rig.rotation_mode='QUATERNION'
    rig.rotation_quaternion=YAW
    baker=_Bake(rig,ball,radius)
    for t in range(start-1,end):
        baker.step(t)
    # One solved sample per frame: prevent additional unrequested overshoots.
    for animated in (rig,ball):
        action=animated.animation_data.action
        if hasattr(action,'fcurves'):
            for curve in action.fcurves:
                if animated==ball and curve.data_path!='location':
                    continue
                for point in curve.keyframe_points:
                    point.interpolation='LINEAR'
    scene.frame_set(start)
    report={'range':[start,end],'solver':'explicit two-link FK bake',
            'max_reach_fraction':baker.max_reach,'max_pelvis_correction_m':baker.max_floor_correction,
            'max_wrist_correction_m':baker.max_wrist_correction,'min_ball_floor_clearance_m':baker.lowest,
            'min_estimated_head_ball_clearance_m':baker.clearance}
    if audit:
        report['motion']=baker.checks(start,end)
    return report
