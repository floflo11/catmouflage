// Cats: mesh + shell fur + coats + eyes + fully procedural animation.
import * as THREE from 'three';
// gzip + base64 inside JSON, so binaries load on hosts that only serve text and images
export const unpack = async u => { const b = atob(await fetch(u).then(r => { if (!r.ok) throw Error(u + ' ' + r.status); return r.json(); })), a = new Uint8Array(b.length); for (let i = 0; i < a.length; i++) a[i] = b.charCodeAt(i); return new Response(new Blob([a]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(); };
const V3 = THREE.Vector3, Q = THREE.Quaternion;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, t) => a + (b - a) * t;
const sst = (a, b, x) => { x = clamp((x - a) / (b - a)); return x * x * (3 - 2 * x); };
export const damp = (a, b, k, dt) => lerp(a, b, 1 - Math.exp(-k * dt));

let SRC = null;
export async function loadCatAssets(base = 'assets/') {
  const [meta, bin, tex] = await Promise.all([
    fetch(base + 'cat.json').then(r => r.json()),
    unpack(base + 'cat_bin.json'),
    new THREE.TextureLoader().loadAsync(base + 'cat_albedo.jpg')]);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const A = {}, T = { '<f4': Float32Array, '<u2': Uint16Array };
  for (const [k, a] of Object.entries(meta.attrs)) A[k] = new T[a.type](bin, a.off, a.count * a.size);
  const n = meta.attrs.position.count, P = A.position, N = A.normal;
  const bi = Object.fromEntries(meta.bones.map((b, i) => [b.n, i]));
  const isTail = meta.bones.map(b => b.n.startsWith('tail')), isEar = meta.bones.map(b => b.n.startsWith('ear')), isHead = meta.bones.map(b => b.n === 'head');
  const isSpine = meta.bones.map(b => /spine|root|scap/.test(b.n));
  const fur = new Float32Array(n * 4), comb = new Float32Array(n * 3);
  const rump = meta.bones[bi.root].h, headB = meta.bones[bi.head].h;
  for (let i = 0; i < n; i++) {
    const x = P[i * 3], y = P[i * 3 + 1], z = P[i * 3 + 2], ny = N[i * 3 + 1], nz = N[i * 3 + 2];
    let tw = 0, hw = 0, ew = 0, sw = 0;
    for (let k = 0; k < 4; k++) { const b = A.skinIndex[i * 4 + k], w = A.skinWeight[i * 4 + k]; if (isTail[b]) tw += w; if (isEar[b]) ew += w; if (isHead[b]) hw += w; if (isSpine[b]) sw += w; }
    const legs = 1 - sst(.03, .13, y), face = clamp(hw + ew);
    const ear = sst(.315, .335, y) * (z > 0 ? 1 : 0);
    const front = sst(.2, .262, z) * (y > .22 ? 1 : 0);
    let L = lerp(.0115, .0045, legs);
    L = lerp(L, lerp(.0078, .0026, front), face); L = lerp(L, .0024, ear); L = lerp(L, .0125, tw * (1 - ear));
    const ruff = sst(.1, .19, z) * sst(.13, .2, y) * (1 - front) * (1 - ear);             // chest + neck + cheeks
    const belly = sst(.1, -.6, ny) * sst(.08, .12, y) * (1 - face);
    const fluff = clamp(Math.max(ruff, belly * .8, tw * 1.3 * (1 - ear), .35 * (1 - face) * (1 - legs), ear * .15));
    const inner = ear * sst(.05, .35, nz);
    fur.set([L, fluff, inner, sw * (1 - face)], i * 4);
    let c;                                                                                  // growth direction
    if (ear > .5) c = [0, .8, -.3];
    else if (face > .5) { c = [x * 1.1, (y - .262) * .9, (z - .262) * 1.1 - .012]; const l = Math.hypot(...c) || 1; c = c.map(v => v / l); }
    else if (tw > .5) { c = [0, 0, -1]; if (y > .22) c = [0, 1, -.2]; if (y > .30) c = [0, .9, .5]; }
    else c = [0, lerp(-.42, -1, legs), lerp(-.85, -.1, legs)];
    const d = c[0] * N[i * 3] + c[1] * ny + c[2] * nz; comb.set([c[0] - d * N[i * 3], c[1] - d * ny, c[2] - d * nz], i * 3);
  }
  // eye surface anchors
  const eyes = [[-.0199, .2914], [.0201, .2907]].map(([ex, ey]) => { let best = -1, bz = 0; let bd = 1e9; for (let i = 0; i < n; i++) { const dd = (P[i * 3] - ex) ** 2 + (P[i * 3 + 1] - ey) ** 2; if (P[i * 3 + 2] > .2 && dd < bd) { bd = dd; bz = P[i * 3 + 2]; } } return new V3(ex, ey, bz); });
  // body axis position: where the mirrored ear tips are for whisker roots etc
  SRC = { meta, A, n, fur, comb, tex, eyes, bi };
  return SRC;
}

// ---------- shader ----------
const COMMON = /* glsl */`
float h31(vec3 p){p=fract(p*.1031);p+=dot(p,p.zyx+31.32);return fract((p.x+p.y)*p.z);}
vec3 h33(vec3 p){p=fract(p*vec3(.1031,.1030,.0973));p+=dot(p,p.yxz+33.33);return fract((p.xxy+p.yxx)*p.zyx);}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
 return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),
 mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){return vn(p)*.55+vn(p*2.1+7.)*.3+vn(p*4.3+3.)*.15;}`;
const SHF = /* glsl */`
uniform vec3 uSH[9];
vec3 irr(vec3 n){float x=n.x,y=n.y,z=n.z;vec3 r=uSH[0]*.886227;r+=uSH[1]*2.*.511664*y;r+=uSH[2]*2.*.511664*z;r+=uSH[3]*2.*.511664*x;
 r+=uSH[4]*2.*.429043*x*y;r+=uSH[5]*2.*.429043*y*z;r+=uSH[6]*(.743125*z*z-.247708);r+=uSH[7]*2.*.429043*x*z;r+=uSH[8]*.429043*(x*x-y*y);return max(r,vec3(0));}`;
const VERT = /* glsl */`
#include <common>
#include <skinning_pars_vertex>
attribute float shell;attribute vec4 aFur;attribute vec3 aComb;
uniform float uLen,uFluff,uFat,uTime;uniform vec3 uWind;
varying vec3 vRest,vN,vW;varying vec2 vUv2;varying float vS,vL,vInner;varying vec3 vRN;
void main(){
 vUv2=uv;vRest=position;vRN=normal;vS=shell;vInner=aFur.z;
 float L=aFur.x*(uLen+uFluff*aFur.y);vL=L;
 vec3 transformed=position+normal*uFat*aFur.w*smoothstep(-.9,.4,-normal.y+.3)*(1.-abs(normal.z));
 float s=shell;
 transformed+=normalize(normal+aComb*.55)*L*s*.8+aComb*L*s*s*.9;
 transformed+=uWind*L*s*s;
 vec3 objectNormal=normalize(normal+aComb*s*.25);
 #include <skinbase_vertex>
 #include <skinnormal_vertex>
 #include <skinning_vertex>
 vec4 w=modelMatrix*vec4(transformed,1.);vW=w.xyz;vN=normalize(mat3(modelMatrix)*objectNormal);
 gl_Position=projectionMatrix*viewMatrix*w;
}`;
const FRAG = /* glsl */`
precision highp float;
uniform sampler2D uTex;uniform int uCoat;uniform vec3 c0,c1,c2,c3,uIris,uNose,uEarC;uniform float uSeed,uPatch,uBlink,uPupil,uGlow,uLen,uDens,uExcite,uTint;uniform vec2 uGaze;uniform vec3 uEye[2];uniform float uEyeS;
uniform vec3 uKeyDir,uKeyCol;
varying vec3 vRest,vN,vW,vRN;varying vec2 vUv2;varying float vS,vL,vInner;
${COMMON}${SHF}
vec3 coat(vec3 p,out float sheen){
 sheen=1.;vec3 t=texture2D(uTex,vUv2).rgb;vec3 tb=textureLod(uTex,vUv2,3.).rgb;
 float l=dot(t,vec3(.3,.59,.11)),lb=dot(tb,vec3(.3,.59,.11));
 float white=smoothstep(.22,.42,lb);
 vec3 q=p*vec3(1.,1.,1.);float grain=vn(p*vec3(900.,900.,350.))*.5+vn(p*300.)*.5;
 vec3 c;
 float face=step(.2,p.z)*step(.2,p.y);
 if(uCoat==0){ // tabby: remap the scan's real markings through a breed ramp
  float k=smoothstep(.004,.075,l);c=mix(c0,c1,k);c=mix(c,c2,smoothstep(.1,.36,l)*mix(.35,1.,white));c=mix(c,c3,white*smoothstep(.25,.6,lb));
 }else if(uCoat==1){c=mix(c0,c1,smoothstep(.35,.75,fbm(p*14.+uSeed))*.6);c=mix(c,c1,smoothstep(.2,.0,p.y)*.25);
 }else if(uCoat==2){ // colour points
  float f=smoothstep(.052,.022,length((p-vec3(0.,.272,.262))*vec3(1.,1.,.7)));
  float ear=smoothstep(.312,.33,p.y)*step(0.,p.z);float leg=smoothstep(.085,.02,p.y+(vn(p*60.)-.5)*.02);
  float tail=smoothstep(-.12,-.16,p.z);float m=clamp(max(max(f,ear),max(leg,tail)),0.,1.);
  c=mix(mix(c0,c2,smoothstep(.12,.26,p.y)*.55*(1.-face)),c1,m*.95);
 }else if(uCoat==3){ // patched (calico, cow, van)
  vec3 w=p*vec3(10.,9.,8.)+uSeed+vec3(vn(p*40.),vn(p*40.+9.),0.)*.45;float a=fbm(w),b=vn(w*.8+31.);
  float m=smoothstep(uPatch,uPatch+.03,a+smoothstep(.13,.3,p.y)*.16-smoothstep(.1,.02,p.y)*.3-smoothstep(.035,.0,abs(p.x))*smoothstep(.24,.28,p.z)*.25);
  c=mix(c0,mix(c1,c2,smoothstep(.47,.52,b)),m);
 }else if(uCoat==4){ // tortoiseshell
  float a=fbm(p*vec3(26.,22.,15.)+uSeed+vn(p*70.)*.9);c=mix(c0,c1,smoothstep(.5,.56,a));c=mix(c,c2,smoothstep(.63,.7,a)*.8);
 }else if(uCoat==5){ // tuxedo from the scan's own bib and socks
  c=mix(c0,c3,smoothstep(.2,.34,lb)*(1.-smoothstep(.1,.02,abs(p.y-.23))*0.));
  if(p.y<.12&&p.z<.12&&p.y>.05)c=mix(c,c0,.6);
 }else if(uCoat==6||uCoat==8){ // rosettes / spots
  vec3 w=p*vec3(46.,46.,34.)+vec3(vn(p*50.),vn(p*50.+3.),vn(p*50.+8.))*.7+uSeed;vec3 i=floor(w);float d1=9.;
  for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)for(int z=-1;z<=1;z++){vec3 g=i+vec3(x,y,z);vec3 o=g+.15+.7*h33(g)-w;d1=min(d1,length(o));}
  float body=1.-face;float spot=smoothstep(.52,.44,d1),core=smoothstep(.27,.2,d1);
  c=mix(c0,c3,smoothstep(.2,-.7,vRN.y)*.7);
  if(uCoat==6)c=mix(c,mix(c1,c2,core),spot*mix(.25,1.,body));else c=mix(c,c1,smoothstep(.36,.3,d1)*mix(.2,1.,body));
  float fk=smoothstep(.004,.06,l);c=mix(c,mix(c1,c,fk),face*.8);c=mix(c,c1,smoothstep(.0,.6,sin(p.z*170.))*smoothstep(-.12,-.15,p.z)*step(.12,p.y));
 }else if(uCoat==7){ // sphynx skin
  vec3 w=p*vec3(20.,70.,55.);float f=sin(p.y*330.+fbm(p*28.)*13.)*.5+.5;float wr=pow(f,5.)*smoothstep(.1,.18,p.z)*smoothstep(.3,.25,p.y);
  float wb=pow(sin(p.z*260.+fbm(p*22.)*16.)*.5+.5,7.)*.7*(1.-face);c=mix(c0,c1,clamp(fbm(p*18.)*.7+wr*.75+wb*.6,0.,1.));c*=.93+.12*vn(p*220.);
  c=mix(c,c2,vInner*.8);
 }else if(uCoat==9){ // shaded/tipped: pale undercoat, dark tips
  c=mix(c0,c1,smoothstep(.25,1.,vS+smoothstep(-.2,.9,vRN.y)*.25-.1)*mix(.55,1.,fbm(p*25.)));float fk=smoothstep(.0,.05,l);c=mix(mix(c1*.8,c,fk),c,1.-face*.5);
 }
 // keep the scan's mouth line, chin and brow shading on every coat
 if(face>.5&&uCoat!=0){float m=smoothstep(.03,.012,length((p-vec3(0.,.262,.268))*vec3(1.,1.1,.6)));c*=mix(1.,clamp(.32+l*1.25,0.,1.06),m*.85);}
 c*=.84+.32*grain;
 return c;}
void main(){
 float s=vS;vec3 p=vRest;vec3 N=normalize(vN),V=normalize(cameraPosition-vW);
 vec2 ed=vec2(0.);float eyeA=0.,lid=0.;float side=0.;
 if(p.z>.215&&p.y>.27&&p.y<.315){
  int e=p.x<0.?0:1;side=e==0?-1.:1.;vec3 d=p-uEye[e];vec3 U=normalize(vec3(1.,0.,-side*.62));
  vec2 uvE=vec2(dot(d,U)*side,d.y)/uEyeS;uvE=mat2(.978,-.208,.208,.978)*uvE;ed=uvE; // x -> outer corner
  float open=1.-uBlink;
  float up=.98*(1.-pow(abs(uvE.x*.93+.06),2.3))*open-.12*uBlink,lo=-.80*(1.-pow(abs(uvE.x*.93-.05),2.));
  float inside=min(up-uvE.y,uvE.y-lo);lid=smoothstep(-.34,-.02,inside)*(1.-.0*uBlink);eyeA=smoothstep(-.0,.05,inside)*step(abs(uvE.x),1.05);
  if(s>0.&&inside>-.13)discard;
 }
 vec3 nd=p-vec3(-.0012,.2716,.258);float noseA=smoothstep(.0,.0016,.0062-abs(nd.x)-max(0.,-nd.y-.0005)*1.05)*smoothstep(-.0085,-.007,nd.y)*smoothstep(.0045,.003,nd.y)*step(.245,p.z);
 if(s>0.&&(noseA>.4||vInner>.55))discard;
 float a=1.;
 if(s>0.){
  if(vL<.0006)discard;
  float den=uDens;vec3 g=p*den;float fw=length(fwidth(g));vec3 ic=floor(g),f=fract(g)-.5;vec3 r=h33(ic+uSeed);
  float hgt=.35+.65*r.x;vec3 o=(r-.5)*.5;float rad=length(f-o);float th=.62*(1.-s/hgt)+.06;
  float strand=s<hgt?smoothstep(th+.12,th-.06,rad):0.;
  float clump=vn(p*den*.23+uSeed);
  float avg=(1.-pow(s,1.25))*mix(.95,.5,s)*(.6+.8*clump);
  a=mix(strand*(.65+.7*clump),avg,smoothstep(.55,1.5,fw));if(a<.06)discard;
 }
 float sheen;vec3 c=coat(p,sheen)*uTint;
 vec3 tx=texture2D(uTex,vUv2).rgb;
 vec3 R=irr(N);vec3 Rk=irr(normalize(N+V*.35));
 float ao=mix(uCoat==7?1.:.42,1.,s);if(vL<.003)ao=max(ao,.8);
 if(uCoat==7)ao=1.;
 vec3 col;
 if(vInner>.02){float in1=vInner*(uCoat==7?.6:1.);c=mix(c,mix(uEarC,uEarC*tx*1.6,.5),in1);ao=mix(ao,.85,in1);}
 c=mix(c,uNose*(.7+.5*vn(p*2600.)),noseA);
 c=mix(c,c*vec3(.16,.12,.11),lid*(1.-eyeA)*(uCoat==7?.45:.92));
 vec3 diff=mix(R,Rk,.4);
 col=c*diff*ao*.3183;
 float nv=clamp(dot(N,V),0.,1.);
 float rim=pow(1.-nv,3.2);col+=mix(c,vec3(.5),.12)*irr(-V)*.3183*rim*.55*(uCoat==7?.35:1.)*ao;
 { // fur sheen along the strand + wet nose
  vec3 H=normalize(uKeyDir+V);float sp=pow(clamp(1.-abs(dot(H,normalize(cross(N,vec3(.3,1.,.2))))),0.,1.),2.)*pow(clamp(dot(N,H),0.,1.),noseA>.5?90.:(uCoat==7?14.:10.));
  col+=uKeyCol*sp*(noseA>.5?.35:.045)*ao;}
 if(eyeA>0.){
  vec2 gz=uGaze*vec2(side,1.);vec2 q=ed-vec2(-.06,.04)-gz*.22;float r=length(q*vec2(1.,1.));
  float an=atan(q.y,q.x);float fib=vn(vec3(an*9.,r*5.,uSeed))*.6+vn(vec3(an*24.,r*3.,uSeed+4.))*.4;
  vec3 ir=mix(uIris*1.25,uIris*vec3(.55,.62,.5),smoothstep(.25,.95,r))*(.62+.75*fib);ir=mix(ir,uIris*vec3(1.5,1.25,.7),smoothstep(.62,.3,r)*.4);
  ir*=1.-.85*smoothstep(.86,1.02,r);
  float pw=mix(.12,.66,uPupil),ph=mix(.78,.7,uPupil);float pu=length(q/vec2(pw,ph));
  float pm=smoothstep(1.06,.94,pu);vec3 e=mix(ir,vec3(.004),pm);
  vec3 EN=normalize(N+(vec3(1.,0.,0.)*ed.x*side+vec3(0.,1.,0.)*ed.y)*.55);
  vec3 rl=reflect(-V,EN);e*=irr(N)*.3183*(.45+.55*smoothstep(-1.,.4,-ed.y))*1.5;
  e*=mix(.35,1.,smoothstep(.0,.35,min(.98*(1.-pow(abs(ed.x*.93+.06),2.3))*(1.-uBlink)-ed.y,1.)));
  vec3 env=irr(rl)*.3183;e+=env*(.05+.4*pow(1.-clamp(dot(EN,V),0.,1.),3.));
  float hl=smoothstep(.17,.1,length((ed-vec2(-.18,.34))*vec2(1.,.8)))+.45*smoothstep(.09,.04,length(ed-vec2(.26,-.26)));
  e+=(irr(vec3(0.,1.,0.))+irr(V))*.3183*hl*1.15;
  float tap=pow(clamp(dot(N,V),0.,1.),1.4);e+=mix(vec3(.25,1.,.45),uIris*1.6,.45)*uGlow*tap*(.35+1.6*pm);
  col=mix(col,e,eyeA);
 }
 gl_FragColor=vec4(col,a);
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
}`;

const col = h => new THREE.Color(h);
const NSH = 28;
let geoCache = null;
function catGeometry() {
  if (!geoCache) {
    const g = geoCache = {}; const { A, fur, comb } = SRC;
    g.position = new THREE.BufferAttribute(A.position, 3); g.normal = new THREE.BufferAttribute(A.normal, 3); g.uv = new THREE.BufferAttribute(A.uv, 2);
    g.skinIndex = new THREE.BufferAttribute(A.skinIndex, 4); g.skinWeight = new THREE.BufferAttribute(A.skinWeight, 4);
    g.aFur = new THREE.BufferAttribute(fur, 4); g.aComb = new THREE.BufferAttribute(comb, 3); g.index = new THREE.BufferAttribute(A.index, 1);
  }
  const g = new THREE.InstancedBufferGeometry();
  for (const k in geoCache) if (k !== 'index') g.setAttribute(k, geoCache[k]);
  g.setIndex(geoCache.index);
  g.setAttribute('shell', new THREE.InstancedBufferAttribute(new Float32Array(NSH), 1));
  g.boundingSphere = new THREE.Sphere(new V3(0, .17, 0), .5); g.instanceCount = NSH;
  return g;
}
function whiskerGeo(k = 1) {
  const pos = [], idx = []; let v = 0; const rnd = i => { const x = Math.sin(i * 91.7) * 4375.5; return x - Math.floor(x); };
  for (const s of [-1, 1]) for (let i = 0; i < 13; i++) {
    const brow = i > 9, r = i % 3, a = Math.floor(i / 3);
    const o = brow ? [s * (.021 + rnd(i) * .004), .3065, .243] : [s * (.0125 + a * .0022), .264 + (r - 1) * .0036, .256 - a * .003];
    const L = (brow ? .03 : .052 + rnd(i + s) * .02) * k, up = brow ? .9 : (1 - r) * .16 + .05 + (rnd(i * 3 + s) - .5) * .12, back = brow ? .2 : -.28 - rnd(i) * .25;
    const d = new V3(s * (brow ? .35 : 1), up, back + (brow ? 0 : .35)).normalize(); const w = .00024, S = 7;
    for (let j = 0; j <= S; j++) { const t = j / S, x = o[0] + d.x * L * t, y = o[1] + d.y * L * t - t * t * L * .22, z = o[2] + d.z * L * t - t * t * L * .22, ww = w * (1 - t * .9); pos.push(x, y - ww, z, x, y + ww, z); if (j < S) { idx.push(v, v + 1, v + 2, v + 1, v + 3, v + 2); } v += 2; }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); return g;
}

// ---------- poses: euler degrees per bone, plus root offsets (metres / degrees) ----------
// x+: pitch nose down.  y+: turn left.  z+: roll right.
const both = (n, a) => ({ [n.replace('#', 'L')]: a, [n.replace('#', 'R')]: [a[0], -(a[1] || 0), -(a[2] || 0)] });
export const POSES = {
  stand: { y: 0, b: {}, tail: { up: .75, curl: .35 } },
  sit: { y: -.083, z: .0, pitch: -40, b: { spine_01: [6, 0, 0], spine_02: [8, 0, 0], spine_03: [10, 0, 0], spine_04: [8, 0, 0], head: [14, 0, 0], ...both('hind_#_hip', [-34, 8, 6]), ...both('hind_#_knee', [22, 0, 0]), ...both('hind_#_paw', [44, 0, 0]), ...both('scapula_#', [6, 0, 0]), ...both('fore_#_hip', [10, 0, 0]), ...both('fore_#_knee', [-1, 0, 0]), ...both('fore_#_paw', [-2, 0, 0]) }, tail: { ground: 1, side: 1 } },
  loaf: { y: -.112, pitch: 0, b: { spine_04: [6, 0, 0], head: [-6, 0, 0], ...both('hind_#_hip', [-72, 0, 6]), ...both('hind_#_knee', [50, 0, 0]), ...both('hind_#_paw', [20, 0, 0]), ...both('scapula_#', [-20, 0, 0]), ...both('fore_#_hip', [98, 0, 0]), ...both('fore_#_knee', [18, 0, 0]), ...both('fore_#_paw', [20, 0, 0]) }, tail: { ground: 1, side: 1 }, legS: .72 },
  sphinx: { y: -.112, pitch: -4, b: { spine_04: [0, 0, 0], head: [2, 0, 0], ...both('hind_#_hip', [-72, 0, 6]), ...both('hind_#_knee', [50, 0, 0]), ...both('hind_#_paw', [20, 0, 0]), ...both('scapula_#', [-10, 0, 0]), ...both('fore_#_hip', [-54, 0, 0]), ...both('fore_#_knee', [-2, 0, 0]), ...both('fore_#_paw', [-4, 0, 0]) }, tail: { ground: 1, side: -1 }, legS: .85 },
  crouch: { y: -.034, pitch: 3, b: { spine_02: [-6, 0, 0], spine_04: [16, 0, 0], head: [-14, 0, 0], ...both('hind_#_hip', [-36, 0, 4]), ...both('hind_#_knee', [46, 0, 0]), ...both('hind_#_paw', [-10, 0, 0]), ...both('scapula_#', [24, 0, 0]), ...both('fore_#_hip', [-46, 0, 0]), ...both('fore_#_knee', [26, 0, 0]), ...both('fore_#_paw', [-8, 0, 0]) }, tail: { up: -.1, curl: .15 } },
  curl: { y: -.118, roll: 12, pitch: 0, b: { spine_01: [0, 30, 0], spine_02: [0, 32, 0], spine_03: [0, 32, 0], spine_04: [18, 34, 0], head: [16, 22, 14], ...both('hind_#_hip', [-78, 0, 0]), ...both('hind_#_knee', [54, 0, 0]), ...both('hind_#_paw', [20, 0, 0]), ...both('fore_#_hip', [80, 0, 0]), ...both('fore_#_knee', [30, 0, 0]), ...both('scapula_#', [-10, 0, 0]) }, tail: { ground: 1, side: 1, hug: 1 }, legS: .7 },
  leap: { y: .02, pitch: -14, b: { spine_01: [-6, 0, 0], spine_02: [-6, 0, 0], head: [6, 0, 0], ...both('hind_#_hip', [48, 0, 0]), ...both('hind_#_knee', [-16, 0, 0]), ...both('hind_#_paw', [20, 0, 0]), ...both('scapula_#', [-14, 0, 0]), ...both('fore_#_hip', [-54, 0, 0]), ...both('fore_#_knee', [12, 0, 0]), ...both('fore_#_paw', [18, 0, 0]) }, tail: { up: .15, curl: -.2 } },
  stretch: { y: -.022, pitch: 21, b: { spine_01: [-10, 0, 0], spine_02: [-8, 0, 0], spine_04: [-20, 0, 0], head: [-14, 0, 0], ...both('hind_#_hip', [-16, 0, 0]), ...both('hind_#_knee', [-3, 0, 0]), ...both('scapula_#', [-28, 0, 0]), ...both('fore_#_hip', [-30, 0, 0]), ...both('fore_#_knee', [4, 0, 0]), ...both('fore_#_paw', [-20, 0, 0]) }, tail: { up: .95, curl: .5 } },
  beg: { y: .012, z: -.02, pitch: -66, b: { spine_01: [8, 0, 0], spine_02: [10, 0, 0], spine_03: [10, 0, 0], spine_04: [12, 0, 0], head: [16, 0, 0], ...both('hind_#_hip', [34, 6, 4]), ...both('hind_#_knee', [2, 0, 0]), ...both('hind_#_paw', [28, 0, 0]), ...both('scapula_#', [0, 0, 0]), ...both('fore_#_hip', [-46, 0, 0]), ...both('fore_#_knee', [46, 0, 0]), ...both('fore_#_paw', [30, 0, 0]) }, tail: { ground: .7, side: .3 } },
};
const e0 = new THREE.Euler(), q0 = new Q(), q1 = new Q(), q2 = new Q(), v0 = new V3(), v1 = new V3(), v2 = new V3(), m0 = new THREE.Matrix4();
const D2R = Math.PI / 180;

export class Cat {
  constructor(br) {
    this.br = br; this.group = new THREE.Group(); this.group.name = br.name || 'cat';
    const S = br.size || 1; this.scale = S; this.group.scale.setScalar(S);
    this.bones = SRC.meta.bones.map(b => { const o = new THREE.Bone(); o.name = b.n; return o; });
    this.rest = SRC.meta.bones.map(b => new V3(...b.h));
    this.B = {}; SRC.meta.bones.forEach((b, i) => {
      const o = this.bones[i]; this.B[b.n] = o; const p = b.p ? SRC.bi[b.p] : -1;
      o.position.copy(this.rest[i]); if (p >= 0) { o.position.sub(this.rest[p]); this.bones[p].add(o); }
      o.userData.rp = o.position.clone();
    });
    this.sk = new THREE.Skeleton(this.bones, this.rest.map(r => new THREE.Matrix4().makeTranslation(-r.x, -r.y, -r.z)));
    this.tail = this.bones.filter(b => b.name.startsWith('tail')); this.tailRestDir = this.tail.map((b, i) => { const a = this.rest[SRC.bi[b.name]]; const n = this.tail[i + 1] ? this.rest[SRC.bi[this.tail[i + 1].name]] : null; return n ? n.clone().sub(a).normalize() : null; }); this.tailRestDir[11] = this.tailRestDir[10].clone();
    this.tailSeg = this.tail.map((b, i) => this.tail[i + 1] ? this.tail[i + 1].position.length() : .0216);
    this.tailQ = this.tail.map(() => new Q());
    const U = this.U = {
      uTex: { value: SRC.tex }, uCoat: { value: br.coat }, c0: { value: col(br.c[0]) }, c1: { value: col(br.c[1] || br.c[0]) }, c2: { value: col(br.c[2] || br.c[0]) }, c3: { value: col(br.c[3] || '#f4efe6') },
      uIris: { value: col(br.eye || '#9fae3a') }, uNose: { value: col(br.nose || '#b5706b') }, uEarC: { value: col(br.ear || '#c98f86') }, uSeed: { value: br.seed || 1.7 }, uPatch: { value: br.patch || .55 },
      uBlink: { value: 0 }, uPupil: { value: .35 }, uGlow: { value: 0 }, uLen: { value: br.len ?? 1 }, uFluff: { value: br.fluff ?? .35 }, uFat: { value: br.fat ?? .004 }, uDens: { value: br.dens || 560 }, uTint: { value: 1 }, uExcite: { value: 0 },
      uGaze: { value: new THREE.Vector2() }, uEye: { value: SRC.eyes }, uEyeS: { value: .0118 * (br.eyeS || 1) }, uSH: { value: Array.from({ length: 9 }, () => new V3()) }, uTime: { value: 0 }, uWind: { value: new V3() },
      uKeyDir: { value: new V3(.4, .8, .3).normalize() }, uKeyCol: { value: new THREE.Color(1, .8, .6) }
    };
    const mat = new THREE.ShaderMaterial({ uniforms: U, vertexShader: VERT, fragmentShader: FRAG, alphaToCoverage: true });
    mat.extensions = { derivatives: true };
    this.geo = catGeometry(); this.mesh = new THREE.SkinnedMesh(this.geo, mat); this.mesh.add(this.bones[0]);
    this.mesh.bind(this.sk, new THREE.Matrix4()); this.mesh.frustumCulled = false; this.group.add(this.mesh);
    this.setShells(br.coat === 7 ? 4 : 22);
    if (br.whisk !== 0) {
      this.wm = new THREE.MeshBasicMaterial({ color: '#fff', side: THREE.DoubleSide }); const w = new THREE.Mesh(whiskerGeo(br.whisk || 1), this.wm); const hb = this.rest[SRC.bi.head]; w.position.set(-hb.x, -hb.y, -hb.z); this.B.head.add(w); this.whiskers = w;
    }
    this.pose = br.pose || 'stand'; this.cur = {}; this.curT = { y: 0, z: 0, pitch: 0, roll: 0, legS: 1, up: .7, curl: .3, ground: 0, side: 1, hug: 0 }; this.snap = true;
    this.t = Math.random() * 50; this.walkPhase = Math.random(); this.walk = 0; this.look = null; this.lookW = 0; this.blinkT = 2 + Math.random() * 4; this.tailWrap = 0; this.poseK = 7; this.headYaw = 0; this.headPitch = 0; this.pup = .35; this.earBack = 0; this.squint = 0; this.rub = 0; this.tailAmp = 1; this.static = false; this.offs = {};
  }
  setShells(n) { if (n === this.nsh) return; this.nsh = n; const a = this.geo.attributes.shell; for (let i = 0; i < n; i++) a.array[i] = n > 1 ? i / (n - 1) : 0; for (let i = n; i < NSH; i++) a.array[i] = 1; a.needsUpdate = true; this.geo.instanceCount = n; }
  worldOf(name, out = new V3()) { return out.setFromMatrixPosition(this.B[name].matrixWorld); }
  update(dt) {
    const br = this.br, B = this.B; this.t += dt; const t = this.t; const P = POSES[this.pose] || POSES.stand; const k = this.snap ? 1 : 1 - Math.exp(-this.poseK * dt);
    const T = this.curT, tl = P.tail || {};
    const L = (n, v) => T[n] += (v - T[n]) * k;
    L('y', P.y || 0); L('z', P.z || 0); L('pitch', P.pitch || 0); L('roll', P.roll || 0); L('legS', (P.legS || 1)); L('up', tl.up ?? .2); L('curl', tl.curl ?? .2); L('ground', tl.ground || 0); L('side', (tl.side ?? 1)); L('hug', tl.hug || 0);
    const w = this.walk, ph = this.walkPhase * Math.PI * 2; const br1 = Math.sin(t * 1.9) * (this.purr ? 1.3 : 1);
    for (const b of this.bones) {
      const n = b.name; if (n.startsWith('tail')) continue; const tr = P.b[n], c = this.cur[n] || (this.cur[n] = [0, 0, 0]), of = this.offs[n];
      let x, y, z; c[0] += ((tr ? tr[0] : 0) - c[0]) * k; c[1] += ((tr ? tr[1] : 0) - c[1]) * k; c[2] += ((tr ? tr[2] : 0) - c[2]) * k;[x, y, z] = c;
      if (of) { x += of[0]; y += of[1]; z += of[2]; }
      if (w > .001) {
        const leg = n[0] === 'h' && n[1] === 'i' ? 0 : n.startsWith('fore') ? 1 : -1;
        if (leg >= 0) {
          const L_ = n.includes('_L'); const off = (leg === 0 ? (L_ ? 0 : .5) : (L_ ? .27 : .77)) * Math.PI * 2, a = ph + off; const sw = Math.cos(a), lift = Math.max(0, Math.sin(a));   // cos: +fore .. -back ; swing while sin>0 (moving forward)
          if (n.endsWith('hip')) x += w * (leg ? (sw * 23 - lift * 10) : (sw * 24 - lift * 6)); if (n.endsWith('knee')) x += w * (leg ? lift * 46 : lift * 34 - sw * 5); if (n.endsWith('paw')) x += w * (leg ? lift * 34 - sw * 12 : -lift * 12 - sw * 16); if (n.endsWith('toe')) x += w * (sw > 0 ? 0 : -sw * 18);
        }
        if (n === 'spine_01') { y += w * Math.sin(ph) * 5; z += w * Math.cos(ph) * 2; } if (n === 'spine_03') { y -= w * Math.sin(ph) * 6; } if (n === 'spine_04') { x += w * (6 + Math.sin(ph * 2) * 2); y += w * Math.sin(ph) * 2; } if (n === 'head') x -= w * (6 + Math.sin(ph * 2) * 2);
        if (n.startsWith('scap')) x += w * Math.cos(ph + (n.endsWith('L') ? .27 : .77) * Math.PI * 2) * 5;
      }
      if (n === 'ear_L' || n === 'ear_R') { const s = n === 'ear_L' ? 1 : -1; const tw = Math.max(0, Math.sin(t * .7 + (s > 0 ? 0 : 2.1)) - .96) * 25 * Math.sin(t * 30); x += this.earBack * -28; z += -s * this.earBack * 22 + tw * 10 + (br.fold ? s * -14 : 0); x += br.fold ? 62 : 0; }
      if (n === 'spine_02') x += br1 * .5;
      e0.set(x * D2R, y * D2R, z * D2R, 'YXZ'); b.quaternion.setFromEuler(e0);
      b.position.copy(b.userData.rp);
    }
    // proportions
    const hs = br.head || 1; B.head.scale.setScalar(hs); const es = br.earS || 1; B.ear_L.scale.setScalar(es); B.ear_R.scale.setScalar(es);
    const lg = T.legS * (br.leg || 1); for (const s of ['L', 'R']) { B['hind_' + s + '_hip'].scale.set(1, lg, 1); B['fore_' + s + '_hip'].scale.set(1, lg, 1); }
    const legDrop = (1 - (br.leg || 1)) * .125; const breath = 1 + br1 * .009; B.spine_02.scale.set(breath, breath, 1); B.spine_03.scale.set(1 / breath, 1 / breath, 1);
    const root = B.root; root.position.set(0, root.userData.rp.y + T.y - (P.legS ? 0 : legDrop) - w * (.004 + Math.abs(Math.sin(ph)) * .004), root.userData.rp.z + T.z);
    e0.set(T.pitch * D2R, 0, T.roll * D2R + this.rub * .16, 'YXZ'); root.quaternion.setFromEuler(e0);
    this.group.updateMatrixWorld(true);
    // head look-at (world target)
    this.lookW = damp(this.lookW, this.look ? 1 : 0, 5, dt); let ty = Math.sin(t * .31) * .1, tp = Math.sin(t * .23) * .05;
    if (this.look) { q0.setFromRotationMatrix(m0.extractRotation(B.spine_04.matrixWorld)).invert(); this.worldOf('head', v0); v1.copy(this.look).sub(v0).applyQuaternion(q0).normalize(); ty = clamp(Math.atan2(v1.x, v1.z), -1.15, 1.15); tp = clamp(-Math.asin(clamp(v1.y, -1, 1)), -1.15, .7); }
    this.headYaw = damp(this.headYaw, ty, this.snap ? 99 : 7, dt); this.headPitch = damp(this.headPitch, tp, this.snap ? 99 : 7, dt);
    if (this.look || this.lookW > .01) { e0.set(this.headPitch * .55, this.headYaw * .6, (this.tilt || 0), 'YXZ'); q1.setFromEuler(e0); B.head.quaternion.slerp(q1, this.lookW); e0.set(this.headPitch * .45, this.headYaw * .4, 0, 'YXZ'); q1.setFromEuler(e0); B.spine_04.quaternion.multiply(q1); }
    else { e0.set(this.headPitch, this.headYaw, 0, 'YXZ'); q1.setFromEuler(e0); B.head.quaternion.multiply(q1); }
    if (this.rub) { e0.set(0, 0, this.rub * -.45, 'YXZ'); q1.setFromEuler(e0); B.head.quaternion.multiply(q1); }
    this.solveTail(dt);
    // eyes
    this.blinkT -= dt; let bl = 0; if (this.blinkT < .22) { bl = Math.sin(clamp(1 - this.blinkT / .22) * Math.PI); if (this.blinkT <= 0) this.blinkT = 2.2 + Math.random() * 5; }
    this.U.uBlink.value = Math.max(bl, this.squint); this.pupV = damp(this.pupV ?? this.pup, this.pup, 6, dt); this.U.uPupil.value = this.pupV; this.U.uGaze.value.set(clamp((this.look ? ty - this.headYaw : Math.sin(t * .31)) * .8, -1, 1), clamp(-(this.look ? tp - this.headPitch : 0) * .8, -1, 1)); this.U.uTime.value = t;
    if (this.wm) { const s = this.U.uSH.value[0]; this.wm.color.setRGB(s.x * .886 * .3183 * 1.1, s.y * .886 * .3183 * 1.1, s.z * .886 * .3183 * 1.1).multiplyScalar(br.whiskDark ? .15 : 1); }
    this.snap = false; this.group.updateMatrixWorld(true);
  }
  // tail as a curve in the cat's own frame; every bone is aimed along it
  solveTail(dt) {
    const T = this.curT, t = this.t, n = 12, tl = this.br.tail ?? 1; this.group.updateMatrixWorld(true);
    const inv = q2.setFromRotationMatrix(m0.extractRotation(this.group.matrixWorld)); const gq = inv.clone(), gqi = inv.clone().invert();
    const rootQ = new Q().setFromRotationMatrix(m0.extractRotation(this.B.root.matrixWorld)); let pq = rootQ.clone();
    const base = this.tail[0].getWorldPosition(new V3()), cur = base.clone(); const side = T.side; const amp = this.tailAmp, wr = this.tailWrap, tgt = this.wrapTarget, S = this.scale;
    const stretch = 1 + wr * .45; const d = new V3(), dw = new V3();
    for (let i = 0; i < n; i++) {
      const u = i / (n - 1), sway = Math.sin(t * 1.7 * (1 + this.walk * .4) - u * 2.6) * amp;
      // upright tail
      const el = lerp(-.35 + T.up * .9, (T.up * 1.75), sst(0, .5, u)) - T.curl * 2.4 * Math.max(0, u - .55);
      d.set(sway * .28 * u, Math.sin(el), -Math.cos(el));
      if (T.ground > .001) { // rests on whatever the cat sits on, sweeping round beside the paws
        const a = side * (.35 + u * lerp(2.5, 3.3, T.hug)) + sway * .1 * u; const h = (cur.y - this.group.position.y) / S; const tipLift = u > .75 ? Math.max(0, Math.sin(t * 1.3)) * .7 * (u - .75) * 4 * amp : 0;
        v0.set(Math.sin(a), clamp((.017 - h) * 14, -1.4, .6) + tipLift, -Math.cos(a)).normalize(); d.lerp(v0, T.ground);
      }
      d.normalize(); dw.copy(d).applyQuaternion(gq);
      if (wr > .001 && tgt) { // spiral round the player's leg
        const rx = cur.x - tgt.x, rz = cur.z - tgt.z, r = Math.hypot(rx, rz) || 1, R = tgt.r; const sgn = this.wrapSide || 1; const tx = -rz / r * sgn, tz = rx / r * sgn;
        const pull = clamp((r - R) / (R * .55), -1, 1.0); v0.set(tx * (1 - Math.max(0, pull) * .65) - rx / r * pull, lerp(.10, .26, u) + Math.sin(t * 2.2 - u * 3) * .06 + (tgt.y - cur.y) * 1.6 * (1 - u), tz * (1 - Math.max(0, pull) * .65) - rz / r * pull).normalize(); dw.lerp(v0, wr * sst(0, .16, u + .06)).normalize();
      }
      const b = this.tail[i]; b.position.copy(b.userData.rp).multiplyScalar(i ? stretch * tl : 1);
      q0.setFromUnitVectors(this.tailRestDir[i], v1.copy(dw).applyQuaternion(gqi)); q0.premultiply(gq); // world orientation of this bone
      q1.copy(pq).invert().multiply(q0); const sm = this.tailQ[i]; if (this.snap) sm.copy(q1); else sm.slerp(q1, 1 - Math.exp(-(9 - u * 4) * dt)); b.quaternion.copy(sm); pq = pq.clone().multiply(sm);
      v1.copy(this.tailRestDir[i]).applyQuaternion(pq); cur.addScaledVector(v1, this.tailSeg[i] * stretch * tl * S);
    }
  }
  setSH(sh) { for (let i = 0; i < 9; i++) this.U.uSH.value[i].copy(sh[i]); const s = this.U.uSH.value; const d = this.U.uKeyDir.value.set(s[3].x + s[3].y, s[1].x + s[1].y, s[2].x + s[2].y); if (d.lengthSq() < 1e-6) d.set(0, 1, 0); d.normalize(); this.U.uKeyCol.value.setRGB(s[0].x, s[0].y, s[0].z); }
}

// ---------- the cast ----------
const K = '#171412', W = '#f1ece4';
export const BREEDS = {
  toti: { coat: 0, c: ['#120d09', '#5b4530', '#a08a6c', W], eye: '#a6b23a', len: 1, fluff: .4 },
  orange: { coat: 0, c: ['#a2501a', '#d98138', '#f0b878', '#fbeedd'], eye: '#c98a22', nose: '#d58a7c', len: 1, fluff: .5, fat: .016, head: 1.04 },
  black: { coat: 1, c: ['#0b0a0a', '#1a1614'], eye: '#d6a118', nose: '#141212', ear: '#3a2d2a', len: .75, fluff: .15, whiskDark: 1 },
  persian: { coat: 1, c: ['#f3eee6', '#e2d8ca'], eye: '#4d8fc0', nose: '#d99a94', ear: '#e6bdb2', len: 1.5, fluff: 2.6, earS: .78, head: 1.08, leg: .88, fat: .008, eyeS: 1.08 },
  siamese: { coat: 2, c: ['#e6d6bb', '#2c1c14', '#c9ad86'], eye: '#3f86d8', nose: '#2a1c18', ear: '#6b4a40', len: .7, fluff: .1, earS: 1.18, head: .96, fat: -.002 },
  calico: { coat: 3, c: [W, '#c4692a', '#1c1613'], patch: .50, seed: 3.1, eye: '#b8a030', nose: '#d58a7c', len: 1, fluff: .5 },
  tuxedo: { coat: 5, c: ['#0f0e0f'], eye: '#a9c23c', nose: '#2a2222', ear: '#6a4b47', len: .9, fluff: .3 },
  blue: { coat: 1, c: ['#5d6670', '#79828c'], eye: '#7fae3c', nose: '#4b4a50', ear: '#7d6d6e', len: .9, fluff: .3 },
  bengal: { coat: 6, c: ['#c98f4c', '#2a170c', '#8a4f22', '#ecd3a6'], eye: '#8fb844', nose: '#a8604f', len: .65, fluff: .1, seed: 5 },
  sphynx: { coat: 7, c: ['#d9a48c', '#b8745f', '#cf8579'], eye: '#79b4c4', nose: '#c07a70', ear: '#d18f80', len: .08, fluff: 0, earS: 1.35, head: .97, fat: .002, whisk: .35, eyeS: 1.12 },
  coon: { coat: 0, c: ['#17100a', '#5a3d22', '#8d6c45', '#d9c6a4'], eye: '#b59a2c', len: 1.7, fluff: 3, size: 1.22, earS: 1.18, tail: 1.25 },
  kitten: { coat: 0, c: ['#9a5222', '#e09a55', '#f5cf9b', '#fff4e6'], eye: '#6f9fc4', nose: '#e29a8e', size: .58, head: 1.32, earS: 1.05, leg: .85, len: 1.5, fluff: .8, eyeS: 1.18, tail: .8 },
  fold: { coat: 9, c: ['#d8c3a0', '#9a7446'], eye: '#c98a2a', nose: '#b87868', ear: '#caa58e', fold: 1, earS: .72, head: 1.12, len: 1.25, fluff: .7, fat: .01, eyeS: 1.14 },
  tortie: { coat: 4, c: ['#15100d', '#a4531d', '#d8924c'], eye: '#c2a02c', nose: '#4a2f28', len: 1.1, fluff: .7 },
  cow: { coat: 3, c: [W, K, K], patch: .47, seed: 8.4, eye: '#a7b63a', nose: '#d58a7c', len: .95, fluff: .3 },
  bobtail: { coat: 3, c: ['#f7f1e8', '#c9702c', '#211814'], patch: .60, seed: 12.2, eye: '#c79a28', nose: '#dc9488', len: .95, fluff: .3, tail: .28 },
  ragdoll: { coat: 2, c: ['#efe5d6', '#6d5a50', '#d8c8b3'], eye: '#4f93d6', nose: '#8a6560', len: 1.5, fluff: 2.2, size: 1.1 },
  mau: { coat: 8, c: ['#b6b2ab', '#26221f', '#26221f', '#e4e0d8'], eye: '#93b84e', nose: '#a86a5e', len: .7, fluff: .1, seed: 2 },
  british: { coat: 1, c: ['#6b7480', '#8a929b'], eye: '#d28a22', nose: '#565860', ear: '#86787a', len: 1.35, fluff: .4, head: 1.12, earS: .82, fat: .018, leg: .9 },
  munchkin: { coat: 9, c: ['#cfae86', '#8d5f34'], eye: '#9db33c', nose: '#b87060', len: .9, fluff: .4, leg: .55, head: 1.05 },
};
