# blender -b tools/room.blend -P tools/bake.py -- lamp,fire,tree,night 4096 128   (uv1 always matches the exported room.glb)
import bpy,sys,json,time,re,os,numpy as np
from math import radians as rad
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
a=sys.argv[sys.argv.index('--')+1:];groups=a[0].split(',');sz=int(a[1]);spp=int(a[2])
META=json.load(open(ROOT+'/public/assets/room.json'));SC=bpy.context.scene;COL=SC.collection
def lin(c):
  c=c.lstrip('#');return [((int(c[i:i+2],16)/255+.055)/1.055)**2.4 if int(c[i:i+2],16)>10 else int(c[i:i+2],16)/3294 for i in(0,2,4)]
src=open(ROOT+'/tools/room.py').read()
exec(json.load(open(ROOT+'/tools/_const.json'))['c'])
exec(open(ROOT+'/tools/_lights.py').read())
pr=bpy.context.preferences.addons['cycles'].preferences;pr.compute_device_type='METAL';pr.get_devices()
for d in pr.devices:d.use=(d.type=='METAL')
SC.render.engine='CYCLES';SC.cycles.device='GPU';SC.cycles.samples=spp;SC.cycles.use_denoising=False
print([ (d.name,d.type,d.use) for d in pr.devices],flush=True)
room=bpy.data.objects['room'];me=room.data
LT={}
for g in groups:
  t0=time.time();im=bpy.data.images.new('lm_'+g,sz,sz,float_buffer=True,alpha=False)
  for m in me.materials:
    nt=m.node_tree;n=nt.nodes.get('BK') or nt.nodes.new('ShaderNodeTexImage');n.name='BK';n.image=im;u=nt.nodes.get('BU') or nt.nodes.new('ShaderNodeUVMap');u.name='BU';u.uv_map='uv1';nt.links.new(u.outputs[0],n.inputs[0]);nt.nodes.active=n
    b=[x for x in nt.nodes if x.type=='BSDF_PRINCIPLED'][0];b.inputs['Metallic'].default_value=0;b.inputs['Emission Strength'].default_value=0
  L=group(g);bpy.context.view_layer.update();LT[g]=[dict(k=l.data.type[0],p=l.location[:],e=l.data.energy,c=l.data.color[:],s=[l.data.size,l.data.size_y] if l.data.type=='AREA' else 0,m=[v for row in l.matrix_world.to_3x3() for v in row]) for l in L];b=SC.render.bake;b.use_pass_direct=True;b.use_pass_indirect=True;b.use_pass_color=False;b.margin=6
  bpy.ops.object.select_all(action='DESELECT');room.select_set(True);bpy.context.view_layer.objects.active=room
  bpy.ops.object.bake(type='DIFFUSE',use_clear=True)
  px=np.empty(sz*sz*4,np.float32);im.pixels.foreach_get(px);px=px.reshape(sz,sz,4)[...,:3];np.save(f'{ROOT}/tools/lm_{g}.npy',px.astype(np.float16))
  print('baked',g,round(time.time()-t0),'s',np.percentile(px,[50,99]),flush=True)
  for l in L:bpy.data.objects.remove(l)
if len(LT)==4: json.dump(LT,open(ROOT+'/public/assets/lights.json','w'))
