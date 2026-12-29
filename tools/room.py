# Builds the room. usage: blender -b -P tools/room.py -- <mode: view|export|bake> [args]
import bpy,bmesh,sys,json,math,random,os
import numpy as np
from mathutils import Vector,Matrix,Euler,noise
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));TEX=ROOT+'/public/assets/tex/'
argv=sys.argv[sys.argv.index('--')+1:];MODE=argv[0]
random.seed(4);bpy.ops.wm.read_factory_settings(use_empty=True)
SC=bpy.context.scene;COL=SC.collection;MATS={};BAKE=[];FX={};DYN={}
META=dict(spots=[],bulbs=[],balls=[],flames=[],knock=[])
rad=math.radians;pi=math.pi
def lin(h): h=h.lstrip('#');return [((int(h[i:i+2],16)/255+.055)/1.055)**2.4 if int(h[i:i+2],16)>10 else int(h[i:i+2],16)/255/12.92 for i in(0,2,4)]
def mat(tex='',tint='#ffffff',rough=.8,metal=0,emit=0):
  k=f'{tex}|{tint}|{rough}|{metal}|{emit}'
  if k in MATS:return MATS[k]
  m=bpy.data.materials.new(k);MATS[k]=m;m.use_nodes=True;nt=m.node_tree;b=[n for n in nt.nodes if n.type=='BSDF_PRINCIPLED'][0]
  b.inputs['Roughness'].default_value=rough;b.inputs['Metallic'].default_value=metal;c=lin(tint)+[1]
  if tex:
    im=nt.nodes.new('ShaderNodeTexImage');f=TEX+tex+('_c.png' if tex=='pine' else '_c.jpg');im.image=bpy.data.images.load(f,check_existing=True);uv=nt.nodes.new('ShaderNodeUVMap');uv.uv_map='uv0';nt.links.new(uv.outputs[0],im.inputs[0])
    mx=nt.nodes.new('ShaderNodeVectorMath');mx.operation='MULTIPLY';mx.inputs[1].default_value=c[:3];nt.links.new(im.outputs[0],mx.inputs[0]);nt.links.new(mx.outputs[0],b.inputs['Base Color'])
    if tex=='pine': nt.links.new(im.outputs[1],b.inputs['Alpha'])
  else: b.inputs['Base Color'].default_value=c
  if emit: b.inputs['Emission Color'].default_value=c;b.inputs['Emission Strength'].default_value=emit
  m['k']=k;return m
def finish(me,name,m,smooth,group):
  if smooth: me.shade_smooth()
  o=bpy.data.objects.new(name,me);COL.objects.link(o);me.materials.append(m)
  if group is None: BAKE.append(o)
  elif group.startswith('dyn_'): DYN.setdefault(group,[]).append(o)
  else: FX.setdefault(group,[]).append(o)
  return o
def place(o,loc=(0,0,0),rot=(0,0,0),scale=None):
  M=Matrix.Translation(loc)@Euler([rad(a) for a in rot],'XYZ').to_matrix().to_4x4()
  if scale: M=M@Matrix.Diagonal((*scale,1))
  o.data.transform(M);
  if scale and scale[0]*scale[1]*scale[2]<0:o.data.flip_normals()
  return o
def boxuv(me,s=1.,la=None):
  uv=me.uv_layers.get('uv0') or me.uv_layers.new(name='uv0')
  if la is None:
    c=np.array([v.co[:] for v in me.vertices]);la=int(np.argmax(c.max(0)-c.min(0)))
  off=(random.random(),random.random())
  for p in me.polygons:
    n=p.normal;a=max(range(3),key=lambda i:abs(n[i]));ax=[i for i in range(3) if i!=a]
    if la in ax: u=la;v=[i for i in ax if i!=la][0]
    else: u,v=ax
    for li in p.loop_indices:
      co=me.vertices[me.loops[li].vertex_index].co;uv.data[li].uv=(co[u]*s+off[0],co[v]*s+off[1])
def box(size,loc,m,rot=(0,0,0),bev=.006,s=1.,la=None,seg=2,group=None,name='box'):
  bm=bmesh.new();bmesh.ops.create_cube(bm,size=1);bmesh.ops.scale(bm,vec=size,verts=bm.verts)
  b=min(bev,min(size)*.45)
  if b>0: bmesh.ops.bevel(bm,geom=bm.edges[:],offset=b,segments=seg,affect='EDGES',profile=.6)
  me=bpy.data.meshes.new(name);bm.to_mesh(me);bm.free();boxuv(me,s,la);o=finish(me,name,m,False,group);me.shade_smooth()
  me.set_sharp_from_angle(angle=rad(40));return place(o,loc,rot)
def grid(fn,nu,nv,m,us=1.,vs=1.,closeu=False,name='g',group=None,flip=False,caps=False):
  V=[];U=[]
  for j in range(nv+1):
    for i in range(nu+1): V.append(fn(i/nu,j/nv));U.append((i/nu*us,j/nv*vs))
  F=[]
  for j in range(nv):
    for i in range(nu):
      a=j*(nu+1)+i;q=(a,a+1,a+nu+2,a+nu+1);F.append(q[::-1] if flip else q)
  me=bpy.data.meshes.new(name);me.from_pydata([tuple(v) for v in V],[],F);uv=me.uv_layers.new(name='uv0')
  for l,d in zip(me.loops,uv.data): d.uv=U[l.vertex_index]
  if closeu or caps:
    bm=bmesh.new();bm.from_mesh(me);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-5);bmesh.ops.dissolve_degenerate(bm,dist=1e-6,edges=bm.edges);bm.to_mesh(me);bm.free()
  return finish(me,name,m,True,group)
def lathe(prof,loc,m,n=28,s=1.,rot=(0,0,0),group=None,sub=1,name='lathe'):
  P=[Vector((r,0,z)) for r,z in prof];L=[0]
  for a,b in zip(P,P[1:]):L.append(L[-1]+(b-a).length)
  k=len(P)-1;R=max(p.x for p in P)
  def f(u,v):
    i=min(int(round(v*k)),k);p=P[i];a=u*2*pi;return (p.x*math.cos(a),p.x*math.sin(a),p.z)
  o=grid(f,n,k,m,max(1,round(2*pi*R*s)) ,1,True,name,group);uv=o.data.uv_layers['uv0'].data
  for d in uv: d.uv.y=L[min(int(round(d.uv.y*k)),k)]*s
  o.data.set_sharp_from_angle(angle=rad(50));return place(o,loc,rot)
def tube(pts,r,m,n=10,s=1.,group=None,flat=1.,sub=0,name='tube',cap=True):
  P=[Vector(p) for p in pts]
  if sub:
    Q=[2*P[0]-P[1]]+P+[2*P[-1]-P[-2]];o=[]
    for i in range(1,len(Q)-2):
      for k in range(sub):
        t=k/sub;a,b,c,d=Q[i-1:i+3];o.append(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    P=o+[P[-1]]
  if cap: P=[P[0]]+P+[P[-1]]
  k=len(P)-1;T=[(P[min(max(i,1 if cap else 0)+1,k)]-P[max(min(i,k-1 if cap else k)-1,0)]).normalized() for i in range(k+1)];N=T[0].orthogonal().normalized();fr=[]
  for t in T: N=(N-t*N.dot(t)).normalized();fr.append((N.copy(),t.cross(N)))
  L=sum((b-a).length for a,b in zip(P,P[1:]))
  rf=r if callable(r) else (lambda t:r)
  def f(u,v):
    i=int(round(v*k));R=rf(i/k);
    if cap and (i==0 or i==k):R*=.02
    a=u*2*pi;return P[i]+fr[i][0]*math.cos(a)*R+fr[i][1]*math.sin(a)*R*flat
  o=grid(f,n,k,m,1,1,True,name,group)
  for d in o.data.uv_layers['uv0'].data: d.uv=(d.uv.y*L*s,round(max(1,2*pi*rf(.5)*s))*d.uv.x)
  return o
def nz(p,f=1.,s=0): return noise.noise(Vector(p)*f+Vector((s,s*1.7,s*.3)))
def cushion(size,loc,m,rot=(0,0,0),r=.05,puff=.02,wr=.006,n=12,s=1.,seed=0,group=None,name='cushion',taper=0):
  bm=bmesh.new();bmesh.ops.create_cube(bm,size=2);bmesh.ops.subdivide_edges(bm,edges=bm.edges[:],cuts=n,use_grid_fill=True);h=Vector(size)/2;r=min(r,min(h)*.98);inn=h-Vector((r,r,r))
  for v in bm.verts:
    q=v.co.copy();p=Vector([q[i]*h[i] for i in range(3)]);c=Vector([max(-inn[i],min(inn[i],p[i])) for i in range(3)]);d=p-c
    if d.length>1e-6: p=c+d.normalized()*r if max(abs(q.x),abs(q.y),abs(q.z))>.999 else p
    a=max(range(3),key=lambda i:abs(q[i]));o=[i for i in range(3) if i!=a];k=(1-q[o[0]]**2)*(1-q[o[1]]**2);p[a]+=math.copysign(puff*k**.7,q[a])
    if taper: f=1-taper*(q.z*.5+.5);p.x*=f;p.y*=f
    w=nz(p,9,seed)*wr+nz(p,22,seed+5)*wr*.45;p+=(d.normalized() if d.length>1e-6 else Vector((0,0,1)))*w;v.co=p
  me=bpy.data.meshes.new(name);bm.to_mesh(me);bm.free();boxuv(me,s);o=finish(me,name,m,True,group);return place(o,loc,rot)
def pillow(w,h,t,loc,m,rot=(0,0,0),s=1.,seed=0,n=16,piping=None):
  def side(sg):
    def f(u,v):
      x=u*2-1;y=v*2-1;k=max(0,(1-abs(x)**2.6)*(1-abs(y)**2.6))**.55;pin=1-.10*(x*x*y*y)+(-.045*(1-y*y)*x*x);pin2=1-.10*(x*x*y*y)-.045*(1-x*x)*y*y
      z=k*t/2+(nz((x,y,sg),2.2,seed)*.014+nz((x,y,sg),5,seed)*.006)*k**.5;return (x*w/2*pin,y*h/2*pin2,z*sg)
    return f
  a=grid(side(1),n,n,m,w*s,h*s);b=grid(side(-1),n,n,m,w*s,h*s,flip=True);place(a,loc,rot);place(b,loc,rot);return a
def ball(r,loc,m,scale=(1,1,1),rot=(0,0,0),n=20,s=1.,noisef=0,seed=0,group=None):
  def f(u,v):
    a=u*2*pi;b=(v-.5)*pi;p=Vector((math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)))
    return p*(r*(1+(nz(p,2.2,seed)*noisef if noisef else 0)))
  o=grid(f,n,n//2,m,max(1,round(6.3*r*s)),max(.5,3.1*r*s),True,'ball',group);return place(o,loc,rot,scale)
def spot(id,breed,p,yaw,pose,out,**k): META['spots'].append(dict(id=id,breed=breed,p=p,yaw=yaw,pose=pose,out=out,**k))

# ---------------------------------------------------------------- shell
WX,WY,H=3.0,2.5,2.62
DK=mat('wood_dark',rough=.45);MD=mat('wood_mid',rough=.45);LT=mat('wood_light',rough=.5);CREAM=mat('','#e6dcc6',.55);BRASS=mat('','#b98a45',.3,1);IRON=mat('','#1b1a1a',.5,.6);WALL=mat('wall',rough=.9);PLA=mat('plaster',rough=.95)
def quad(a,b,c,d,m,us,vs):
  A,B,C,D=[Vector(x) for x in(a,b,c,d)];return grid(lambda u,v:(A*(1-u)+B*u)*(1-v)+(D*(1-u)+C*u)*v,8,8,m,us,vs)
quad((-WX,-WY,0),(WX,-WY,0),(WX,WY,0),(-WX,WY,0),mat('floor',rough=.38),2*WX/1.1,2*WY/1.6)
quad((-WX,WY,H),(WX,WY,H),(WX,-WY,H),(-WX,-WY,H),PLA,4,3.5)
def wallseg(a,b,z0,z1,m=WALL,t=1.15):
  L=(Vector(b)-Vector(a)).length;o=quad((*a,z0),(*b,z0),(*b,z1),(*a,z1),m,L*t,(z1-z0)*t)
  for d in o.data.uv_layers['uv0'].data:d.uv.y+=z0*t
# window hole on east wall y -.68..0.88, z .82..2.18
WB=(-.68,.88,.82,2.18)
wallseg((-WX,WY),(WX,WY),0,H);wallseg((WX,-WY),(-WX,-WY),0,H);wallseg((-WX,-WY),(-WX,WY),0,H)
wallseg((WX,WY),(WX,WB[1]),0,H);wallseg((WX,WB[0]),(WX,-WY),0,H);wallseg((WX,WB[1]),(WX,WB[0]),0,WB[2]);wallseg((WX,WB[1]),(WX,WB[0]),WB[3],H)
def run(a,b,skip=()):
  a=Vector((*a,0));b=Vector((*b,0));d=(b-a);L=d.length;d/=L;n=Vector((-d.y,d.x,0));an=math.degrees(math.atan2(d.y,d.x));mid=(a+b)/2
  def bx(l,th,h,c,z,m=CREAM,bev=.004): box((l,th,h),(*(c+n*th/2).xy,z),m,(0,0,an),bev,s=1)
  bx(L,.018,.86,mid,.43);bx(L,.035,.13,mid,.065,bev=.012);bx(L,.045,.05,mid,.88,bev=.014);bx(L,.06,.07,mid,H-.035,bev=.02)
  k=max(1,round(L/.62));w=L/k
  for i in range(k):
    c=a+d*(w*(i+.5))
    for z,l,h in((.76,w-.13,.022),(.2,w-.13,.022)): bx(l,.03,h,c,z,bev=.008)
    for sg in(1,-1): bx(.022,.03,.58,c+d*sg*(w-.13)/2,.48,bev=.008)
run((WX,WY),(-WX,WY));run((-WX,WY),(-WX,-WY));run((-WX,-WY),(1.33,-WY));run((2.2,-WY),(WX,-WY));run((WX,-WY),(WX,WY))
for x in(-1.9,0.15,2.2): box((.13,2*WY,.15),(x,0,H-.075),DK,bev=.012,s=1)
# ---------------------------------------------------------------- fireplace (north)
BR=mat('brick',rough=.9);SOOT=mat('brick','#4a403a',.95);ST=mat('plaster','#8f8a84',.8)
bs=1.25
for sg in(1,-1): box((.42,.42,1.2),(sg*.66,2.29,.6),BR,bev=.004,s=bs,la=0)
box((1.74,.42,.44),(0,2.29,.98),BR,bev=.004,s=bs,la=0);box((1.5,.3,H-1.2),(0,2.35,(H+1.2)/2),PLA,bev=.004,s=.8)
box((.9,.05,.78),(0,2.435,.39),SOOT,bev=0,s=bs,la=0)
for sg in(1,-1): box((.02,.4,.78),(sg*.445,2.29,.39),SOOT,bev=0,s=bs,la=1)
box((.9,.42,.02),(0,2.29,.765),SOOT,bev=0,s=bs);box((2.0,.62,.055),(0,1.98,.0275),ST,bev=.012,s=.8);box((.9,.4,.02),(0,2.29,.062),SOOT,bev=0,s=bs)
box((.98,.05,.09),(0,2.075,.80),ST,bev=.01);box((2.0,.42,.07),(0,2.13,1.225),DK,bev=.012,s=1);box((1.86,.34,.05),(0,2.15,1.17),DK,bev=.015)
for sg in(1,-1): box((.1,.12,.16),(sg*.82,2.02,1.08),DK,bev=.02)
BARK=mat('bark',rough=.95);END=mat('wood_light','#e8c79a',.8)
def log(a,b,r,bark=BARK):
  a=Vector(a);b=Vector(b);tube([a.lerp(b,i/6)+Vector((nz((i,r,a.x),1.3),nz((r,i,a.y),1.3),0))*r*.12 for i in range(7)],lambda t:r*(1+.05*math.sin(t*9+a.x*40)),bark,14,2.,cap=False)
  d=(b-a).normalized();q=d.to_track_quat('Z','Y').to_euler();e=[math.degrees(x) for x in q]
  for p,s in((a,-1),(b,1)):
    pf=[(0,0),(r*.35,.0005),(r*.7,.0),(r*.93,-.001),(r*1.0,-.006)];o=lathe(pf[::-1] if s>0 else pf,(0,0,0),END,14,3.);place(o,p,e,(1,1,s))
for z,y,l in((.12,2.2,.62),(.12,2.36,.6)): log((-l/2,y,z),(l/2,y+.03,z+.01),.055)
log((-.24,2.16,.22),(.22,2.38,.235),.05);log((.26,2.2,.2),(-.16,2.36,.28),.042)
for x in(-.3,-.1,.1,.3): box((.014,.3,.014),(x,2.26,.085),IRON,bev=.003)
for sg in(1,-1): tube([(sg*.3,2.08,.06),(sg*.3,2.08,.2),(sg*.33,2.06,.26)],.011,IRON,8,sub=4)
META['fire']=[0,2.24,.16]
# mantel garland anchors & candles
CAN=mat('','#efe3c8',.5)
def candle(x,y,z,h=.12,r=.022,hold=True,lit=True):
  if hold: lathe([(0,0),(r*1.9,0),(r*2,.006),(r*.7,.012),(r*.6,.03),(r*1.2,.04),(r*1.25,.05),(0,.05)],(x,y,z),BRASS,20)
  z0=z+(.048 if hold else 0);lathe([(0,0),(r,0),(r,h),(r*.8,h+.002),(r*.5,h-.004),(0,h-.004)],(x,y,z0),CAN,20)
  if lit: META['flames'].append([x,y,z0+h+.004])
for x,h in((-.88,.16),(-.78,.10),(.93,.14)): candle(x,2.12,1.26,h)
# mantel clock
lathe([(0,-.05),(.14,-.05),(.15,-.03),(.15,.03),(.135,.05),(.125,.045),(.125,.035),(0,.035)],(0,2.14,1.455),DK,40,rot=(90,0,0));lathe([(.124,0),(0,0)],(0,2.104,1.455),mat('','#f5edd9',.4),40,rot=(90,0,0))
box((.32,.13,.05),(0,2.14,1.285),DK,bev=.015);META['clock']=[0,2.098,1.455]
for i in range(12):
  a=i*pi/6;box((.006,.003,.022 if i%3 else .032),(math.sin(a)*.105,2.102,1.455+math.cos(a)*.105),mat('','#1d1512',.5),(0,math.degrees(a),0),bev=0)
# maneki figurines on the right of the mantel (one spot is real)
CER=mat('','#f6f0e6',.18);RED=mat('','#b3221c',.35);GOLD=mat('','#d8a33a',.28,1);BLK=mat('','#141110',.3);PNK=mat('','#d98f86',.4);ORG=mat('','#c4692a',.25)
def maneki(x,y,z,s,yaw,arm=1):
  o0=len(BAKE);B=lambda r,l,m,sc=(1,1,1),rot=(0,0,0),n=16:ball(r,l,m,sc,rot,n)
  B(.058,(0,0,.062),CER,(1,.9,1.1));B(.046,(0,-.004,.150),CER,(1.12,.98,.95),n=18)
  for sg in(1,-1):
    lathe([(0,.036),(.004,.03),(.017,0)],(sg*.03,-.002,.183),CER,10,rot=(0,sg*18,0));lathe([(0,.028),(.003,.024),(.010,0)],(sg*.0295,-.0085,.185),PNK,8,rot=(4,sg*18,0))
    B(.0055,(sg*.018,-.047,.155),BLK,(1,.5,1.35),n=10);B(.02,(sg*.032,-.032,.012),CER,(1,1.3,.7),n=12)
  B(.004,(0,-.049,.143),PNK,n=8);lathe([(.034,-.006),(.041,0),(.034,.006)],(0,-.002,.112),RED,20);B(.010,(0,-.045,.104),GOLD,n=12)
  tube([(arm*.045,-.01,.085),(arm*.068,-.022,.12),(arm*.064,-.026,.17)],lambda t:.017-.002*t,CER,10,sub=4);B(.019,(arm*.063,-.03,.178),CER,(1,.8,1.05),n=12);tube([(-arm*.045,-.01,.085),(-arm*.05,-.04,.055),(-arm*.03,-.052,.045)],.015,CER,10,sub=4)
  B(.026,(0,-.05,.05),GOLD,(.7,.35,1),n=14);B(.026,(-arm*.02,.02,.178),ORG,(.8,.8,.5),n=12)
  for o in BAKE[o0:]: place(o,(x,y,z),(0,0,yaw),(s,s,s))
maneki(.34,2.13,1.26,1.5,8);maneki(.72,2.12,1.26,1.35,-12,-1)
spot('mantel','bobtail',[.53,2.12,1.26],4,'sit',[.5,1.25],s=.74)
# stockings
FLEECE=mat('knit_cream','#ffffff',.95)
def stocking(x,m,z=1.17,y=1.90,s=1.,kit=False):
  P=[(x,y,z),(x,y,z-.10),(x,y,z-.2),(x+.012,y,z-.27),(x+.06,y,z-.315),(x+.125,y,z-.325)]
  tube([Vector(p) for p in P],lambda t:(.062+.006*math.sin(t*8)-.012*math.sin(min(1,t*1.6)*pi)*.6)*(1 if t<.93 else .75),m,20,3.,flat=.72,sub=6)
  tube([(x,y,z+.035),(x,y,z+.03),(x,y,z-.045),(x,y,z-.05)],.073,FLEECE,20,4.,flat=.78,cap=False,sub=3);tube([(x-.05,y+.02,z+.03),(x-.05,y+.045,z+.07),(x-.045,y+.03,z+.03)],.004,FLEECE,6,sub=4)
stocking(-.62,mat('knit_red',rough=.95));stocking(-.24,mat('tartan',rough=.9));stocking(.62,mat('knit_plain','#2f6a4a',.95));stocking(.2,mat('knit_plain','#d98a4a',.95),kit=True)
spot('stocking','kitten',[.2,1.915,1.055],0,'beg',[.2,1.3],tail='hide')
# log rack (right) & coal scuttle (left)
for x in(1.02,1.54):
  for y in(1.95,2.33): box((.022,.022,.62),(x,y,.31),IRON,bev=.003)
  for z in(.06,.6): box((.022,.4,.022),(x,2.14,z),IRON,bev=.003)
for y in(1.95,2.33): box((.54,.022,.022),(1.28,y,.06),IRON,bev=.003)
r_=random.Random(2)
for row,(n,z) in enumerate([(5,.125),(4,.215),(1,.305)]):
  for i in range(n):
    x=1.09+(.48*(i+.5)/5 if row==0 else .095*(i+1) if row==1 else .4);R=r_.uniform(.043,.05);log((x,1.93+r_.uniform(0,.03),z),(x+r_.uniform(-.01,.01),2.34,z),R)
spot('logs','toti',[1.225,2.16,.262],-8,'loaf',[1.15,1.35])
SC_=mat('','#121111',.42,.7);lathe([(0,.02),(.13,.02),(.15,.05),(.19,.27),(.2,.30),(.193,.30),(.18,.27),(.14,.06),(0,.05)],(-1.18,2.08,0),SC_,32);COAL=mat('bark','#4a4a4c',.6)
for i in range(46):
  a=random.uniform(0,6.28);r=random.uniform(0,.165)**.9;ball(random.uniform(.026,.045),(-1.18+math.cos(a)*r,2.08+math.sin(a)*r,random.uniform(.17,.26)-r*.12),COAL,(1,random.uniform(.7,1),random.uniform(.6,.9)),(random.uniform(0,90),random.uniform(0,90),0),8,3.,.55,i)
for i in range(5): ball(random.uniform(.02,.035),(-1.18+random.uniform(-.3,.25),1.8+random.uniform(-.08,.1),.07 if random.random()<2 else .02),COAL,(1,.8,.7),(i*40,20,0),8,3.,.5,i+70)
spot('coal','black',[-1.18,2.10,.205],14,'curl',[-1.0,1.3],s=.86)
# poker set
lathe([(0,0),(.09,0),(.095,.015),(.02,.025),(0,.025)],(-.98,1.78,.055),IRON,20)
for i,dx in enumerate((-.03,.0,.03)): tube([(-.98+dx,1.78+.02*(i%2),.08),(-.98+dx*1.3,1.79,.72)],.006,IRON,8);ball(.013,(-.98+dx*1.3,1.79,.73),BRASS,n=10)
# ---------------------------------------------------------------- cupboard (NW)
cx,cy=-2.28,2.17;cw,cd,ch=1.12,.6,1.92
for sg in(1,-1): box((.03,cd,ch-.1),(cx+sg*(cw/2-.015),cy,ch/2+.05),MD,la=2,s=1)
box((cw,cd,.03),(cx,cy,.115),MD);box((cw,.02,ch-.1),(cx,cy+cd/2-.01,ch/2+.05),DK,la=2);box((cw+.1,cd+.06,.06),(cx,cy-.02,ch+.02),MD,bev=.02);box((cw+.04,cd+.03,.1),(cx,cy-.01,.06),MD,bev=.015);box((cw-.05,cd-.04,.022),(cx,cy,.68),MD);box((cw-.05,cd-.04,.022),(cx,cy,1.42),MD)
def door(hx,sg,ang):
  o0=len(BAKE);w=cw/2-.004;hh=ch-.18
  box((w,.022,hh),(-sg*w/2,0,0),MD,la=2)
  for z,h in((.42,.74),(-.44,.70)):
    box((w-.13,.012,h),(-sg*w/2,-.012,z),MD,la=2,bev=.01)
    for dz in(h/2+.012,-h/2-.012): box((w-.09,.022,.024),(-sg*w/2,-.014,z+dz),MD,bev=.008)
    for dx in(1,-1): box((.024,.022,h+.045),(-sg*w/2+dx*(w-.115)/2,-.014,z),MD,la=2,bev=.008)
  ball(.016,(-sg*(w-.035),-.03,-.02),BRASS,n=12)
  for o in BAKE[o0:]: place(o,(hx,cy-cd/2-.012,ch/2+.07),(0,0,ang))
door(cx+cw/2,1,5);door(cx-cw/2,-1,-100)
# inside: folded silver-grey blankets, boxes, silverware
for i,(m,h) in enumerate([(mat('knit_grey','#ffffff',.95),.07),(mat('knit_plain','#b9b5ae',.95),.06),(mat('linen','#cfcac2',.95),.05)]): cushion((.5,.4,h),(cx-.2,cy+.02,.71+[0,.07,.13][i]+h/2),m,(0,0,[0,2,-3][i]),.03,.008,.004,10,3.,i)
SIL=mat('','#c9c7c2',.22,1)
def teapot(x,y,z,s=1):
  lathe([(0,0),(.05*s,0),(.045*s,.01*s),(.08*s,.05*s),(.085*s,.085*s),(.06*s,.125*s),(.035*s,.135*s),(.03*s,.145*s),(.008*s,.155*s),(.012*s,.165*s),(0,.175*s)],(x,y,z),SIL,28);tube([(x+.07*s,y,z+.06*s),(x+.12*s,y,z+.09*s),(x+.135*s,y,z+.13*s)],lambda t:(.017-.008*t)*s,SIL,10,sub=5);tube([(x-.07*s,y,z+.11*s),(x-.13*s,y,z+.11*s),(x-.125*s,y,z+.05*s),(x-.08*s,y,z+.045*s)],.007*s,SIL,8,sub=5)
teapot(cx+.3,cy-.05,.692,1.15);teapot(cx-.05,cy+.1,1.432,1.)
for i in range(4): lathe([(0,0),(.03,0),(.028,.004),(.006,.01),(.006,.07),(.03,.085),(.038,.12),(.034,.16),(.031,.16),(.034,.12),(0,.09)],(cx-.38+i*.085,cy-.12,1.432),SIL,18)
spot('cupboard','mau',[cx-.22,cy+.0,.897],8,'loaf',[-1.75,1.2])
for i,(w,h,c) in enumerate([(.3,.2,'#7a2a24'),(.26,.16,'#c9b48c'),(.34,.24,'#2f4a3f')]): box((w,.36,h),(cx-.35+i*.34,cy,.13+h/2),mat('fabric',c,.8),(0,0,i*4-4),.006,s=4)
# on top of the cupboard: suitcase, hat boxes
LEA=mat('fabric','#6d3f22',.55)
cushion((.56,.38,.19),(cx-.2,cy,ch+.05+.095),LEA,(0,0,5),.03,.004,.001,8,4.)
for dx in(-.16,.16): box((.03,.39,.2),(cx-.2+dx,cy,ch+.147),mat('','#3a2214',.5),(0,0,5),.004)
lathe([(0,0),(.17,0),(.17,.15),(.178,.15),(.178,.2),(.172,.205),(0,.207)],(cx+.33,cy,ch+.05),mat('wrap_star',rough=.6),36,3.)
# ---------------------------------------------------------------- tree (NE)
TX,TY=2.12,1.62;TH=2.32
NEE=mat('pine',rough=.85)
def branch(base,yaw,pitch,L,w,group,droop=.35,seg=4,roll=0,shade=1.):
  M=Matrix.Translation(base)@Matrix.Rotation(yaw,4,'Z')@Matrix.Rotation(-pitch,4,'Y')@Matrix.Rotation(roll,4,'X')
  for k in(0,1):
    def f(u,v):
      x=u*L;y=(v-.5)*w;z=-droop*L*u*u+abs(v-.5)*w*-.25
      p=Vector((x,y if k==0 else y*.25,z if k==0 else z+(v-.5)*w*.8));return M@p
    o=grid(f,seg,2,NEE,1,1,group=group);c=o.data.color_attributes.new('ao','FLOAT_COLOR','POINT')
    for i,d in enumerate(c.data): u=(i%(seg+1))/seg;s=shade*(.25+.75*u**.8);d.color=(s,s,s,1)
rt=random.Random(11);k=0;z=.30
while z<TH-.08:
  t=(z-.3)/(TH-.3);R=.80*(1-t)**.86+.06;n=max(4,int(15*(1-t)+4))
  for i in range(n):
    a=k*2.399+rt.uniform(-.2,.2);k+=1;rr=R*rt.uniform(.86,1.1)
    if abs(((a-math.atan2(-1.0,-1.0)+pi)%(2*pi))-pi)<.52 and .98<z<1.34: rr*=.56  # hollow where the big cat sits
    branch(Vector((TX,TY,z+rt.uniform(-.02,.02))),a,rt.uniform(.05,.3)+t*.55,rr,.42*(1-t)*.8+.17,'fx_tree',rt.uniform(.16,.34),roll=rt.uniform(-.4,.4))
  z+=.068+.03*(1-t)
lathe([(.05,0),(.045,.4),(.03,1.4),(.008,TH)],(TX,TY,.0),BARK,12,2.);lathe([(0,.02),(.16,.02),(.17,.04),(.15,.2),(.16,.22),(.145,.22),(0,.18)],(TX,TY,0),mat('wood_mid','#c08a5a',.7),28)
for i in range(300):
  t=rt.uniform(.02,.97);z=.3+t*(TH-.34);a=i*2.399;R=(.80*(1-t)**.86+.06)*rt.uniform(.72,.98);dz=-.12*R;hol=abs(((a-math.atan2(-1,-1)+pi)%(2*pi))-pi)<.42 and .95<z<1.4
  p=[TX+math.cos(a)*R,TY+math.sin(a)*R,z+dz+.05]
  if i%4==0:
    if not hol and p[0]<2.95 and p[1]<2.45: META['balls'].append([*p[:2],p[2]-.05,rt.uniform(.024,.040),rt.randrange(6)])
  elif not hol: META['bulbs'].append([*p,0])
META['star']=[TX,TY,TH+.09]
spot('tree','coon',[TX-.10,TY-.10,.985],-45,'loaf',[1.2,.75])
SNOW=mat('knit_cream','#ffffff',.97)
o=grid(lambda u,v:(TX+math.cos(u*2*pi)*(.12+v*.62)*(1+.05*math.sin(u*2*pi*9)*v),TY+math.sin(u*2*pi)*(.12+v*.62)*(1+.05*math.sin(u*2*pi*9)*v),.10*(1-v)**1.4+.014+.022*v*(1+math.sin(u*2*pi*9+1.))),72,10,mat('plaster','#ffffff',.97),6,1,True,name='skirt')
for i in range(11):   # puffs of fake snow
  a=2.6+i*.31;ball(random.uniform(.05,.085),(TX+math.cos(a)*.58,TY+math.sin(a)*.58,.045),mat('plaster','#ffffff',.97),(1.3,1.1,.6),(0,0,i*50),16,2.,.35,i)
spot('snow','persian',[TX-.50,TY-.16,.05],-78,'loaf',[1.0,.9])
# gifts
RIB=[mat('','#c9a24a',.35,.4),mat('','#b3181c',.4),mat('','#f2ebdc',.5),mat('','#14523a',.45)]
def gift(w,d,h,x,y,z,yaw,tex,rib,s=2.2,bow=True,open_=False):
  o0=len(BAKE);m=mat(tex,rough=.45)
  if open_:
    for sg in(1,-1): box((.008,d,h),(sg*(w/2-.004),0,h/2),m,bev=.002,s=s);box((w,.008,h),(0,sg*(d/2-.004),h/2),m,bev=.002,s=s)
    box((w,d,.008),(0,0,.004),m,bev=.001,s=s)
  else: box((w,d,h),(0,0,h/2),m,bev=.005,s=s)
  rw=.028
  for sg in(1,-1): box((rw,.004,h),(0,sg*(d/2+.001),h/2),RIB[rib],bev=.001);box((.004,rw,h),(sg*(w/2+.001),0,h/2),RIB[rib],bev=.001)
  if not open_: box((rw,d,.004),(0,0,h+.001),RIB[rib],bev=.001);box((w,rw,.004),(0,0,h+.001),RIB[rib],bev=.001)
  if bow and not open_: bowk((0,0,h+.002),rib)
  for o in BAKE[o0:]: place(o,(x,y,z),(0,0,yaw))
def bowk(p,rib,s=1.,group=None):
  p=Vector(p)
  for k in range(6):
    a=k*pi/3+.2;L=.055*s;d=Vector((math.cos(a),math.sin(a),0));n=Vector((-d.y,d.x,0))
    def f(u,v): t=u*2*pi;return p+d*(L*(1-math.cos(t))*.5)+Vector((0,0,1))*(math.sin(t)*.018*s+.014*s*(1-math.cos(t)))+n*((v-.5)*.026*s*(.35+.65*(1-math.cos(t))*.5))
    grid(f,14,2,RIB[rib],group=group)
gift(.34,.28,.2,1.45,1.92,.02,14,'wrap_stripe',2);gift(.24,.24,.24,1.78,.86,.01,-24,'wrap_star',0);gift(.2,.3,.1,1.45,1.92,.224,-20,'wrap_kraft',1);gift(.3,.22,.13,2.42,.72,.01,10,'wrap_dot',2);gift(.18,.18,.18,2.44,.74,.143,30,'wrap_kraft',3);gift(.16,.13,.1,1.75,.85,.252,20,'wrap_dot',0)
GX,GY=1.30,1.42
gift(.36,.36,.24,GX,GY,.004,22,'wrap_cow',1,3.2,open_=True)
spot('gift','cow',[GX,GY,.035],-30,'sit',[.8,.8],lid='dyn_giftlid',s=.95)
gift(.32,.26,.16,1.02,1.62,.056,-12,'wrap_cow',1,3.2);gift(.17,.2,.12,1.0,1.60,.22,16,'wrap_cow',3,3.2)
box((.39,.39,.035),(0,0,0),mat('wrap_cow',rough=.45),bev=.004,s=3.2,group='dyn_giftlid');box((.03,.395,.037),(0,0,0),RIB[1],bev=.001,group='dyn_giftlid');box((.395,.03,.037),(0,0,0),RIB[1],bev=.001,group='dyn_giftlid');bowk((0,0,.02),1,1.25,'dyn_giftlid')
# ---------------------------------------------------------------- window (east)
y0,y1,z0,z1=WB;ym=(y0+y1)/2;zm=(z0+z1)/2
for z in(z0,z1): box((.16,y1-y0+.2,.07),(WX+.01,ym,z),CREAM,bev=.012)
for y in(y0,y1): box((.16,.07,z1-z0),(WX+.01,y,zm),CREAM,bev=.012)
box((.05,.05,z1-z0),(WX+.03,ym,zm),CREAM);box((.04,y1-y0,.035),(WX+.03,ym,zm+.12),CREAM)
for k in(1,3): box((.03,.025,z1-z0),(WX+.03,y0+(y1-y0)*k/4,zm),CREAM)
box((.24,y1-y0+.3,.035),(WX-.05,ym,z0+.03),CREAM,bev=.012)
FROST=mat('plaster','#eef4ff',.95)
for sg,yy in((1,y0+.04),(-1,ym+.03),(-1,ym-.03),(1,ym+.03),(-1,y1-.04)):
  pass
for k in range(4):   # snow drifts in the pane corners (outside)
  a=y0+(y1-y0)*k/4+.02;w=(y1-y0)/4-.04
  grid(lambda u,v,a=a,w=w,k=k:(WX+.055,a+u*w,z0+.03+v*(.035+.10*abs(u-.45)**1.5*2+.015*math.sin(u*9+k))),16,3,FROST,flip=True)
META['window']=[WX+.05,y0,y1,z0,z1]
tube([(WX-.09,y0-.38,z1+.17),(WX-.09,y1+.38,z1+.17)],.014,BRASS,10)
for y in(y0-.39,y1+.39): ball(.03,(WX-.09,y,z1+.17),BRASS)
def curtain(ya,yb,m,bulge=None):
  nf=int(abs(yb-ya)/.085)
  def f(u,v):
    z=.10+(z1+.13-.10)*v;w=.7+.3*(abs(v-.45)*1.4);yy=ya+(yb-ya)*u;ph=u*nf*2*pi;amp=.036*(1-.30*v)
    x=WX-.090-amp*math.sin(ph+.7*math.sin(v*2.2))-.007*math.sin(ph*.5+v*5)
    if bulge: x-=.13*math.exp(-((u-.5)/.33)**2)*math.exp(-((z-.17)/.2)**2)
    return (x,yy,z)
  grid(f,nf*18,20,m,abs(yb-ya)*9,7,flip=True)
CUR=mat('linen','#fff8ea',.95);curtain(y0-.36,y0-.02,CUR,True);curtain(y1+.02,y1+.36,CUR)
spot('curtain','ragdoll',[WX-.13,y0-.19,.01],-90,'sit',[1.9,-1.25],s=.95,tailout=1)
# window bench
box((.42,y1-y0,.38),(WX-.23,ym,.21),CREAM,bev=.01);
for k in range(3): box((.02,.44,.26),(WX-.445,y0+.27+k*.51,.21),CREAM,bev=.01)
cushion((.44,y1-y0+.02,.09),(WX-.235,ym,.445),mat('tartan',rough=.9),(0,0,0),.035,.012,.004,14,2.)
pillow(.38,.38,.15,(WX-.13,y0+.24,.66),mat('knit_cream',rough=.95),(82,8,96),2.5,1);pillow(.32,.32,.13,(WX-.2,y0+.42,.63),mat('knit_red',rough=.95),(78,-12,82),2.5,2)
def pinecone(x,y,z,s,rot):
  o0=len(BAKE);m=mat('wood_dark','#c9a78a',.8);n=46
  for i in range(n):
    t=i/n;a=i*2.399;r=(.030*math.sin(pi*min(1,.12+t*.9))**.7)*s;zz=t*.085*s
    def f(u,v): w=(1-abs(2*u-1)**2.2)**.5*.013*s;return Vector(((r*.3+v*(r*.9+.004))*1.,(u-.5)*2*.013*s*math.sin(pi*(.15+v*.75))**.6,v*.010*s-(2*u-1)**2*.003*s))
    o=grid(f,4,2,m,.3,.3);place(o,(0,0,zz),(0,-20-t*30,math.degrees(a)))
  o=ball(.016*s,(0,0,.04*s),m,(1,1,2.6),n=8)
  for o in BAKE[o0:]: place(o,(x,y,z),rot)
WICK=mat('linen','#a87842',.8)
def basket(x,y,z,r0,r1,h,m=WICK,handle=False):
  rows=int(h/.018);n=60
  def f(u,v):
    a=u*2*pi;r=r0+(r1-r0)*v;j=v*rows;return (x+math.cos(a)*(r+.004*math.sin(a*15+math.floor(j)*pi)*(1 if v<1 else 0)),y+math.sin(a)*(r+.004*math.sin(a*15+math.floor(j)*pi)),z+h*v)
  grid(f,n,rows,m,8,h*12,True);grid(lambda u,v:(x+math.cos(u*2*pi)*(r0+(r1-r0)*v-.008),y+math.sin(u*2*pi)*(r0+(r1-r0)*v-.008),z+h*v),32,2,m,8,2,True,flip=True)
  for i in range(rows): 
    v=(i+.5)/rows;r=r0+(r1-r0)*v+.003;tube([(x+math.cos(a)*(r+.003*math.sin(a*15+i*pi)),y+math.sin(a)*(r+.003*math.sin(a*15+i*pi)),z+h*v) for a in [k*2*pi/60 for k in range(61)]],.0085,m,5,4.,cap=False)
  tube([(x+math.cos(a)*r1,y+math.sin(a)*r1,z+h+.004*math.sin(a*30)) for a in [k*2*pi/60 for k in range(61)]],.013,m,8,6.,cap=False);lathe([(0,0),(r0,0)],(x,y,z+.006),m,24,6.)
  if handle:
    for sg in(1,-1): tube([(x+sg*r1,y-.07,z+h),(x+sg*(r1+.05),y-.05,z+h+.06),(x+sg*(r1+.05),y+.05,z+h+.06),(x+sg*r1,y+.07,z+h)],.009,m,8,6.,sub=5)
bx,by=WX-.24,.60
basket(bx,by,.49,.13,.18,.12)
for i in range(13): a=i*2.399;r=.05+.09*((i%5)/5);pinecone(bx+math.cos(a)*r*1.1,by+math.sin(a)*r*1.1,.545+.018*(i%3),random.uniform(1.0,1.3),(random.uniform(20,80),0,random.uniform(0,360)))
spot('pinecones','tortie',[bx,by,.545],-100,'curl',[1.8,.3],s=.8)
# ---------------------------------------------------------------- sofa (west)
SF=mat('sofa',rough=.92);sx,sy=-2.48,-.12;sl=2.05
cushion((.92,sl,.24),(sx,sy,.22),SF,(0,0,0),.05,.005,.004,12,2.2);
for dx in(-.36,.38):
  for dy in(-.9,.9): lathe([(0,0),(.02,0),(.03,.1),(0,.1)],(sx+dx,sy+dy,0),DK,12)
cushion((.27,sl,.56),(sx-.33,sy,.58),SF,(0,-7,0),.09,.012,.006,14,2.2,3)
for sg in(1,-1): cushion((.90,.21,.40),(sx,sy+sg*(sl/2-.02),.44),SF,(0,0,0),.09,.012,.005,12,2.2,4+sg)
for k in(0,1): cushion((.70,.80,.17),(sx+.10,sy-.41+k*.82,.42),SF,(0,0,0),.055,.022,.005,14,2.2,8+k);
LEO=mat('leopard',rough=.9)
pillow(.5,.5,.18,(sx-.13,sy-.66,.72),LEO,(76,0,96),2.1,3);pillow(.44,.44,.17,(sx+.05,sy-.40,.68),LEO,(70,14,80),2.1,4);pillow(.42,.42,.16,(sx+.12,sy-.78,.60),LEO,(52,-10,118),2.1,5);pillow(.42,.42,.15,(sx-.14,sy-.06,.71),mat('knit_plain','#2f5a44',.95),(76,6,88),2.4,6)
cushion((.62,.66,.05),(sx+.12,sy-.60,.525),LEO,(0,0,4),.025,.012,.014,16,2.1,77)
spot('leopard','bengal',[sx+.20,sy-.52,.545],66,'sphinx',[-1.55,-.95])
# cloth draping
def drape(size,center,h,m,colliders,rot=0,n=70,frames=70,s=1.,thick=.008,uvs=None,pins=None,flatuv=1.,damping=5):
  def f(u,v): return ((u-.5)*size[0],(v-.5)*size[1],0)
  o=grid(f,n,int(n*size[1]/size[0]),m,flatuv*size[0],flatuv*size[1]);place(o,(*center,h),(0,0,rot))
  for c in colliders:
    if not any(x.type=='COLLISION' for x in c.modifiers): x=c.modifiers.new('c','COLLISION');c.collision.thickness_outer=.016;c.collision.cloth_friction=30
  c=o.modifiers.new('cl','CLOTH');q=c.settings;q.quality=8;q.mass=.25;q.tension_stiffness=12;q.compression_stiffness=12;q.shear_stiffness=6;q.bending_stiffness=.35;q.air_damping=2;c.collision_settings.distance_min=.014;c.collision_settings.use_self_collision=False;c.point_cache.frame_end=frames
  for fr in range(1,frames+1): SC.frame_set(fr)
  dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(o.evaluated_get(dg));o.modifiers.clear();old=o.data;o.data=me
  so=o.modifiers.new('s','SMOOTH');so.iterations=2;so.factor=.4;t=o.modifiers.new('t','SOLIDIFY');t.thickness=thick;t.offset=1
  dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(o.evaluated_get(dg));o.modifiers.clear();o.data=me;me.shade_smooth()
  for x in colliders: x.modifiers.clear()
  SC.frame_set(1);return o
def colgroup(o0): 
  L=[o for o in BAKE[o0:] if len(o.data.polygons)<9000];ms=bpy.data.meshes.new('cg');bm=bmesh.new()
  for o in L: bm.from_mesh(o.data)
  bm.to_mesh(ms);bm.free();c=bpy.data.objects.new('cg',ms);COL.objects.link(c);return c
sofa=[o for o in BAKE if o.name.startswith('cushion') and abs(o.data.vertices[0].co.x-sx)<.8 and o.data.vertices[0].co.y>-1.4 and o.data.vertices[0].co.z<1 and o.data.vertices[0].co.y<1.2]
qg=bpy.data.meshes.new('q');bm=bmesh.new()
for o in sofa:bm.from_mesh(o.data)
bm.to_mesh(qg);bm.free();qc=bpy.data.objects.new('qc',qg);COL.objects.link(qc)
lump=ball(.13,(sx+.02,sy+.62,.55),SF,(1.5,1.1,.75));  # soft lump under the quilt
drape((1.5,1.05),(sx+.12,sy+.50),1.0,mat('quilt',rough=.95),[qc,lump],0,84,80,flatuv=.95);bpy.data.objects.remove(qc)
spot('quilt','calico',[sx+.17,sy+.36,.555],62,'curl',[-1.5,.75])
# floor lamp
lathe([(0,0),(.15,0),(.155,.015),(.03,.03),(.012,.05),(.011,1.42),(0,1.42)],(-2.72,1.28,0),BRASS,28);SHADE=mat('linen','#ffe2b0',.9,0,2.2)
def lamp(x,y,z,r0,r1,h,name): lathe([(r1,0),(r0,h),(r0-.004,h),(r1-.004,0)],(x,y,z),SHADE,32,2.);META.setdefault('lamps',[]).append([x,y,z+h*.45])
lamp(-2.72,1.28,1.36,.12,.2,.26,'l1')
# coffee table
TT=(-1.22,-.16)
box((.56,1.0,.04),(*TT,.40),MD,bev=.012,la=1);box((.46,.9,.02),(*TT,.14),MD,bev=.006,la=1)
for dx in(-.24,.24):
  for dy in(-.45,.45): box((.045,.045,.39),(TT[0]+dx,TT[1]+dy,.195),MD,bev=.008,la=2)
def mug(x,y,z,c,a,group=None):
  m=mat('',c,.25);lathe([(0,0),(.034,0),(.038,.006),(.04,.088),(.0385,.092),(.036,.088),(.035,.012),(0,.01)],(x,y,z),m,26,group=group);tube([(x+math.cos(a)*.037,y+math.sin(a)*.037,z+.072),(x+math.cos(a)*.066,y+math.sin(a)*.066,z+.066),(x+math.cos(a)*.064,y+math.sin(a)*.064,z+.03),(x+math.cos(a)*.036,y+math.sin(a)*.036,z+.02)],.006,m,8,sub=5,group=group);lathe([(0,.074),(.0365,.074)],(x,y,z),mat('','#3b1d10',.3),20,group=group)
  return
mug(TT[0]-.1,TT[1]+.3,.42,'#a3201f',2.);mug(TT[0]+.12,TT[1]+.18,.42,'#e9dfc9',-.6)
for i in range(5): cushion((.018,.018,.013),(TT[0]-.1+random.uniform(-.018,.018),TT[1]+.3+random.uniform(-.018,.018),.502),CAN,(0,0,i*30),.006,.001,0,3)
PL=mat('','#f3ecdf',.25);lathe([(0,0),(.07,0),(.12,.014),(.122,.017),(.07,.006),(0,.006)],(TT[0]+.02,TT[1]-.08,.42),PL,36)
GB=mat('bread','#b87038',.85);ICE=mat('','#fbf6ea',.5)
def ginger(x,y,z,yaw,tilt=0,s=1.):
  o0=len(BAKE)
  for r,l,sc in((.017,(0,.034,0),(1,1,.35)),(.016,(0,.006,0),(1.05,1.35,.36)),(.0095,(.021,.012,0),(1.6,.9,.6)),(.0095,(-.021,.012,0),(1.6,.9,.6)),(.0105,(.010,-.022,0),(.9,1.7,.55)),(.0105,(-.010,-.022,0),(.9,1.7,.55))): ball(r,l,GB,sc,(0,0,0),12,6.)
  for p in((-.006,.038),(.006,.038),(0,.012),(0,.002)): ball(.0022,(*p,.006),ICE,n=6)
  tube([(-.007,.031,.0062),(0,.0285,.0065),(.007,.031,.0062)],.0011,ICE,5,sub=3)
  for o in BAKE[o0:]: place(o,(x,y,z),(tilt,0,yaw),(s,s,s))
for i in range(7): a=i*2*pi/5;R_=.062 if i<5 else .022;ginger(TT[0]+.02+math.cos(a)*R_,TT[1]-.08+math.sin(a)*R_,.434+(0 if i<5 else .012*(i-4)),math.degrees(a)+90,0,1.)
candle(TT[0]-.08,TT[1]-.33,.42,.07,.035,False);lathe([(0,0),(.06,0),(.062,.006),(0,.006)],(TT[0]-.08,TT[1]-.33,.415),BRASS,24)
for i,(c,w,d,h) in enumerate([('#2d4a63',.17,.24,.03),('#7a2521',.16,.22,.025),('#d8c9a6',.14,.2,.022)]): box((w,d,h),(TT[0]+.0,TT[1]+.02*i,.165+[0,.028,.052][i]),mat('fabric',c,.75),(0,0,[4,-7,12][i]),.003,s=4)
# ---------------------------------------------------------------- toy corner (SW)
def teddy(x,y,z,s,yaw,c,c2,tilt=0,bow=None):
  o0=len(BAKE);m=mat('fabric',c,1.);m2=mat('fabric',c2,1.);B=lambda r,l,m=m,sc=(1,1,1),n=20:ball(r,l,m,sc,(0,0,0),n,14.,.05,x)
  B(.12,(0,0,.13),sc=(1,.88,1.08));B(.088,(0,-.095,.13),m2,(.85,.35,1));B(.098,(0,-.015,.315),sc=(1.08,.98,.95),n=24);B(.043,(0,-.1,.29),m2,(1.1,.8,.85))
  for sg in(1,-1):
    B(.036,(sg*.078,-.005,.392),sc=(1,.55,1));B(.024,(sg*.078,-.022,.39),m2,(1,.4,1));B(.047,(sg*.13,-.045,.185),sc=(.8,1.0,1.75));B(.055,(sg*.082,-.13,.05),sc=(.95,1.65,.9));B(.034,(sg*.084,-.216,.054),m2,(1,.3,1.05));B(.010,(sg*.036,-.105,.332),BLK,n=10)
  B(.014,(0,-.133,.305),BLK,(1.3,.7,.9),10);tube([(0,-.135,.292),(0,-.134,.275),(.014,-.128,.268)],.002,BLK,5,sub=3)
  if bow: 
    for sg in(1,-1): B(.03,(sg*.032,-.09,.235),bow,(1.2,.5,.8),12)
    B(.012,(0,-.1,.235),bow,n=10)
  for o in BAKE[o0:]: place(o,(x,y,z),(tilt,0,yaw),(s,s,s))
teddy(-2.62,-1.98,0,1.75,132,'#a8784c','#e0c49a',-4,mat('','#a3201f',.5));teddy(-2.22,-2.22,0,1.05,160,'#c4a071','#ecd9b6',-4,mat('','#2f5a44',.5));teddy(-2.72,-1.52,0,.95,108,'#c9a878','#efdfc0',-5);teddy(-1.90,-1.98,0,.8,150,'#8a5a38','#d2ae80',-4,mat('','#c9a24a',.5))
teddy(-2.35,-1.66,0,.72,128,'#d3b385','#f1e2c4',-4)
spot('teddies','fold',[-2.13,-1.79,0],134,'sit',[-1.4,-1.25],s=.92)
# ---------------------------------------------------------------- bookshelf (south-west)
hx,hy=-1.42,-2.33;hw,hd,hh=.86,.3,1.95
for sg in(1,-1): box((.028,hd,hh),(hx+sg*(hw/2-.014),hy,hh/2),DK,la=2)
box((hw,.014,hh),(hx,hy-hd/2+.007,hh/2),DK,la=2);SH=[.08,.50,.90,1.30,1.66];
for z in SH+[hh-.014]: box((hw-.02,hd,.026),(hx,hy,z),DK)
pal=['#7a2521','#23483a','#1f3550','#c9ad74','#5a3a22','#8c8371','#31302f','#a3552a','#e3d8c0','#4a2438'];rb=random.Random(5)
def books(x0,x1,z,cols,hr=(.2,.29)):
  x=x0
  while True:
    w=rb.uniform(.018,.045)
    if x+w>x1:break
    h=rb.uniform(*hr);d=rb.uniform(.17,.22);c=rb.choice(cols);box((w-.0015,d,h),(x+w/2,hy+.02+(.22-d)/2*0,z+.013+h/2),mat('fabric',c,.6),(0,rb.uniform(-1.5,1.5),0),.004,s=5,seg=1)
    if rb.random()<.6:
      for q in(.18,.8): box((w,.002,.006),(x+w/2,hy+.02+d/2+.0008,z+.013+h*q),GOLD,bev=0)
    x+=w
L,R_=hx-hw/2+.035,hx+hw/2-.035
books(L,hx+.12,SH[0],pal,(.24,.36));books(L,R_,SH[1],pal);bw=['#0f0e0f','#f1ece4','#171515','#e9e2d6','#0f0e0f','#f6f1e8','#222'+'020'];books(L,L+.16,SH[2],bw,(.24,.33));books(R_-.13,R_,SH[2],bw,(.24,.33));books(L+.3,R_,SH[3],pal,(.18,.27));books(L,L+.35,SH[4],pal,(.16,.22))
spot('bookshelf','tuxedo',[hx+.02,hy+.03,SH[2]+.014],180,'loaf',[-1.3,-1.5],s=.9)
# globe / radio / frames on shelves
RD=(hx+.27,hy+.02,SH[0]+.013);box((.24,.16,.2),(RD[0],RD[1],RD[2]+.1),MD,bev=.03);box((.15,.005,.12),(RD[0]-.03,RD[1]+.081,RD[2]+.11),mat('linen','#c9a870',.9),bev=.002,s=5)
for dz in(.07,.14): lathe([(0,0),(.016,0),(.015,.012),(0,.013)],(RD[0]+.085,RD[1]+.08,RD[2]+dz),BRASS,16,rot=(-90,0,0))
lathe([(0,0),(.05,0),(.045,.012),(.008,.02),(.008,.05),(0,.05)],(L+.14,hy+.02,SH[3]+.013),BRASS,20);ball(.075,(L+.14,hy+.02,SH[3]+.14),mat('plaster','#5d8f9a',.35),n=24)
box((.2,.016,.16),(hx+.22,hy+.03,SH[4]+.095),BRASS,(8,0,6),.006);box((.17,.006,.13),(hx+.22,hy+.038,SH[4]+.095),mat('plaster','#c9b08a',.5),(8,0,6),0)
for i in range(3): lathe([(0,0),(.05-.012*i,0),(.0,.11-.02*i)],(hx-.25+i*.2,hy,hh+.0),mat('knit_plain','#2f5a44',.9),14,6.)
# ---------------------------------------------------------------- laundry + trash (south)
CANV=mat('canvas',rough=.95);lx,ly=-.58,-2.08
def bag(x,y,r,h,m,seed):
  def f(u,v):
    a=u*2*pi;t=v;rr=r*(.84+.24*math.sin(min(1,t*1.15)*pi*.75)-.08*t);w=nz((math.cos(a),math.sin(a),t*1.8),2.2,seed)*.05+math.sin(a*13+seed+3*nz((math.cos(a),math.sin(a),t),1.5,seed))*.008*(.3+t);zz=h*t+.03*math.sin(a*2+seed)*t+nz((math.cos(a),math.sin(a),0),1.4,seed)*.05*t
    return (x+math.cos(a)*(rr+w),y+math.sin(a)*(rr+w),zz)
  grid(f,80,30,m,2.4,1.2,True);grid(lambda u,v:Vector(f(u,1-v*.5))*1.+Vector(((x-f(u,1-v*.5)[0])*.05,(y-f(u,1-v*.5)[1])*.05,.0)),80,12,m,2.4,.6,True)
  tube([Vector(f(k/60,1.))+Vector((0,0,.004)) for k in range(61)],.014,m,8,4.,cap=False)
  return f
bag(lx,ly,.235,.42,CANV,3)
def towel(p,size,m,seed,rot):   # crumpled cloth lump
  o0=len(BAKE);o=grid(lambda u,v:((u-.5)*size[0],(v-.5)*size[1],size[2]*(math.exp(-((u-.5)**2+(v-.5)**2)*7)+.5*nz((u,v,0),5,seed)+.28*nz((u,v,0),11,seed))),36,36,m,size[0]*3,size[1]*3);place(o,p,rot)
TW=[mat('knit_plain',c,.98) for c in('#e8d8bb','#4a3226','#d9c09a','#efe6d6','#7a5a46')]
for i,(dx,dy,z,c,sz,r) in enumerate([(-.1,-.06,.30,0,(.3,.3,.16),20),(.11,-.08,.31,1,(.26,.28,.15),70),(-.02,.12,.28,2,(.3,.24,.15),130),(.13,.09,.27,3,(.24,.24,.13),10),(-.13,.08,.28,1,(.2,.22,.13),40)]): towel((lx+dx*.85,ly+dy*.85,z),(sz[0]*.8,sz[1]*.8,sz[2]),TW[c],i*3+1,(0,0,r))
grid(lambda u,v:(lx-.09+u*.17+.01*math.sin(v*9),ly+.225+.02*math.sin(v*6+u*5)+.02*u,.44-(max(0,v-.18))*.36-(0 if v>.18 else (.18-v)*.1)),10,16,TW[4],.5,1.);
spot('laundry','siamese',[lx,ly+.01,.235],176,'sit',[-.5,-1.35],s=.94)
# plastic laundry basket beside, with towels
# trash can
ZN=mat('','#8f959b',.38,.9);tx,ty=.12,-2.14
def canp(v,a): r=.165+.03*v;return r+.0045*math.sin(a*18)*(1 if .1<v<.88 else 0)
grid(lambda u,v:(tx+math.cos(u*2*pi)*canp(v,u*2*pi),ty+math.sin(u*2*pi)*canp(v,u*2*pi),.02+v*.42),108,14,ZN,1,1,True);grid(lambda u,v:(tx+math.cos(u*2*pi)*(canp(v,u*2*pi)-.005),ty+math.sin(u*2*pi)*(canp(v,u*2*pi)-.005),.03+v*.41),108,6,ZN,1,1,True,flip=True);lathe([(0,.03),(.16,.03)],(tx,ty,0),ZN,30)
tube([(tx+math.cos(a)*.197,ty+math.sin(a)*.197,.44) for a in [k*2*pi/48 for k in range(49)]],.007,ZN,8,cap=False)
for sg in(1,-1): tube([(tx+sg*.186,ty-.05,.34),(tx+sg*.23,ty-.05,.31),(tx+sg*.23,ty+.05,.31),(tx+sg*.186,ty+.05,.34)],.006,ZN,8,sub=4)
for i in range(16):
  a=i*2.399;r=.12*math.sqrt((i+.5)/16)+.03;ball(random.uniform(.035,.052),(tx+math.cos(a)*r,ty+math.sin(a)*r,.33+random.uniform(-.02,.03)),mat('plaster',random.choice(['#ffffff','#9aa3ab','#6f7a84','#d9dde0']),.8),(1,.9,.85),(i*30,i*50,0),12,3.,.9,i)
ball(.045,(tx+.42,ty+.13,.036),mat('plaster','#ffffff',.8),(1,.9,.8),(20,40,0),12,3.,.9,33);ball(.04,(tx+.33,ty+.33,.033),mat('wrap_stripe','#ffffff',.6),(1,.9,.85),(60,10,0),12,6.,.9,34)
spot('trash','blue',[tx,ty,.13],180,'sit',[.1,-1.35],lid='dyn_trashlid',s=.92)
lathe([(.205,-.022),(.208,-.02),(.208,0),(.17,.03),(.08,.052),(0,.056)],(0,0,0),ZN,40,group='dyn_trashlid');lathe([(0,.05),(.08,.046),(.17,.024),(.205,-.022)],(0,0,0),ZN,40,group='dyn_trashlid');tube([(-.05,0,.05),(-.045,0,.085),(.045,0,.085),(.05,0,.05)],.007,ZN,8,sub=4,group='dyn_trashlid')
# ---------------------------------------------------------------- coats, boots, door (south)
kx=.82
box((.66,.022,.1),(kx,-2.485,1.62),DK,bev=.008)
for dx in(-.24,0,.24): tube([(kx+dx,-2.47,1.62),(kx+dx,-2.41,1.60),(kx+dx,-2.40,1.65)],.007,BRASS,8,sub=4);
def coat(x,c,w,h,seed,tex='fabric',s=5):
  m=mat(tex,c,.95)
  def f(u,v):
    a=u*2*pi;t=v;ww=w*(.32+.68*min(1,(t*3.2))**.6)*(1+.18*t)*.5;dd=.065*(.5+.5*min(1,t*4))+.02*t;fold=.013*math.sin(a*8+seed+t*2)*t
    return (x+math.cos(a)*(ww+fold),-2.395+math.sin(a)*(dd+fold)-.0,1.63-h*t+.015*math.cos(a*2)*(1-t))
  grid(f,64,24,m,w*2.2*s/3,h*s/3,True,flip=True)
  for sg in(1,-1): tube([(x+sg*w*.42,-2.385,1.54),(x+sg*w*.60,-2.375,1.35),(x+sg*w*.62,-2.36,1.10),(x+sg*w*.60,-2.35,.95)],lambda t:.046-.008*t,m,14,s/2,sub=5,flat=.85)
  for i in range(4): lathe([(0,.004),(.011,.003),(.012,0)],(x+.015,-2.395+.088+.02*(.3+i*.2),1.42-i*.15),DK,10,rot=(-90,0,0))
coat(kx-.24,'#7a5230',.30,.86,1);coat(kx+.22,'#31493f',.32,.92,4)
tube([(kx,-2.40,1.63),(kx-.03,-2.35,1.5),(kx-.02,-2.34,1.2),(kx-.035,-2.34,1.0)],lambda t:.045,mat('knit_red',rough=.95),12,3.,sub=6,flat=.35);tube([(kx,-2.40,1.63),(kx+.05,-2.36,1.5),(kx+.045,-2.35,1.25),(kx+.055,-2.35,1.12)],lambda t:.045,mat('knit_red',rough=.95),12,3.,sub=6,flat=.35)
def boot(x,y,s,m,h=.34,yaw=0,r=.078,cuff=None):
  o0=len(BAKE);sole=mat('','#1c1512',.8)
  tube([(0,-.0,h),(0,0,h-.02),(0,0,h*.6),(0,0,.12),(0,.02,.065),(0,.10,.05),(0,.175,.045)],lambda t:(r if t<.35 else r*.86+.0*t) if t<.9 else r*.62,m,22,4.,sub=5,cap=False,flat=1.);ball(r*.80,(0,.165,.045),m,(.85,.9,.62),n=16,s=4);cushion((r*1.75,.32,.028),(0,.075,.014),sole,(0,0,0),.012,.0,0,6)
  tube([(0,0,h+.02),(0,0,h-.05)],r+.012,cuff or FLEECE,22,5.,cap=False);lathe([(0,h-.09),(r,h-.09)],(0,0,0),sole,16)
  for o in BAKE[o0:]: place(o,(x,y,0),(0,0,yaw),(s,s,s))
SU=mat('fabric','#a8794c',.95);boot(kx-.28,-2.28,1.12,SU,.30,8,.092);boot(kx-.06,-2.26,1.12,SU,.30,-14,.092);boot(kx+.22,-2.28,.9,mat('fabric','#3a2a22',.7),.3,4,cuff=mat('knit_grey',rough=.95));boot(kx+.38,-2.26,.9,mat('fabric','#3a2a22',.7),.3,-8,cuff=mat('knit_grey',rough=.95))
spot('boot','munchkin',[kx-.28,-2.275,.105],182,'beg',[.75,-1.5],s=.68,tail='hide')
# door with wreath
dx0=1.765;box((.80,.045,2.08),(dx0,-2.485,1.04),mat('','#6e1f1c',.5),bev=.006)
for sg in(1,-1): box((.085,.06,2.1),(dx0+sg*.44,-2.48,1.05),CREAM,bev=.012,la=2)
box((.97,.065,.1),(dx0,-2.48,2.11),CREAM,bev=.012)
for (z,h) in((1.5,.72),(.55,.72)):
  for sg in(1,-1): box((.27,.02,h),(dx0+sg*.175,-2.462,z),mat('','#6e1f1c',.5),bev=.012);box((.21,.03,h-.07),(dx0+sg*.175,-2.462,z),mat('','#7a2521',.5),bev=.014)
ball(.028,(dx0-.33,-2.42,1.0),BRASS);cushion((.75,.42,.02),(dx0,-2.2,.012),mat('canvas','#b8925a',.98),(0,0,0),.008,.0,.003,10,3.)
for i in range(46):
  a=i/46*2*pi;branch(Vector((dx0+math.cos(a)*.17,-2.43+random.uniform(0,.03),1.55+math.sin(a)*.17)),0,0,.001,.001,'_tmp') if 0 else None
def garl(p,yawd,L,w,g='fx_garland',shade=1.):   # sprig aimed along a direction
  d=Vector(yawd).normalized();branch(Vector(p),math.atan2(d.y,d.x),math.asin(max(-1,min(1,d.z))),L,w,g,.12,3,random.uniform(-1.5,1.5),shade)
for i in range(54):
  a=i/54*2*pi+random.uniform(-.05,.05);t=a+pi/2;garl((dx0+math.cos(a)*.165,-2.435+random.uniform(0,.03),1.5+math.sin(a)*.165),(math.cos(t)+math.cos(a)*random.uniform(-.5,.8),random.uniform(-.05,.5),math.sin(t)+math.sin(a)*random.uniform(-.5,.8)),.15,.10)
for i in range(9): a=i/9*2*pi;META['balls'].append([dx0+math.cos(a)*.17,-2.385,1.5+math.sin(a)*.17,.016,0 if i%2 else 1])
for i in range(120):
  t=i/119;x=-.98+t*1.96;sag=.0;garl((x,1.99+random.uniform(-.03,.02),1.262+random.uniform(0,.012)),(random.choice((1,-1)),random.uniform(-.9,.35),random.uniform(-.28,.42)),random.uniform(.11,.17),.085) if not(.24<x<.84 and i%2) else None
  if i%4==1: META['bulbs'].append([x,1.94+random.uniform(-.02,.02),1.285+random.uniform(-.03,.02),1])
  if i%9==4 and not .2<x<.86: META['balls'].append([x,1.95,1.275,.02,i%6])
# ---------------------------------------------------------------- sideboard (south-east)
qx,qy=2.72,-1.72;ql=1.22
box((.48,ql,.06),(qx,qy,.86),MD,bev=.014,la=1);box((.44,ql-.05,.68),(qx,qy,.49),MD,bev=.006,la=1)
for dx in(-.18,.18):
  for dy in(-.54,.54): lathe([(0,0),(.018,0),(.028,.15),(0,.15)],(qx+dx,qy+dy,0),DK,12)
for k in(-1,0,1):
  box((.02,.37,.17),(qx-.222,qy+k*.385,.72),MD,bev=.008,la=1);ball(.013,(qx-.242,qy+k*.385,.72),BRASS,n=10);box((.02,.37,.41),(qx-.222,qy+k*.385,.40),MD,bev=.008,la=2);ball(.013,(qx-.242,qy+k*.385+.14,.42),BRASS,n=10)
ZT=.89;box((.3,ql+.02,.004),(qx,qy,ZT+.001),mat('linen','#ffffff',.95),bev=.001,s=3)
# bread basket: loaves
BD=mat('bread',rough=.75);RYE=mat('bread','#a8744a',.85)
bbx,bby=qx+.0,qy+.36
def loaf(x,y,z,L,w,h,yaw,m,score=3,seed=0):
  o0=len(BAKE);cushion((w,L,h),(0,0,h/2),m,(0,0,0),min(w,h)*.42,.006,.002,12,3.,seed)
  for k in range(score): t=(k+1)/(score+1)-.5;ball(.012,(0,t*L*.85,h+.004),mat('bread','#ffe2b5',.9),(3.0*w/.12,.8,.45),(0,0,28),12,6.)
  for o in BAKE[o0:]: place(o,(x,y,z),(0,0,yaw))
box((.40,.60,.02),(bbx,bby,ZT+.012),LT,bev=.006,la=1)
for sg in(1,-1): box((.014,.60,.09),(bbx+sg*.195,bby,ZT+.05),LT,bev=.004,la=1);box((.40,.014,.09),(bbx,bby+sg*.295,ZT+.05),LT,bev=.004)
loaf(bbx+.09,bby+.13,ZT+.025,.27,.13,.115,6,BD,3,1);loaf(bbx+.10,bby-.16,ZT+.025,.26,.13,.12,-8,BD,3,2);loaf(bbx-.11,bby+.2,ZT+.025,.17,.12,.09,82,RYE,2,3);loaf(bbx+.10,bby+.0,ZT+.125,.25,.12,.10,88,BD,3,7)
tube([(bbx-.05,bby-.27,ZT+.05),(bbx+.17,bby+.0,ZT+.17),(bbx+.16,bby+.26,ZT+.2)],lambda t:.032*math.sin(pi*(.08+.84*t))**.4,BD,14,4.,sub=6)
spot('bread','orange',[bbx-.075,bby-.05,ZT+.03],-62,'loaf',[1.75,-1.25],s=.72)
# turkey platter: roast... or is it
PX,PY=qx-.02,qy-.18
lathe([(0,0),(.13,0),(.2,.018),(.215,.024),(.213,.028),(.13,.01),(0,.01)],(0,0,0),SIL,48);place(BAKE[-1],(PX,PY,ZT+.004),(0,0,0),(1.,1.25,1))
HERB=mat('','#3f5f2c',.8);OR=mat('','#d9822b',.45);CR=mat('','#9c1420',.25);PO=mat('bread','#ffd48a',.7)
for i in range(26):
  a=i/26*2*pi+random.uniform(-.08,.08);px,py=PX+math.cos(a)*.165,PY+math.sin(a)*.21;k=i%4
  if k==0: lathe([(0,.012),(.026,.012),(.028,.006),(.026,0),(0,0)],(px,py,ZT+.022),OR,18,rot=(random.uniform(-25,25),random.uniform(-25,25),0))
  elif k==1: ball(.027,(px,py,ZT+.038),PO,(1,1.3,.85),(0,0,i*40),12,5.,.15,i)
  else:
    for q in range(9): d=Vector((random.uniform(-1,1),random.uniform(-1,1),random.uniform(.1,.8))).normalized();tube([(px,py,ZT+.02),tuple(Vector((px,py,ZT+.02))+d*.045)],.0045,HERB,5)
    ball(.009,(px+.01,py,ZT+.042),CR,n=10);ball(.009,(px-.012,py+.01,ZT+.038),CR,n=10)
spot('turkey','sphynx',[PX,PY+.02,ZT+.012],-52,'loaf',[1.7,-1.6],s=.76)
# lamp, gingerbread house, bottle, glasses
lathe([(0,0),(.06,0),(.065,.02),(.03,.05),(.05,.12),(.055,.17),(.02,.22),(.012,.26),(0,.26)],(qx+.12,qy-.5,ZT),mat('','#2f5a50',.2),30);lamp(qx+.12,qy-.5,ZT+.25,.08,.14,.18,'l2')
lathe([(0,0),(.037,0),(.038,.19),(.03,.225),(.013,.255),(.013,.30),(0,.30)],(qx+.17,qy+.02,ZT),mat('','#1d3a24',.12),24)
for dy in(-.42,-.50): lathe([(0,0),(.03,0),(.004,.006),(.004,.07),(.018,.09),(.024,.15),(.022,.18),(.021,.18),(.022,.15),(0,.095)],(qx-.12,qy+dy+.0,ZT),mat('','#e9e2cf',.08,.2),18)
# wall art, mirror, balloons, bunting
def frame(x,y,z,w,h,ax,m,art):   # ax: normal axis sign on wall
  rot={'w':(0,0,90),'s':(0,0,180),'n':(0,0,0),'e':(0,0,-90)}[ax];o0=len(BAKE);
  for sg in(1,-1): box((w+.05,.025,.035),(0,0,sg*h/2),m,bev=.008);box((.035,.025,h+.05),(sg*w/2,0,0),m,bev=.008)
  box((w,.008,h),(0,.006,0),art,bev=0,s=1/w)
  for o in BAKE[o0:]: place(o,(x,y,z),rot)
box((.5,.02,.5),(-1.32,2.488,1.75),mat('plaster','#d8c9a8',.6),bev=.004);frame(-1.32,2.475,1.75,.46,.46,'n',BRASS,mat('plaster','#8fa79a',.6))
frame(-2.985,-1.55,1.55,.4,.52,'w',DK,mat('plaster','#c98f6a',.6));frame(-2.985,-2.05,1.62,.3,.38,'w',BRASS,mat('wrap_kraft',rough=.6))
FO=mat('','#d9a441',.2,1)
for i,ch_ in enumerate('2027'):
  cu=bpy.data.curves.new('t','FONT');cu.body=ch_;cu.size=.5;cu.extrude=.022;cu.bevel_depth=.026;cu.bevel_resolution=4;cu.resolution_u=8;cu.align_x='CENTER';cu.offset=-.006;t=bpy.data.objects.new('t',cu);COL.objects.link(t);dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(t.evaluated_get(dg));bpy.data.objects.remove(t);me.materials.clear();
  for u in list(me.uv_layers): me.uv_layers.remove(u)
  me.uv_layers.new(name='uv0');o=finish(me,'num',FO,True,None);me.set_sharp_from_angle(angle=rad(60));place(o,(-2.93,-.12+(-.62+i*.40)*1.,1.42+[0,.05,.02,.06][i]),(90,0,90))
FL=[mat('fabric','#b3221c',.95),mat('fabric','#e9dfc9',.95),mat('fabric','#2a5a43',.95),mat('fabric','#cf9c46',.95)]
txt='HAPPY NEW YEAR';n=len(txt)
for i,c in enumerate(txt):
  t=(i+.5)/n;x=-.72+t*1.44;z=2.38-.20*(1-(2*t-1)**2);sl_=.20*(2*t-1)*2/1.44*-1*-1
  if c==' ':continue
  w=.088;grid(lambda u,v,x=x,z=z:(x+(u-.5)*w*(1-v*.0),2.172-.004*math.sin(u*5+x*9)-.006*v,z+(u-.5)*w*sl_-(v*.125)+(.03*(1-abs(2*u-1)) if v>.99 else 0)),4,3,FL[i%4],.4,.5,flip=True)
  cu=bpy.data.curves.new('t','FONT');cu.body=c;cu.size=.085;cu.extrude=.001;cu.align_x='CENTER';cu.align_y='CENTER';to=bpy.data.objects.new('t',cu);COL.objects.link(to);dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(to.evaluated_get(dg));bpy.data.objects.remove(to);me.materials.clear()
  for u in list(me.uv_layers): me.uv_layers.remove(u)
  me.uv_layers.new(name='uv0');place(finish(me,'ltr',mat('','#fff8e8' if i%4!=1 else '#8f1f1a',.8),False,None),(x,2.158,z-.055),(90,0,0))
tube([(-.76+1.52*t,2.17,2.385-.2*(1-(2*t-1)**2)) for t in [k/24 for k in range(25)]],.003,FLEECE,5)
# fairy lights swagged round the ceiling
def swag(a,b,n,z=H-.12,sag=.16,k=9):
  a=Vector((*a,z));b=Vector((*b,z));P=[]
  for s in range(n):
    for i in range(k+(s==n-1)):
      t=i/k;p=a.lerp(b,(s+t)/n);p.z-=sag*4*t*(1-t);P.append(p);
      if 0<i<k: META['bulbs'].append([*[round(x,3) for x in p],2])
  tube(P,.0022,mat('','#1f2a20',.8),4)
swag((-2.93,2.4),(-2.93,-2.4),5);swag((-2.9,-2.43),(2.9,-2.43),6);swag((2.93,-2.4),(2.93,2.4),5);swag((-2.9,2.43),(-.8,2.43),2)
# rug + slippers + scattered
box((2.6,1.9,.012),(.12,-.05,.007),mat('rug',rough=.98),bev=.004,s=1)
for l in BAKE[-1].data.loops: c=BAKE[-1].data.vertices[l.vertex_index].co;BAKE[-1].data.uv_layers['uv0'].data[l.index].uv=((c.x-.12)/2.6+.5,(c.y+.05)/1.9+.5)
FR=mat('linen','#efe2c6',.98)
for sg in(1,-1):
  for i in range(64): y=-.05-.93+i*1.86/63;x=.12+sg*1.3;tube([(x,y,.009),(x+sg*.025,y+random.uniform(-.006,.006),.007),(x+sg*.055,y+random.uniform(-.012,.012),.004)],.0035,FR,4)
# armchair w/ grey knit blanket hiding a cat-shaped lump
AX,AY,AW=1.62,-.62,62   # yaw: seat faces this way
o0=len(BAKE);AC=mat('fabric','#7e8790',.95)
cushion((.72,.66,.22),(0,0,.25),AC,(0,0,0),.06,.006,.004,12,5.);cushion((.72,.2,.62),(0,-.29,.60),AC,(-9,0,0),.09,.015,.005,12,5.,2)
for sg in(1,-1): cushion((.17,.68,.34),(sg*.34,0,.44),AC,(0,0,0),.08,.01,.004,12,5.,5)
cushion((.5,.54,.15),(0,.06,.43),AC,(0,0,0),.05,.025,.004,12,5.,6)
for dx in(-.28,.28):
  for dy in(-.25,.25): lathe([(0,0),(.018,0),(.026,.15),(0,.15)],(dx,dy,0),DK,10)
for o in BAKE[o0:]: place(o,(AX,AY,0),(0,0,AW))
arm=colgroup(o0);k1=ball(.15,(0,0,0),AC,(1.05,1.25,.62));place(k1,(AX-.06,AY+.03,.60),(0,0,AW));BAKE.remove(k1)
drape((1.02,1.15),(AX-.08,AY+.05),1.05,mat('knit_grey',rough=.97),[arm,k1],AW,80,80,flatuv=1.8,thick=.012);bpy.data.objects.remove(arm);bpy.data.objects.remove(k1)
spot('blanket','british',[AX-.12,AY+.10,.655],-118+0,'loaf',[.75,-.35],s=.9)
# --- dynamic props: cardboard box, yarn ball, santa hat, player legs
CB=mat('cardboard',rough=.9);bw_,bd_,bh_=.44,.40,.33
for sg in(1,-1):
  box((bw_,.006,bh_),(0,sg*bd_/2,bh_/2),CB,bev=.001,s=1.5,group='dyn_box')
  # side with a hand hole (built from strips)
  for (yy,zz,l,h) in((0,bh_*.86,bd_,bh_*.28),(0,bh_*.27,bd_,bh_*.54)): box((.006,l,h),(sg*bw_/2,yy,zz),CB,bev=.001,s=1.5,group='dyn_box')
  for s2 in(1,-1): box((.006,(bd_-.12)/2,bh_*.18),(sg*bw_/2,s2*(bd_/2-(bd_-.12)/4),bh_*.63),CB,bev=0,s=1.5,group='dyn_box')
box((bw_,bd_,.006),(0,0,bh_),CB,bev=.001,s=1.5,group='dyn_box');box((bw_+.002,.055,.002),(0,0,bh_+.004),mat('','#c9a46a',.35),bev=0,group='dyn_box')
HAT=mat('knit_red','#ff6a60',.95)
tube([(0,0,0),(0,0,.02),(0,-.002,.05),(.004,-.012,.085),(.022,-.03,.112),(.05,-.045,.108),(.07,-.05,.085)],lambda t:.047*(1-t)**.75+.006,HAT,18,6.,sub=4,group='dyn_hat',cap=False);tube([(math.cos(a)*.046,math.sin(a)*.046,.004) for a in [k*2*pi/28 for k in range(29)]],.0135,FLEECE,10,8.,group='dyn_hat',cap=False);ball(.017,(.073,-.05,.075),FLEECE,n=14,s=10,group='dyn_hat')
PJ=mat('tartan','#ffffff',.95)
for sg in(1,-1):
  g='dyn_leg'+('L' if sg>0 else 'R')
  tube([(0,0,.93),(0,0,.90),(0,-.012,.66),(0,-.02,.46),(0,.0,.26),(0,.004,.10),(0,.004,.075)],lambda t:(.088-.026*t)*(1+.012*math.sin(t*31))*(1.12 if t>.93 else 1),PJ,28,3.,sub=6,group=g)
  o=grid(lambda u,v:((lambda a,b:(Vector((math.cos(a)*math.cos(b)*.050*(1+.10*(math.sin(a)<0)),-.055+math.sin(a)*math.cos(b)*.128,.046+math.sin(b)*.046*(1.15 if math.sin(a)>0 else .85)))))(u*2*pi,(v-.5)*pi)),36,18,mat('knit_red','#ffffff',.97),3,1.5,True,group=g)
  tube([(0,.03,.05),(0,.012,.09),(0,.006,.14)],.058,FLEECE,24,5.,sub=4,group=g,cap=False)
YR=mat('knit_red','#ff5a52',.9);ry=random.Random(9)
ball(.040,(0,0,0),mat('knit_red','#b03a34',.95),n=24,s=10,group='dyn_yarn')
for i in range(26):
  ax=Vector((ry.gauss(0,1),ry.gauss(0,1),ry.gauss(0,1))).normalized();u=ax.orthogonal().normalized();w=ax.cross(u);of=ry.uniform(-.017,.017);r=math.sqrt(.0425**2-of*of);tube([ax*of+u*math.cos(a)*r+w*math.sin(a)*r for a in [k*2*pi/26 for k in range(27)]],.0033,YR,5,4.,group='dyn_yarn',cap=False)
print('objects',len(BAKE),'tris',sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in BAKE),{k:sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in v) for k,v in {**FX,**DYN}.items()},'mats',len(MATS))

# ================================================================ lights / view / bake / export
def light(kind,loc,col,e,size=.1,rot=(0,0,0),**k):
  l=bpy.data.lights.new('l',kind);l.color=lin(col);l.energy=e
  if kind=='AREA': l.shape='RECTANGLE';l.size=size;l.size_y=k.get('sy',size)
  else: l.shadow_soft_size=size
  o=bpy.data.objects.new('l',l);COL.objects.link(o);o.location=loc;o.rotation_euler=[rad(a) for a in rot];return o
def group(g):
  L=[]
  if g in('lamp','all'):
    L+=[light('POINT',(-2.72,1.28,1.45),'#ffc27a',62,.09),light('POINT',(qx+.12,qy-.5,ZT+.33),'#ffbd70',30,.06),light('AREA',(0,0,H-.17),'#ffd6a3',62,3.6,sy=2.6)]
    L+=[light('POINT',f,'#ff9a45',.8,.015) for f in META['flames']]
  if g in('fire','all'): L+=[light('POINT',(0,2.18,.36),'#ff7a2a',62,.10),light('AREA',(0,1.98,.36),'#ff8a3a',26,.6,(-90,0,180),sy=.45)]
  if g in('tree','all'):
    for i,(x,y,z,k) in enumerate(META['bulbs']):
      if k==0 and i%5==0: L.append(light('POINT',(x+(x-TX)*.1,y+(y-TY)*.1,z),'#ffc070',1.9,.03))
      if k==1 and i%2==0: L.append(light('POINT',(x,y-.03,z+.02),'#ffc070',.5,.02))
    
  if g in('night','all'): L+=[light('AREA',(WX+.35,ym,zm),'#8fb4ff',55,1.5,(0,90,0),sy=1.3)]
  return L
SC.render.engine='CYCLES'
try:
  pr=bpy.context.preferences.addons['cycles'].preferences;pr.compute_device_type='METAL';pr.get_devices()
  for d in pr.devices:d.use=True
  SC.cycles.device='GPU'
except Exception as e:print('cpu',e)
w=bpy.data.worlds.new('w');SC.world=w;w.use_nodes=True;bg=[n for n in w.node_tree.nodes if n.type=='BACKGROUND'];
if bg: bg[0].inputs[0].default_value=(0,0,0,1)
SC.cycles.max_bounces=8;SC.cycles.transparent_max_bounces=24;SC.cycles.sample_clamp_indirect=6
for v in DYN.values():
  for o in v:o.hide_render=True
def join(L,name):
  bpy.ops.object.select_all(action='DESELECT')
  for o in L:o.select_set(True)
  bpy.context.view_layer.objects.active=L[0]
  if len(L)>1: bpy.ops.object.join()
  L[0].name=name;L[0].data.name=name;return L[0]
if MODE=='view':
  group('all');SC.cycles.samples=48;SC.cycles.use_denoising=True;SC.render.resolution_x=1100;SC.render.resolution_y=620;SC.view_settings.view_transform='AgX';SC.view_settings.exposure=.3
  for b in META['balls']: ball(b[3],b[:3],[RED,GOLD,SIL,mat('','#1f5a40',.2),mat('','#e9dfc9',.3),mat('','#7a2536',.2)][b[4]],n=14)
  V={'n':((-.1,-1.9,1.5),(0,2.3,.9),22),'w':((1.9,.3,1.5),(-2.6,-.1,.7),22),'s':((-.2,1.7,1.5),(0,-2.4,.8),20),'e':((-1.6,.2,1.5),(2.7,0,.8),22),'ne':((.2,-.3,1.4),(2.1,1.7,.9),26),'se':((.9,-.4,1.5),(2.7,-1.75,.9),30),'nw':((-.8,.2,1.5),(-2.3,2.2,.9),24),'sw':((-.7,-.3,1.5),(-2.4,-2,.5),24)}
  cam=bpy.data.objects.new('c',bpy.data.cameras.new('c'));COL.objects.link(cam);SC.camera=cam
  for k in (argv[2].split(',') if len(argv)>2 else V):
    p,t,f=V[k];cam.location=p;cam.data.lens=f;cam.rotation_euler=(Vector(t)-Vector(p)).to_track_quat('-Z','Y').to_euler();SC.render.filepath=f'{argv[1]}/v_{k}.png';bpy.ops.render.render(write_still=True)
else:
  room=join(BAKE,'room');fxs=[join(v,k) for k,v in FX.items()];dy=[join(v,k) for k,v in DYN.items()]
  bpy.ops.object.select_all(action='DESELECT');room.select_set(True);bpy.context.view_layer.objects.active=room
  me=room.data;[me.uv_layers.remove(u) for u in list(me.uv_layers) if u.name!='uv0'];me.uv_layers.new(name='uv1');me.uv_layers.active=me.uv_layers['uv1'];bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT');bpy.ops.mesh.quads_convert_to_tris();bpy.ops.uv.smart_project(angle_limit=rad(66),island_margin=.0006,area_weight=0,scale_to_bounds=False);bpy.ops.uv.select_all(action='SELECT');bpy.ops.uv.pack_islands(rotate=True,rotate_method='CARDINAL',scale=True,margin_method='FRACTION',margin=.0005,shape_method='CONVEX');bpy.ops.object.mode_set(mode='OBJECT')
  A=ROOT+'/public/assets';print('unwrapped',flush=True)
  if MODE!='bake': bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/tools/room.blend')
  if MODE=='bake':
    import time
    for g in argv[1].split(','):
      sz=int(argv[2]);spp=int(argv[3]);t0=time.time();im=bpy.data.images.new('lm_'+g,sz,sz,float_buffer=True,alpha=False)
      for m in me.materials:
        nt=m.node_tree;n=nt.nodes.get('BK') or nt.nodes.new('ShaderNodeTexImage');n.name='BK';n.image=im;u=nt.nodes.get('BU') or nt.nodes.new('ShaderNodeUVMap');u.name='BU';u.uv_map='uv1';nt.links.new(u.outputs[0],n.inputs[0]);nt.nodes.active=n
        b=[x for x in nt.nodes if x.type=='BSDF_PRINCIPLED'][0];b.inputs['Metallic'].default_value=0;b.inputs['Emission Strength'].default_value=0
      L=group(g);SC.cycles.samples=spp;SC.cycles.use_denoising=False;SC.render.bake.use_pass_direct=True;SC.render.bake.use_pass_indirect=True;SC.render.bake.use_pass_color=False;SC.render.bake.margin=6
      bpy.ops.object.select_all(action='DESELECT');room.select_set(True);bpy.context.view_layer.objects.active=room
      bpy.ops.object.bake(type='DIFFUSE',use_clear=True);px=np.empty(sz*sz*4,np.float32);im.pixels.foreach_get(px);np.save(f'{ROOT}/tools/lm_{g}.npy',px.reshape(sz,sz,4)[...,:3].astype(np.float16));print(flush=True,*('baked',g,round(time.time()-t0),'s','p50/p99',np.percentile(px.reshape(-1,4)[:,:3],[50,99])))
      for l in L:bpy.data.objects.remove(l)
  json.dump(META,open(A+'/room.json','w'),default=lambda x:round(float(x),4))
  bpy.ops.object.select_all(action='DESELECT')
  for o in [room]+fxs+dy:o.hide_render=False;o.select_set(True)
  bpy.ops.export_scene.gltf(filepath=A+'/room.glb',use_selection=True,export_format='GLB',export_image_format='NONE',export_materials='EXPORT',export_animations=False,export_yup=True,export_normals=True,export_texcoords=True,export_vertex_color='ACTIVE',export_all_vertex_colors=True)
  print('exported',os.path.getsize(A+'/room.glb'))
