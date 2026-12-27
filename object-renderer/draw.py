import bpy as b,math,sys,os
from mathutils import Vector
b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene;s.render.engine='CYCLES';s.cycles.samples=5;s.cycles.use_denoising=True;s.render.resolution_x=800;s.render.resolution_y=620;s.render.resolution_percentage=100;s.render.film_transparent=True;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGBA';s.view_settings.view_transform='Standard'
s.world=b.data.worlds.new('Studio');s.world.color=(.6,.64,.8)
def aim(o):o.rotation_euler=(Vector((0,0,0))-o.location).to_track_quat('-Z','Y').to_euler()
for x,y,z,p in [(-4,-4,6,550),(3,1,4,330)]:
 b.ops.object.light_add(type='AREA',location=(x,y,z));o=b.context.object;o.data.energy=p;o.data.size=4;aim(o)
b.ops.object.camera_add(location=(0,-8,2));cam=s.camera=b.context.object;cam.data.type='ORTHO';cam.data.ortho_scale=4;aim(cam)
R='e63820';Y='ffc12b';C='2abfcc';B='2463a4';W='fffaee';K='232348';M='a2bbd4';O='fc7220';G='4aae66'
def obj(x,y,z,w,h,d,col,t='box',rot=0):
 if t=='box':b.ops.mesh.primitive_cube_add()
 if t=='ball':b.ops.mesh.primitive_uv_sphere_add()
 if t=='cyl':b.ops.mesh.primitive_cylinder_add(vertices=48)
 if t=='ring':b.ops.mesh.primitive_torus_add(major_radius=.8,minor_radius=.2)
 ob=b.context.object;ob.scale=(w/2,h/2,d/2);b.ops.object.transform_apply(location=False,rotation=False,scale=True);ob.location=x,y,z;ob.rotation_euler.x=rot
 if t in ('box','cyl'):
  m=ob.modifiers.new('Round','BEVEL');m.width=min(.08,w/5,h/5,d/5);m.segments=4
 else:
  for p in ob.data.polygons:p.use_smooth=True
 mat=b.data.materials.get(col) or b.data.materials.new(col);mat.diffuse_color=tuple((int(col[i:i+2],16)/255)**2.2 for i in [0,2,4])+(1,);mat.roughness=.33;mat.metallic=.42 if col in [M,Y] else .0;mat.use_nodes=True;bs=mat.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=mat.diffuse_color;bs.inputs['Metallic'].default_value=mat.metallic;bs.inputs['Roughness'].default_value=.32;ob.data.materials.append(mat);return ob
def disk(x,y,z,r,c):obj(x,y,z,r,r,.1,c,'cyl',math.pi/2)
n=int(sys.argv[1])
if n==0:
 obj(0,0,0,1.1,1.1,1.8,C,'cyl');obj(0,0,0,1.13,1.13,.82,W,'cyl');obj(0,0,.88,1.05,1.05,.55,C,'ball');obj(0,0,1.16,.55,.55,.25,R,'cyl');disk(0,-.56,0,.54,B)
elif n==1:
 obj(0,0,0,1.7,.45,2,K);obj(0,-.24,.4,1.4,.06,.65,C);obj(-.67,0,1.13,.12,.12,.78,K,'cyl')
 for i in range(5):obj(0,-.24,-.74+i*.15,1.28,.08,.06,M)
 disk(.51,-.26,.89,.12,R)
elif n==2:
 obj(0,0,0,2,2,2,Y,'ring');obj(0,0,.45,.76,.76,.8,C,'ball')
elif n==3:
 obj(0,0,0,2.4,2.4,.62,K,'cyl',1.57);disk(0,-.3,0,1.5,M);disk(0,-.38,0,.65,B)
 for i in range(6):disk(.51*math.cos(i*1.047),-.38,.51*math.sin(i*1.047),.16,K)
elif n==4:
 obj(0,0,0,2.5,2.5,1.8,R,'ring',1.57)
 for i in range(3):obj(0,0,0,2.2,.18,.17,R).rotation_euler.y=i*math.pi/3
 disk(0,-.12,0,.5,M)
elif n==5:
 obj(-.85,0,0,1.1,1.1,1,Y,'ring',1.57);obj(.47,0,0,2,.22,.27,Y)
 for x in [1.25,.73]:obj(x,0,-.24,.21,.2,.35,Y)
elif n==6:
 obj(0,0,-.2,1.6,.6,1.9,B);obj(0,-.32,-.35,1.3,.12,1.4,W);obj(0,0,.87,.86,.56,.72,M,'ring',1.57);disk(0,-.44,-.2,.48,K);obj(0,-.44,-.52,.2,.08,.57,K)
elif n==7:
 for i in range(5):obj(.05*i,0,-.67+.32*i,2.3,1.4,.31,[C,W,Y,W,R][i])
elif n==8:
 obj(0,0,0,1.3,.25,2.42,K);obj(0,-.14,.08,1.14,.06,1.9,B);disk(0,-.2,-1,.17,M);disk(0,-.2,.56,.46,W);obj(0,-.2,.04,.86,.06,.48,W,'ball')
elif n==9:
 obj(0,0,0,1.9,1.9,.22,Y,'cyl',1.57);disk(0,-.11,0,1.54,O);obj(0,-.22,0,.22,.08,1.14,Y)
elif n==10:
 obj(0,0,-.18,1.9,1.9,1.24,M,'cyl');obj(0,0,.45,1.86,1.86,.08,O,'cyl')
 for x in [-1.1,1.1]:obj(x,0,.22,.55,.34,.15,K)
elif n==11:
 obj(0,0,-.15,2,1.5,1.6,R,'ball');obj(0,0,.69,.12,.13,.63,K);obj(.38,0,.8,.7,.32,.32,G,'ball')
elif n==12:
 obj(0,0,0,2.24,.72,1.43,B);obj(0,0,.73,1,.3,.88,M,'ring',1.57)
 for x in [-.63,.63]:obj(x,0,0,.23,.8,1.49,Y)
elif n==13:
 obj(0,0,0,1.68,1.68,1.72,W,'cyl');obj(0,0,.87,1.5,1.5,.04,'673623','cyl');obj(.89,0,0,1.2,1.2,1.3,W,'ring',1.57);disk(0,-.8,0,.82,B)
elif n==14:
 obj(0,0,0,2,2,.46,B,'cyl',1.57);disk(0,-.24,0,1.8,W)
 for i in range(12):disk(.76*math.cos(.524*i),-.29,.76*math.sin(.524*i),.1,K)
 obj(.28,-.37,0,.63,.09,.1,K);obj(0,-.37,.32,.09,.09,.7,R)
elif n==15:
 obj(0,0,0,2.6,.25,1.7,O);obj(0,-.16,0,2.4,.11,1.5,W);obj(0,-.26,.8,.8,.16,.26,M)
 for i in range(4):obj(-.1,-.25,.4-.25*i,1.7,.1,.06,B)
elif n==16:
 obj(0,0,0,1.67,1.67,1.6,C,'ring',1.57);obj(0,0,-.87,.83,.64,1,G,'ball');disk(0,-.32,-.81,.15,W)
elif n==17:
 obj(0,0,0,2.7,.6,.22,Y);obj(-1.28,0,0,.42,.64,.24,R);obj(1.36,0,0,.27,.55,.13,K)
elif n==18:
 obj(0,0,0,1.9,1.55,1.62,Y);obj(0,0,0,2,1.57,.3,R);obj(0,0,0,.32,1.6,1.65,R)
 for x in [-.32,.32]:obj(x,0,.96,.76,.6,.61,R,'ring',1.57)
else:
 obj(0,0,0,2.4,.72,1.6,M);obj(0,-.38,0,2.28,.12,1.46,K);disk(0,-.5,0,1.25,B);disk(0,-.58,0,.8,C);disk(-.18,-.64,.16,.21,W);disk(.87,-.48,.49,.18,R)
for i in range(10):
 a=(i-4.5)*.088;cam.location=(8*math.sin(a),-8*math.cos(a),2+.7*math.cos(a*6));aim(cam);s.render.filepath=os.path.abspath(f'{n}_{i}.png');b.ops.render.render(write_still=True)
