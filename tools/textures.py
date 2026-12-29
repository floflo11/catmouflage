# Procedural tileable textures (colour + normal). run: blender -b -P tools/textures.py -- public/assets/tex
import bpy,sys,numpy as np
out=sys.argv[-1];N=1024;R=np.random.default_rng(7)
Y,X=np.mgrid[0:N,0:N]/N
def fb(b=2.,sx=1.,sy=1.,lo=1,seed=0,n=N):
  r=np.random.default_rng(seed);F=np.fft.fft2(r.normal(size=(n,n)));f=np.fft.fftfreq(n)*n;fx,fy=np.meshgrid(f*sx,f*sy);k=np.sqrt(fx**2+fy**2);k[0,0]=1;A=k**(-b/1.);A[k<lo]*=.2;A[0,0]=0
  a=np.real(np.fft.ifft2(F*A));a-=a.mean();return a/(a.std()*2)
s01=lambda a:np.clip(a*.5+.5,0,1)
ss=lambda a,b,x:(lambda t:t*t*(3-2*t))(np.clip((x-a)/(b-a),0,1))
def C(h): h=h.lstrip('#');return np.array([int(h[i:i+2],16)/255 for i in(0,2,4)])
def mix(a,b,t): a=np.asarray(a);b=np.asarray(b);return a+(b-a)*t[...,None]
def save(n,c,h=None,ns=1.,q=88):
  def w(name,a,cs):
    im=bpy.data.images.new(name,a.shape[1],a.shape[0],alpha=name.endswith('png'));b=np.ones((*a.shape[:2],4),np.float32);b[...,:a.shape[2]]=np.clip(a,0,1);im.pixels=b[::-1].ravel();im.filepath_raw=f'{out}/{name}';im.file_format='PNG' if name.endswith('png') else 'JPEG';im.save(quality=q);bpy.data.images.remove(im)
  w(n+'_c.jpg' if c.shape[2]==3 else n+'_c.png',c,1)
  if h is not None:
    dx=(np.roll(h,-1,1)-np.roll(h,1,1))*ns*N/256;dy=(np.roll(h,-1,0)-np.roll(h,1,0))*ns*N/256
    v=np.dstack([-dx,dy,np.ones_like(h)]);v/=np.linalg.norm(v,axis=2,keepdims=True);w(n+'_n.jpg',v*.5+.5,0)
# --- wood
def grain(seed,rings=9,sy=.07):
  w=fb(2.0,1,.35,1,seed);x=Y*rings+w*.9;g=.5+.5*np.sin(2*np.pi*x+fb(1.5,1,.05,2,seed+1)*2);f=fb(.9,1,.03,8,seed+2);return g,f
def wood(n,a,b,seed,rings=6,ns=1.2):
  g,f=grain(seed,rings);t=np.clip(.55*g+.3*s01(f*1.4)+.15*s01(fb(1.6,1,.3,1,seed+5)),0,1);p=(f>1.1)*.35
  c=mix(C(a),C(b),t)*(1-p[...,None])*(1+.08*fb(2,1,1,1,seed+9))[...,None];save(n,c,g*.02+f*.05-p*.15,ns)
wood('wood_dark','#2a160c','#6b4024',1);wood('wood_mid','#5a3318','#a5703f',11);wood('wood_light','#9a6c3f','#d3a873',21)
# --- plank floor: 8 boards across, 2 lengths
def floor():
  nb=8;c=np.zeros((N,N,3));h=np.zeros((N,N));W=N//nb
  for i in range(nb):
    g,f=[a.T.copy() for a in grain(100+i,14)];off=R.integers(N);g=np.roll(g,off,0)[:, i*W:(i+1)*W];f=np.roll(f,off,0)[:, i*W:(i+1)*W];cut=R.integers(N)
    seg=((np.arange(N)-cut)%N<N*.52);tone=np.where(seg,R.uniform(.72,1.12),R.uniform(.72,1.12))[:,None]
    t=np.clip(.5*g+.35*s01(f*1.5),0,1);cc=mix(C('#4a2a15'),C('#a26a3b'),t)*tone[...,None];pp=(f>1.15)*.3;cc*=1-pp[...,None]
    e=np.minimum(np.arange(W),W-1-np.arange(W))[None,:].repeat(N,0);j=np.minimum((np.arange(N)-cut)%N,(cut-np.arange(N))%N);j2=np.minimum((np.arange(N)-cut-int(N*.52))%N,(cut+int(N*.52)-np.arange(N))%N);j=np.minimum(j,j2)[:,None].repeat(W,1);ed=np.minimum(e,j);gap=ss(0,2.6,ed)
    c[:,i*W:(i+1)*W]=cc*(.18+.82*gap)[...,None];h[:,i*W:(i+1)*W]=gap*.5+f*.03+g*.01+R.uniform(-.03,.03)
  save('floor',c,h,1.4)
floor()
# --- plaster / wallpaper
p=fb(1.6,1,1,2,31);save('plaster',mix(C('#d9cdb8'),C('#efe6d4'),s01(p)),p*.12+fb(.7,1,1,40,32)*.05,1.)
def wall():
  base=mix(C('#1d3a30'),C('#25473a'),s01(fb(1.4,1,1,3,41)));m=np.zeros((N,N))
  def sprig(cx,cy,s,ang):
    ca,sa=np.cos(ang),np.sin(ang);dx=(X-cx+.5)%1-.5;dy=(Y-cy+.5)%1-.5;u=(dx*ca+dy*sa)/s;v=(-dx*sa+dy*ca)/s
    r=np.maximum(0,1-np.abs(u)*70)*(np.abs(v)<.5);m[:]=np.maximum(m,ss(0,.6,r))
    for k in range(9):
      y0=-.42+k*.1;L=.24*(1-(y0+.5)*.75)
      for sg in(1,-1):
        a=u*sg;b=v-y0-a*.85;q=(np.abs(b)<.011)*(a>0)*(a<L);m[:]=np.maximum(m,q*.95)
    for sg in(1,-1):m[:]=np.maximum(m,(np.hypot(u-sg*.045,v-.44)<.035)*1.)
  for i in range(4):
    for j in range(4): sprig((i+.5*(j%2)+.25)/4,(j+.5)/4,.17,(.35 if (i+j)%2 else -.35))
  for i in range(8):
    for j in range(8):
      if (i+j)%2==0: m[np.hypot((X-(i+.02)/8+.5)%1-.5,(Y-j/8+.5)%1-.5)<.0035]=1
  gold=mix(C('#a98a4a'),C('#cdb06c'),s01(fb(1,1,1,8,43)));t=(m*.62);c=base*(1-t[...,None])+gold*t[...,None];save('wall',c,fb(.6,1,1,60,44)*.05+m*.12,.8)
wall()
# --- brick
def brick():
  rows=8;cols=4;v=Y*rows;r=np.floor(v).astype(int);u=X*cols+.5*(r%2);k=np.floor(u).astype(int)%cols;fu=u%1;fv=v%1;w=fb(1.6,1,1,6,51)
  e=np.minimum(np.minimum(fu,1-fu)*2.0*1.0*(N/cols)/(N/rows)*.5*1.0*2,np.minimum(fv,1-fv)*2)+w*.05;b=ss(.10,.26,e);T=R.uniform(0,1,(rows,cols));tone=T[r,k]
  c=mix(C('#5e281c'),C('#9c4d33'),tone)*(.8+.3*s01(fb(1.2,1,1,8,52)))[...,None];soot=T[(r+3)%rows,k]>.86;c=np.where(soot[...,None],c*.55,c)
  mo=mix(C('#8d8272'),C('#b3a896'),s01(fb(1,1,1,10,53)));save('brick',mo*(1-b[...,None])*.75+c*b[...,None],b*.7+fb(1.1,1,1,8,54)*.12,1.2)
brick()
# --- textiles
def knit(n,a,b,rx=26,ry=34,cable=True,ns=1.5):
  u=X*rx;v=Y*ry;fu=u%1-.5;s=np.abs(fu);vv=(v+s*1.1)%1
  st=np.sqrt(np.clip(1-((s-.25)/.27)**2,0,1))*np.sqrt(np.clip(1-((vv-.5)/.52)**2,0,1));h=st
  if cable:
    x=(X*4)%1-.5;ph=Y*4*np.pi*2/1;c1=np.exp(-((x-.13*np.sin(ph))/.085)**2);c2=np.exp(-((x+.13*np.sin(ph))/.085)**2);over=np.cos(ph)>0;h=h*.55+np.where(over,np.maximum(c1,c2*.75),np.maximum(c2,c1*.75))*1.3
  fz=fb(.6,1,1,50,61);c=mix(C(a),C(b),np.clip(h*.62+.1*fz+.12,0,1));save(n,c,h*.6+fz*.05,ns)
knit('knit_grey','#3c434b','#9aa3ab');knit('knit_cream','#8d7c62','#f0e4cc');knit('knit_red','#4a0c0e','#b8282a',34,44,False);knit('knit_plain','#6f6f6f','#ffffff',34,44,False)
def weave(n,a,b,k=90,ns=.8,extra=None):
  h=np.maximum(np.sin(X*np.pi*2*k)*np.where(np.sin(Y*np.pi*2*k/2)>0,1,-1),0)*.5+np.maximum(np.sin(Y*np.pi*2*k)*np.where(np.sin(X*np.pi*2*k/2)>0,1,-1),0)*.5;f=fb(1,1,1,6,71)
  c=mix(C(a),C(b),np.clip(h*.6+.25+f*.14,0,1)) if extra is None else extra*(.72+.4*h+.08*f)[...,None];save(n,c,h*.5+f*.08,ns)
weave('linen','#a2917a','#e6d9c2');weave('sofa','#4a2f22','#8a5e44',70);weave('canvas','#a58d68','#dcc9a4',60);weave('fabric','#8c8c8c','#ffffff',110)
def tartan():
  c=np.ones((N,N,3))*C('#8f1518');
  def band(x,p,w,col,t): 
    m=np.abs((x*4-p+.5)%1-.5)<w; return m*t,C(col)
  for x in(X,Y):
    for p,w,col,t in((.25,.13,'#12352a',.6),(.25,.02,'#e0c060',.5),(.75,.05,'#0d1512',.55),(.70,.008,'#f0e8d8',.6),(.80,.008,'#f0e8d8',.6)):
      m,cc=band(x,p,w,col,t);c=c*(1-m[...,None])+cc*m[...,None]
  weave('tartan',0,0,128,.7,c)
tartan()
def quilt():
  k=6;i=np.floor(X*k).astype(int);j=np.floor(Y*k).astype(int);fu=X*k%1;fv=Y*k%1;pal=[C(x) for x in('#f1e8da','#c4692a','#1d1815','#efe5d5','#1a1614','#d98d4f','#f3ece0','#8f4a20')];sel=R.integers(0,8,(k,k));
  c=np.array(pal)[sel[j,i]];s2=np.roll(sel,1,1);tri=(fu>fv)&(((i+j)%2)==0);c=np.where(tri[...,None],np.array(pal)[s2[j,i]],c)
  dots=(np.hypot((X*48)%1-.5,(Y*48)%1-.5)<.17)&(sel[j,i]%3==0);c=np.where(dots[...,None],c*.6+C('#b06030')*.4,c)
  e=np.minimum(np.minimum(fu,1-fu),np.minimum(fv,1-fv));puff=ss(0,.22,e);st=(np.abs(e-.045)<.006)&(((X+Y)*180%1)>.4);c=c*(.62+.38*ss(0,.03,e))[...,None];c=np.where(st[...,None],C('#d9cbb0'),c)
  f=fb(1,1,1,8,81);save('quilt',c*(1+.06*f)[...,None],puff*1.6+f*.12+fb(2,1,1,3,82)*.3,1.)
quilt()
def leopard():
  c=mix(C('#b57f3f'),C('#d6a765'),s01(fb(1.5,1,1,2,91)));P=[];
  while len(P)<150:
    q=R.uniform(0,1,2)
    if all(np.hypot(*((q-o+.5)%1-.5))>.062 for o in P):P.append(q)
  w1=fb(1.4,1,1,4,92)*.008;w2=fb(1.4,1,1,4,93)*.008;a=np.arctan2
  for q in P:
    dx=(X+w1-q[0]+.5)%1-.5;dy=(Y+w2-q[1]+.5)%1-.5;r=np.hypot(dx,dy*.85);an=a(dy,dx);s=R.uniform(.019,.027);ph=R.uniform(0,6);ring=np.abs(r-s)<.0078*(1+.6*np.sin(an*3+ph));core=r<s
    c[core]=C('#8a5526');c[ring&(np.sin(an*2+ph)>-.75)]=C('#25160c')
  f=fb(.8,1,2.5,20,94);save('leopard',c*(1+.1*f)[...,None],f*.1,.8)
leopard()
def stripes(n,cols,k,ang=0):
  t=((X*k if not ang else (X+Y)*k)%1);c=np.zeros((N,N,3));m=len(cols)
  for q,(cc) in enumerate(cols):c[(t>=q/m)&(t<(q+1)/m)]=C(cc)
  save(n,c,fb(2,1,1,2,95)*.03,.4)
stripes('wrap_stripe',['#b3181c','#f3ebdd','#b3181c','#f3ebdd','#14523a','#f3ebdd'],4,1)
def dots(n,bg,fg,k,star=False):
  c=np.ones((N,N,3))*C(bg);
  j=np.floor(Y*k);dx=(X*k+.5*(j%2))%1-.5;dy=(Y*k)%1-.5;r=np.hypot(dx,dy);an=np.arctan2(dy,dx);m=r<(.2*(1+.42*np.cos(an*(6 if star else 0)))) ;c[m]=C(fg);save(n,c,fb(2,1,1,2,96)*.03,.4)
dots('wrap_star','#1e3f5e','#e9dcb8',7,True);dots('wrap_dot','#c23b2e','#f7efe2',9);dots('wrap_kraft','#b48a5a','#f4ead8',6,True)
def cow():
  a=fb(2.2,1,1,2,97);m=ss(.32,.36,a);save('wrap_cow',mix(C('#f1ece4'),C('#171412'),m),fb(2,1,1,2,98)*.03,.4)
cow()
# --- nordic rug, whole-object map
def rug():
  c=np.ones((N,N,3))*C('#7c1f1e');cr=C('#e8dcc4');dk=C('#1f2b2a');gd=C('#b98a3e');k=96;i=np.floor(X*k);j=np.floor(Y*k);sx=np.minimum(i,k-1-i);sy=np.minimum(j,k-1-j);d=np.minimum(sx,sy);o=np.where(sx<sy,j,i)
  def s(m,cc): c[m]=cc
  s(d<3,dk);s((d>=3)&(d<4),cr);s((d>=5)&(d<11)&((np.abs((o%12)-6)+np.abs(d-8))<4),cr);s((d>=5)&(d<11)&((np.abs((o%12)-6)+np.abs(d-8))<2),gd);s((d>=12)&(d<13),cr);s((d>=13)&(d<15),dk);s((d>=15)&(d<16),gd)
  u=(i-16)%16-7.5;v=(j-16)%16-7.5;au=np.abs(u);av=np.abs(v);fl=(((np.abs(au-av)<1)&(au+av<13))|((np.minimum(au,av)<1)&(np.maximum(au,av)<7))|((np.abs(au+av-7)<1)&(np.minimum(au,av)>1.2)));alt=((np.floor((i-16)/16)+np.floor((j-16)/16))%2)==0
  s((d>=16)&fl&alt,cr);s((d>=16)&~alt&(au+av<6),dk);s((d>=16)&~alt&(au+av<4),gd);s((d>=16)&~alt&(np.abs(au+av-7.5)<.8),cr)
  f=fb(.8,1,1,30,99);h=np.sin(X*np.pi*2*k*1.5)**2*np.sin(Y*np.pi*2*k*1.5)**2;save('rug',c*(.75+.3*h+.12*f)[...,None],h*.35+f*.2,1.)
rug()
# --- bark, bread, cardboard, pine
b=fb(1.3,1,.18,3,111);bb=ss(-.3,.6,b);save('bark',mix(C('#1d130c'),C('#6d5238'),bb)*(1+.15*fb(1,1,1,10,112))[...,None],b*.8,1.6)
b=fb(1.5,1,1,3,121);save('bread',mix(C('#8a4413'),C('#dc9a4e'),s01(b*.9+.2)),b*.2+fb(.8,1,1,20,122)*.1,1.)
f=fb(1,1,.08,12,131);save('cardboard',mix(C('#94683c'),C('#bb8d5b'),s01(f*.5+.2)),np.sin(X*np.pi*2*64)*.03+f*.03,.7)
def seg(img,al,x0,y0,x1,y1,w,cc):
  M=img.shape[0];a,b=np.array([x0,y0])*M,np.array([x1,y1])*M;lo=np.maximum(np.floor(np.minimum(a,b)-w-2),0).astype(int);hi=np.minimum(np.ceil(np.maximum(a,b)+w+2),M-1).astype(int)
  if (hi<=lo).any():return
  yy,xx=np.mgrid[lo[1]:hi[1],lo[0]:hi[0]];d=b-a;L=d@d+1e-6;t=np.clip(((xx-a[0])*d[0]+(yy-a[1])*d[1])/L,0,1);r=np.hypot(xx-a[0]-t*d[0],yy-a[1]-t*d[1]);ww=w*(1-.55*t);m=np.clip(ww-r+.5,0,1);sh=(.75+.5*np.clip(1-r/np.maximum(ww,.1),0,1))
  s=np.s_[lo[1]:hi[1],lo[0]:hi[0]];img[s]=img[s]*(1-m[...,None])+cc*sh[...,None]*m[...,None];al[s]=np.maximum(al[s],m)
def pine():
  im=np.ones((N,N,3))*C('#16301c');al=np.zeros((N,N))
  def twig(x,y,a,L,nl):
    n=int(L*150);dx,dy=np.cos(a),np.sin(a)
    for k in range(n):
      t=k/n;px,py=x+dx*L*t,y+dy*L*t
      for sg in(1,-1):
        an=a+sg*R.uniform(.55,1.05);l=nl*R.uniform(.75,1.1)*(1-.35*t);seg(im,al,px,py,px+np.cos(an)*l,py+np.sin(an)*l,2.5,mix(C('#12331d'),C('#4f8a4c'),np.array(R.uniform(0,1)*(.45+.55*t))))
      if R.uniform()<.6:
        an=a+R.uniform(-.4,.4);l=nl*.8;seg(im,al,px,py,px+np.cos(an)*l,py+np.sin(an)*l,2.4,mix(C('#1c4a28'),C('#6da35c'),np.array(R.uniform())))
    seg(im,al,x,y,x+dx*L,y+dy*L,3.2,C('#4a321d'))
  for i in range(9):
    t=i/9;L=.36*(1-t)**.75+.07
    for sg in(1,-1): twig(.04+t*.8,.5,sg*(.72-.2*t),L,.055)
  twig(.0,.5,0,.93,.06)
  save('pine',np.dstack([im,al]))
pine()
print('ok')
