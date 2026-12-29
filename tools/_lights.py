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
