# Builds public/assets/cat.bin + cat.json from the rigged CC-BY scan ("cat" by toti.shroom).
import bpy,sys,json,os,numpy as np
from mathutils import Vector
src,out=sys.argv[-2:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
arm=[o for o in bpy.data.objects if o.type=='ARMATURE'][0]
ob=[o for o in bpy.data.objects if o.type=='MESH' and o.vertex_groups][0]
img=[i for i in bpy.data.images if i.size[0]>0][0]
bones=[(b.name,b.parent.name if b.parent else None,arm.matrix_world@b.head_local,arm.matrix_world@b.tail_local) for b in arm.data.bones]
arm.data.pose_position='REST'
bpy.context.view_layer.objects.active=ob;ob.select_set(True)
ob.shape_key_clear()
for m in list(ob.modifiers): ob.modifiers.remove(m)
# weld UV splits
import bmesh
bm=bmesh.new();bm.from_mesh(ob.data);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-5);bm.to_mesh(ob.data)
print('welded',len(bm.verts));bm.free()
mw=ob.matrix_world.copy()
g=ob.vertex_groups.new(name='_keep')
for v in ob.data.vertices:
  p=mw@v.co; w=.45
  if p.x>.36 and p.z>.1: w=.12           # face + ears keep detail
  if p.z<-.27: w=1                       # sole relief is never seen
  g.add([v.index],w,'REPLACE')
d=ob.modifiers.new('d','DECIMATE');d.ratio=.30;d.vertex_group='_keep';d.use_collapse_triangulate=True
bpy.ops.object.modifier_apply(modifier='d')
s=ob.modifiers.new('s','SMOOTH');s.factor=.3;s.iterations=1
bpy.ops.object.modifier_apply(modifier='s')
me=ob.data;print('verts',len(me.vertices),'tris',len(me.polygons))
S=.53; FL=min((mw@v.co).z for v in me.vertices)
conv=lambda p:(p.y*S,(p.z-FL)*S,p.x*S)
# --- new bone list with 12 segment tail
tb=[b for b in bones if b[0].startswith('tail')];keep=[b for b in bones if not b[0].startswith('tail')]
pts=[tb[0][2]]+[b[3] for b in tb]
# extend to the real tip
tip=max((mw@v.co for v in me.vertices if (mw@v.co).x<-.3),key=lambda p:p.z);pts.append(tip)
P=[np.array(p) for p in pts]
def cr(P,n):
  Q=[2*P[0]-P[1]]+P+[2*P[-1]-P[-2]];o=[]
  for i in range(1,len(Q)-2):
    for k in range(n):
      t=k/n;a,b,c,dd=Q[i-1:i+3];o.append(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-dd)*t*t+(3*b-a-3*c+dd)*t**3))
  o.append(P[-1]);return np.array(o)
C=cr(P,40);L=np.r_[0,np.cumsum(np.linalg.norm(np.diff(C,axis=0),axis=1))];N=12
def at(s): return np.array([np.interp(s,L,C[:,k]) for k in range(3)])
H=[at(L[-1]*i/N) for i in range(N+1)]
nb=[(n,p,conv(h)) for n,p,h,t in keep]
for i in range(N): nb.append((f'tail_{i+1:02d}','root' if i==0 else f'tail_{i:02d}',conv(Vector(H[i]))))
idx={n:i for i,(n,_,_) in enumerate(nb)}
W=np.zeros((len(me.vertices),len(nb)))
gn={g.index:g.name for g in ob.vertex_groups}
for v in me.vertices:
  tw=0
  for ge in v.groups:
    n=gn[ge.group]
    if n in idx and not n.startswith('tail'): W[v.index,idx[n]]+=ge.weight
    elif n.startswith('tail'): tw+=ge.weight
  p=np.array(mw@v.co)
  if tw>0:
    k=np.argmin(((C-p)**2).sum(1));u=L[k]/L[-1]*N-.5
    # tail region takes full tail weight past the base
    a=int(np.floor(u));f=u-a;f=f*f*(3-2*f)
    for q,w in ((a,1-f),(a+1,f)): W[v.index,idx[f'tail_{min(max(q,0),N-1)+1:02d}']]+=w*tw
# light smoothing of weights so deep folds stay soft (not head/ears)
adj=[[] for _ in me.vertices]
for e in me.edges: a,b=e.vertices;adj[a].append(b);adj[b].append(a)
W/=np.maximum(W.sum(1,keepdims=True),1e-9)
hd=W[:,idx['head']]+W[:,idx['ear_L']]+W[:,idx['ear_R']]
for _ in range(4):
  A=np.array([W[n].mean(0) if n else W[i] for i,n in enumerate(adj)]);m=(hd<.5)[:,None]*.5;W=W*(1-m)+A*m
J=np.argsort(-W,axis=1)[:,:4];w4=np.take_along_axis(W,J,1);w4/=w4.sum(1,keepdims=True)
# --- split by uv
uv=me.uv_layers.active.data;key={};V=[];I=[]
for poly in me.polygons:
  for li in poly.loop_indices:
    vi=me.loops[li].vertex_index;u=uv[li].uv;k=(vi,round(u.x,4),round(u.y,4))
    if k not in key: key[k]=len(V);V.append((vi,u.x,u.y))
    I.append(key[k])
vi=np.array([v[0] for v in V]);nm=np.array([ (mw.to_3x3()@v.normal).normalized()[:] for v in me.vertices])[:,[1,2,0]]
co=np.array([conv(mw@v.co) for v in me.vertices])
arrs=[('position',co[vi].astype('<f4'),3),('normal',nm[vi].astype('<f4'),3),('uv',np.array([[v[1],v[2]] for v in V],'<f4'),2),
('skinIndex',J[vi].astype('<u2'),4),('skinWeight',w4[vi].astype('<f4'),4),('index',np.array(I,'<u2'),1)]
off=0;meta={'attrs':{},'bones':[{'n':n,'p':p,'h':[round(x,5) for x in h]} for n,p,h in nb]}
with open(out+'/cat.bin','wb') as f:
  for n,a,k in arrs:
    b=a.tobytes();b+=b'\0'*(-len(b)%4);f.write(b);meta['attrs'][n]=dict(off=off,count=len(a),size=k,type=a.dtype.str);off+=len(b)
json.dump(meta,open(out+'/cat.json','w'))
img.scale(1024,1024);img.filepath_raw=out+'/cat_albedo.jpg';img.file_format='JPEG';img.save(quality=90)
print('out verts',len(V),'bytes',off,'bounds',co.min(0),co.max(0))
