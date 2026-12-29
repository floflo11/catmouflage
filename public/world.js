// Room loading, multi-lightmap lighting, fire, tree lights, window, collision BVH.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { unpack } from './cat.js';
const V3 = THREE.Vector3;
export const b2t = (p, o = new V3()) => o.set(p[0], p[2], -p[1]);
export const GROUPS = ['lamp', 'fire', 'tree', 'night'];
export const MAXOCC = 28;
export const L = { // live light state shared by every material
  w: GROUPS.map(() => new V3(1, 1, 1)), target: [1, 1, 1, 1], base: [1.0, 1.15, 1.2, 1.3], tint: new V3(1, 1, 1), flash: new V3(), occ: Array.from({ length: MAXOCC }, () => new THREE.Vector4(0, -99, 0, 0)), env: { value: 1 }, time: { value: 0 }
};
export const probes = { pts: [], data: null };
const SHD = /* glsl */`
vec3 shIrr(vec3 s[9],vec3 n){float x=n.x,y=n.y,z=n.z;vec3 r=s[0]*.886227;r+=s[1]*1.023328*y;r+=s[2]*1.023328*z;r+=s[3]*1.023328*x;r+=s[4]*.858086*x*y;r+=s[5]*.858086*y*z;r+=s[6]*(.743125*z*z-.247708);r+=s[7]*.858086*x*z;r+=s[8]*.429043*(x*x-y*y);return max(r,vec3(0.));}
uniform vec4 uOcc[${MAXOCC}];
float sphOcc(vec3 p,vec3 n){float a=1.;for(int i=0;i<${MAXOCC};i++){vec4 s=uOcc[i];if(s.w<=0.)break;vec3 d=s.xyz-p;float l2=dot(d,d);float r2=s.w*s.w;if(l2>r2*30.)continue;float l=sqrt(l2);float c=dot(n,d)/l;a*=1.-clamp(c*.75+.35,0.,1.)*min(1.,r2/max(l2,r2*.6))*.72;}return a;}`;
const COMMON_BEGIN = `
vec3 geometryPosition=-vViewPosition;vec3 geometryNormal=normal;vec3 geometryViewDir=normalize(vViewPosition);vec3 geometryClearcoatNormal=vec3(0.);
#ifdef USE_CLEARCOAT
geometryClearcoatNormal=clearcoatNormal;
#endif
vec3 iblIrradiance=vec3(0.),irradiance=vec3(0.),radiance=vec3(0.),clearcoatRadiance=vec3(0.);
vec3 nW=normalize((vec4(normal,0.)*viewMatrix).xyz),gW=normalize((vec4(nonPerturbedNormal,0.)*viewMatrix).xyz);`;
const renderer_max = r => r.capabilities.maxTextureSize;
export class World {
  constructor(renderer, scene) { this.r = renderer; this.scene = scene; this.dyn = {}; this.tex = {}; this.bulbMats = []; this.shake = { value: 0 }; }
  async load(onp) {
    const tl = new THREE.TextureLoader(), A = 'assets/'; this.meta = await fetch(A + 'room.json').then(r => r.json()); this.lmMax = await fetch(A + 'lm.json').then(r => r.json());
    const lms = await Promise.all(GROUPS.map(g => tl.loadAsync(A + `lm_${g}${matchMedia('(pointer:coarse)').matches || renderer_max(this.r) < 4096 ? '_s' : ''}.jpg`).then(t => { onp?.(); t.flipY = false; t.generateMipmaps = false; t.minFilter = THREE.LinearFilter; return t; })));
    this.lmU = GROUPS.map((g, i) => ({ value: lms[i] })); this.lmM = { value: new THREE.Vector4(...GROUPS.map(g => this.lmMax[g] || 1)) };
    const gl = await new GLTFLoader().parseAsync(await unpack(A + 'room_glb.json'), A); onp?.();
    const names = new Set(); gl.scene.traverse(o => { if (o.isMesh) names.add(o.material.name.split('|')[0]); }); names.delete('');
    await Promise.all([...names].map(async n => { const c = await tl.loadAsync(A + `tex/${n}_c.${n === 'pine' ? 'png' : 'jpg'}`); let nn = null; if (n !== 'pine') nn = await tl.loadAsync(A + `tex/${n}_n.jpg`); for (const t of [c, nn]) if (t) { t.flipY = false; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; } c.colorSpace = THREE.SRGBColorSpace; this.tex[n] = [c, nn]; onp?.(); }));
    try { probes.data = await fetch(A + 'probes.json').then(r => r.ok ? r.json() : null); } catch { }
    this.gl = gl; this.matCache = {}; const roomMeshes = [];
    const roots = [...gl.scene.children];
    for (const o of roots) {
      const n = o.name; const meshes = []; o.traverse(m => m.isMesh && meshes.push(m));
      if (n.startsWith('dyn_')) { for (const m of meshes) m.material = this.material(m.material.name, 'dyn', this.shFor(n)); this.dyn[n] = o; continue; }
      if (n.startsWith('fx_')) { for (const m of meshes) { m.material = this.pineMat(n === 'fx_tree', n); } this.scene.add(o); continue; }
      if (n.startsWith('room')) { for (const m of meshes) { m.material = this.material(m.material.name, 'room'); m.matrixAutoUpdate = false; roomMeshes.push(m); } this.scene.add(o); this.room = o; }
    }
    this.scene.updateMatrixWorld(true);
    this.bvh = new BVH(roomMeshes); this.extras(); this.frames();
  }
  shFor(n) { return (this.shs ||= {})[n] ||= Array.from({ length: 9 }, () => new V3()); }
  material(key, mode, sh) {
    const ck = key + mode + (sh ? sh.uid ||= Math.random() : ''); if (this.matCache[ck]) return this.matCache[ck];
    const [tex, tint, rough, metal, emit] = key.split('|'); const T = this.tex[tex];
    const m = new THREE.MeshStandardMaterial({ color: tint || '#fff', roughness: +rough || .8, metalness: +metal || 0, map: T?.[0] || null, normalMap: T?.[1] || null, side: THREE.DoubleSide });
    if (T?.[1]) m.normalScale.set(1.1, 1.1); if (+emit) { m.emissive.set(tint); m.emissiveIntensity = +emit; m.userData.em = +emit; (this.shades ||= []).push(m); }
    m.name = key; const U = this;
    m.onBeforeCompile = s => {
      s.uniforms.uOcc = { value: L.occ }; s.uniforms.uEnv = L.env;
      if (mode === 'room') { s.uniforms.lmA = U.lmU[0]; s.uniforms.lmB = U.lmU[1]; s.uniforms.lmC = U.lmU[2]; s.uniforms.lmD = U.lmU[3]; s.uniforms.lmM = U.lmM; s.uniforms.lmW = { value: L.w }; } else s.uniforms.uSH = { value: sh };
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP;varying vec2 vLm;\n${mode === 'room' ? '#ifndef USE_UV1\nattribute vec2 uv1;\n#endif' : ''}`).replace('#include <project_vertex>', `#include <project_vertex>\n${mode === 'room' ? 'vLm=uv1;' : ''}vec4 wpp=vec4(transformed,1.);\n#ifdef USE_INSTANCING\nwpp=instanceMatrix*wpp;\n#endif\nvWP=(modelMatrix*wpp).xyz;`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP;varying vec2 vLm;uniform float uEnv;${mode === 'room' ? 'uniform sampler2D lmA,lmB,lmC,lmD;uniform vec4 lmM;uniform vec3 lmW[4];' : 'uniform vec3 uSH[9];'}${SHD}`)
        .replace('#include <lights_fragment_begin>', COMMON_BEGIN + (mode === 'room' ? `
vec3 a_=texture2D(lmA,vLm).rgb,b_=texture2D(lmB,vLm).rgb,c_=texture2D(lmC,vLm).rgb,d_=texture2D(lmD,vLm).rgb;
irradiance=(a_*a_*lmM.x*lmW[0]+b_*b_*lmM.y*lmW[1]+c_*c_*lmM.z*lmW[2]+d_*d_*lmM.w*lmW[3])*PI;
vec3 Ld=normalize(vec3(0.,1.75,0.)-vWP);irradiance*=clamp(1.+1.25*(dot(nW,Ld)-dot(gW,Ld)),.35,1.7);irradiance*=sphOcc(vWP,gW);irradiance/=1.+max(0.,max(irradiance.r,irradiance.g)-2.4)*.30;`
          : `irradiance=shIrr(uSH,nW);`))
        .replace('#include <lights_fragment_maps>', `
#ifdef USE_ENVMAP
radiance+=getIBLRadiance(geometryViewDir,geometryNormal,material.roughness)*uEnv*clamp(dot(irradiance,vec3(.33))*${mode === 'room' ? '1.6' : '1.2'}+.03,0.,1.25);
#endif
`);
    };
    m.customProgramCacheKey = () => mode; m.envMapIntensity = 1; return this.matCache[ck] = m;
  }
  pineMat(tree, n) {
    const sh = this.shFor(n); const m = new THREE.MeshStandardMaterial({ map: this.tex.pine[0], vertexColors: true, side: THREE.DoubleSide, alphaTest: .35, roughness: .8 }); m.alphaToCoverage = true; const ax = tree ? b2t(this.meta.star) : null; const U = this;
    m.onBeforeCompile = s => {
      s.uniforms.uSH = { value: sh }; s.uniforms.uAx = { value: ax || new V3() }; s.uniforms.uT = L.time; s.uniforms.uShake = U.shake; s.uniforms.uTw = { value: L.w };
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWP;uniform float uT,uShake;uniform vec3 uAx;').replace('#include <begin_vertex>', `#include <begin_vertex>\n${tree ? 'float rr=length(position.xz-uAx.xz);transformed.y+=(sin(uT*23.+position.x*9.+position.z*7.)*.035*uShake+sin(uT*.9+position.x*5.)*.0015)*rr;transformed.x+=sin(uT*17.+position.y*5.)*.02*uShake*rr;' : ''}vWP=(modelMatrix*vec4(transformed,1.)).xyz;`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP;uniform vec3 uSH[9];uniform vec3 uAx,uTw[4];uniform float uT;${SHD}`).replace('#include <lights_fragment_begin>', COMMON_BEGIN + `
${tree ? 'vec3 rn=vWP-vec3(uAx.x,vWP.y,uAx.z);float rl=length(rn);float R=max(.08,.86*pow(clamp(1.-(vWP.y-.3)/2.02,0.,1.),.86)+.05);vec3 N2=normalize(rn/max(rl,.01)+vec3(0.,.35,0.)+gW*.35);float dep=smoothstep(.15,1.,rl/R);irradiance=shIrr(uSH,N2)*mix(.10,1.25,dep*dep);float sp=pow(.5+.5*sin(vWP.x*31.)*sin(vWP.y*37.+1.)*sin(vWP.z*29.+2.),5.);irradiance+=vec3(1.,.62,.28)*sp*3.2*dep*uTw[2].x;' : 'irradiance=shIrr(uSH,normalize(gW*.5+vec3(0.,.6,.5)))*1.2;'}`)
        .replace('#include <lights_fragment_maps>', '').replace('#include <alphatest_fragment>', 'float aa_=diffuseColor.a;diffuseColor.a=smoothstep(.12,.5,aa_);if(diffuseColor.a<.06)discard;');
    }; m.customProgramCacheKey = () => 'pine' + tree; return m;
  }
  extras() {
    const M = this.meta, S = this.scene, d = new THREE.Object3D(), r = Math.random;
    // --- baubles
    const cols = ['#a3121a', '#d8a33a', '#c9c9cc', '#1a5b3c', '#e9dcc0', '#7a1f33']; const bg = new THREE.SphereGeometry(1, 24, 16); const bsh = this.shFor('fx_tree');
    const bm = this.material('|#ffffff|0.16|0.55|0', 'dyn', bsh); this.balls = new THREE.InstancedMesh(bg, bm, M.balls.length); const cg = new THREE.InstancedMesh(new THREE.CylinderGeometry(.24, .24, .3, 10), this.material('|#d8b04a|0.3|1|0', 'dyn', bsh), M.balls.length);
    M.balls.forEach((b, i) => { b2t(b, d.position); d.scale.setScalar(b[3]); d.updateMatrix(); this.balls.setMatrixAt(i, d.matrix); this.balls.setColorAt(i, new THREE.Color(cols[b[4]])); d.position.y += b[3] * 1.05; d.updateMatrix(); cg.setMatrixAt(i, d.matrix); }); this.balls.frustumCulled = cg.frustumCulled = false; S.add(this.balls, cg);
    // --- bulbs
    const bbm = this.bulbM = new THREE.ShaderMaterial({ uniforms: { t: L.time, on: { value: 1 }, tr: { value: 1 }, fx: { value: 0 } }, vertexShader: `attribute float ph;varying vec3 c;varying vec3 vn;varying vec3 vv;uniform float t,on,tr,fx;void main(){float k=.62+.38*sin(t*1.1+ph*6.28);if(fx>.5)k=step(.5,fract(t*2.2+ph))*1.3+.1;vec3 w=vec3(1.,.62,.25);vec3 p=fract(ph*7.)<.6?w:(fract(ph*13.)<.33?vec3(1.,.16,.08):fract(ph*13.)<.66?vec3(.2,.9,.3):vec3(.25,.5,1.));if(ph<0.){p=w;k=.8+.2*sin(t*.7-ph*60.);c=p*k*3.2*on;}else c=p*k*5.5*tr;vec4 m=modelViewMatrix*instanceMatrix*vec4(position,1.);vn=normalize(mat3(modelViewMatrix*instanceMatrix)*normal);vv=normalize(-m.xyz);gl_Position=projectionMatrix*m;}`, fragmentShader: `varying vec3 c;varying vec3 vn;varying vec3 vv;void main(){float f=clamp(dot(vn,vv),0.,1.);gl_FragColor=vec4(c*(.35+1.1*f*f)+.02,1.);
#include <tonemapping_fragment>
#include <colorspace_fragment>
}` });
    const bl = this.bulbs = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 10, 8), bbm, M.bulbs.length), ph = new Float32Array(M.bulbs.length); M.bulbs.forEach((b, i) => { b2t(b, d.position); const s = b[3] === 2 ? .009 : .0085; d.scale.set(s, s * 1.5, s); d.rotation.set(r(), r(), r()); d.updateMatrix(); bl.setMatrixAt(i, d.matrix); ph[i] = b[3] === 2 ? -r() - .001 : r(); }); bl.geometry.setAttribute('ph', new THREE.InstancedBufferAttribute(ph, 1)); bl.frustumCulled = false; S.add(bl);
    // --- star
    const sh = new THREE.Shape(); for (let i = 0; i < 10; i++) { const a = i * Math.PI / 5 + Math.PI / 2, q = i % 2 ? .045 : .11; sh[i ? 'lineTo' : 'moveTo'](Math.cos(a) * q, Math.sin(a) * q); } sh.closePath();
    const sg = new THREE.ExtrudeGeometry(sh, { depth: .012, bevelEnabled: true, bevelThickness: .022, bevelSize: .012, bevelSegments: 1 }); sg.center(); this.star = new THREE.Mesh(sg, new THREE.MeshStandardMaterial({ color: '#ffcf66', emissive: '#ffb545', emissiveIntensity: 1.5, metalness: .6, roughness: .3, flatShading: true })); b2t(M.star, this.star.position); this.star.rotation.y = -.7; S.add(this.star);
    // --- flames
    const fm = this.fireM = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: { t: L.time, k: { value: 1 } }, vertexShader: `varying vec2 v;varying float s;void main(){v=uv;s=position.z*31.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`, fragmentShader: `varying vec2 v;varying float s;uniform float t,k;float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5);}float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}float fb(vec2 p){return n(p)*.5+n(p*2.1)*.27+n(p*4.3)*.15+n(p*8.7)*.08;}
void main(){vec2 p=v;float x=(p.x-.5)*2.;vec2 q=vec2(p.x*3.2+s,p.y*1.7-t*1.35);float w=fb(q+fb(q*1.6+t*.25)*.75);float tong=.42+.38*n(vec2(p.x*4.6+s*2.,t*.9))+.12*n(vec2(p.x*11.,t*2.));float y=p.y/tong/(1.-.55*x*x);float f=smoothstep(.0,.55,w*1.55-y*.85+.10)*(1.-smoothstep(.75,1.,abs(x)))*smoothstep(1.,.55,p.y);float c=clamp(f*1.25-y*.18,0.,1.);vec3 col=mix(vec3(.75,.05,.0),vec3(1.,.25,.015),smoothstep(.05,.5,c));col=mix(col,vec3(1.,.50,.09),smoothstep(.45,.95,c));gl_FragColor=vec4(col*f*f*(.62+.72*c)*k*smoothstep(0.,.06,p.y+.02),1.);
#include <tonemapping_fragment>
#include <colorspace_fragment>
}` });
    const f0 = b2t(M.fire); for (const [dz, w, h, dx] of [[-.12, .62, .5, 0], [0, .56, .44, .03], [.09, .46, .32, -.05]]) { const g = new THREE.PlaneGeometry(w, h).translate(0, h / 2, 0); g.attributes.position.array.forEach((_, i, a) => { if (i % 3 === 2) a[i] = dz; }); const m = new THREE.Mesh(g, fm); m.position.set(f0.x + dx, f0.y + .02, f0.z + .02); m.renderOrder = 3; S.add(m); }
    // ember bed
    const em = new THREE.Mesh(new THREE.PlaneGeometry(.6, .3, 1, 1).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: L.time, k: fm.uniforms.k }, vertexShader: `varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`, fragmentShader: `varying vec2 v;uniform float t,k;float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5);}float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}void main(){float a=n(v*vec2(22.,12.))*.6+n(v*vec2(50.,26.))*.4;float g=smoothstep(.45,.75,a+.12*sin(t*1.3+a*20.));vec2 q=v*2.-1.;gl_FragColor=vec4(vec3(1.,.2,.03)*g*2.2*k*(1.-smoothstep(.5,1.,length(q))),1.);
#include <tonemapping_fragment>
#include <colorspace_fragment>
}` })); em.position.set(f0.x, .082, f0.z); S.add(em);
    // sparks
    const N = 40, sp = this.sparks = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: new THREE.Color(6, 2.2, .5), size: .008, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })); sp.geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(N * 3), 3)); this.sparkL = new Float32Array(N).map(() => r() * 2); this.sparkX = new Float32Array(N).map(() => (r() - .5) * .4); this.f0 = f0; sp.frustumCulled = false; S.add(sp);
    // candles
    const cm = this.candM = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: L.time, k: { value: 1 } }, vertexShader: `varying vec2 v;varying float s;uniform float t;void main(){v=uv;vec4 c=modelMatrix*instanceMatrix*vec4(0.,0.,0.,1.);s=c.x*37.+c.z*11.;vec3 r=normalize(vec3(viewMatrix[0][0],0.,viewMatrix[2][0]));float b=position.y*position.y*900.;vec3 w=c.xyz+r*(position.x+sin(t*7.+s)*.0016*b*.02)+vec3(0.,position.y,0.);gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);}`, fragmentShader: `varying vec2 v;varying float s;uniform float t,k;void main(){float y=v.y;float w=.30*pow(clamp(y*4.,0.,1.),.5)*pow(1.-y,.8)*(1.+.12*sin(t*13.+s));float x=abs(v.x-.5+.03*sin(t*5.+s+y*4.)*y);float f=smoothstep(w,w*.35,x);vec3 c=mix(vec3(1.,.45,.08),vec3(1.,.86,.5),smoothstep(w,.0,x));c=mix(vec3(.15,.25,1.)*.4,c,smoothstep(.0,.25,y));gl_FragColor=vec4(c*f*5.*k,1.);
#include <tonemapping_fragment>
#include <colorspace_fragment>
}` });
    const cd = new THREE.InstancedMesh(new THREE.PlaneGeometry(.03, .046).translate(0, .021, 0), cm, M.flames.length); M.flames.forEach((f, i) => { d.scale.setScalar(1); d.rotation.set(0, 0, 0); b2t(f, d.position); d.updateMatrix(); cd.setMatrixAt(i, d.matrix); }); cd.frustumCulled = false; S.add(cd);
    // clock hands
    const cp = b2t(M.clock), hm = new THREE.MeshBasicMaterial({ color: '#1a120e' }); this.hands = [[.055, .008], [.088, .005]].map(([l, w], i) => { const g = new THREE.BoxGeometry(w, l, .002).translate(0, l / 2 - .01, 0); const m = new THREE.Mesh(g, hm); m.position.copy(cp); m.position.z += .003 + i * .002; S.add(m); return m; }); this.setClock(23 + 48 / 60);
    this.outside();
  }
  setClock(h) { this.clock = h; this.hands[0].rotation.z = -h / 12 * Math.PI * 2; this.hands[1].rotation.z = -(h % 1) * Math.PI * 2; }
  outside() {
    const [x, y0, y1, z0, z1] = this.meta.window; const c = document.createElement('canvas'); c.width = 2048; c.height = 1024; const g = c.getContext('2d'); const R = Math.random;
    let gr = g.createLinearGradient(0, 0, 0, 1024); gr.addColorStop(0, '#04060f'); gr.addColorStop(.45, '#0d1630'); gr.addColorStop(.62, '#28324f'); gr.addColorStop(.68, '#565a74'); g.fillStyle = gr; g.fillRect(0, 0, 2048, 1024);
    for (let i = 0; i < 700; i++) { g.fillStyle = `rgba(255,250,235,${R() * .9})`; const s = R() < .04 ? 2.4 : 1.1; g.fillRect(R() * 2048, R() * 600, s, s); }
    const mx = 1380, my = 190; gr = g.createRadialGradient(mx, my, 20, mx, my, 260); gr.addColorStop(0, 'rgba(255,245,215,.55)'); gr.addColorStop(1, 'rgba(255,245,215,0)'); g.fillStyle = gr; g.fillRect(mx - 300, my - 200, 600, 520); g.fillStyle = '#fff6dc'; g.beginPath(); g.arc(mx, my, 40, 0, 7); g.fill(); g.fillStyle = 'rgba(200,185,150,.35)'; for (const [a, b, r] of [[-12, -8, 9], [10, 6, 12], [-4, 16, 7], [16, -14, 6]]) { g.beginPath(); g.arc(mx + a, my + b, r, 0, 7); g.fill(); }
    const hill = (y, amp, f, col, s) => { g.fillStyle = col; g.beginPath(); g.moveTo(0, 1024); for (let i = 0; i <= 2048; i += 8) g.lineTo(i, y + Math.sin(i * f + s) * amp + Math.sin(i * f * 2.7 + s * 2) * amp * .35); g.lineTo(2048, 1024); g.fill(); };
    const pine = (px, py, h, col, sn) => { for (let k = 0; k < 5; k++) { const t = k / 5, w = h * .30 * (1 - t * .8), y = py - h * t * .82; g.fillStyle = col; g.beginPath(); g.moveTo(px - w, y); g.lineTo(px, y - h * .34); g.lineTo(px + w, y); g.fill(); g.fillStyle = sn; g.beginPath(); g.moveTo(px - w * .55, y - h * .15); g.lineTo(px, y - h * .34); g.lineTo(px + w * .62, y - h * .13); g.lineTo(px + w * .1, y - h * .2); g.fill(); } };
    hill(670, 40, .004, '#4a5786', 1); for (let i = 0; i < 90; i++) pine(R() * 2048, 670 + R() * 40, 30 + R() * 26, '#1d2c4c', 'rgba(190,205,240,.5)'); hill(735, 26, .005, '#7f8fc0', 3);
    const house = (hx, hy, s) => { g.fillStyle = '#2b2536'; g.fillRect(hx, hy - 52 * s, 86 * s, 52 * s); g.fillStyle = '#dbe5fb'; g.beginPath(); g.moveTo(hx - 12 * s, hy - 50 * s); g.lineTo(hx + 43 * s, hy - 98 * s); g.lineTo(hx + 98 * s, hy - 50 * s); g.fill(); g.fillStyle = '#4a3d4c'; g.fillRect(hx + 62 * s, hy - 104 * s, 12 * s, 26 * s); for (const [a, b] of [[12, -40], [52, -40]]) { const G = g.createRadialGradient(hx + (a + 11) * s, hy + (b + 10) * s, 2, hx + (a + 11) * s, hy + (b + 10) * s, 60 * s); G.addColorStop(0, 'rgba(255,190,90,.55)'); G.addColorStop(1, 'rgba(255,190,90,0)'); g.fillStyle = G; g.fillRect(hx - 60 * s, hy - 110 * s, 220 * s, 180 * s); g.fillStyle = '#ffd07a'; g.fillRect(hx + a * s, hy + b * s, 22 * s, 20 * s); g.fillStyle = '#5a3a2a'; g.fillRect(hx + (a + 10) * s, hy + b * s, 2 * s, 20 * s); g.fillRect(hx + a * s, hy + (b + 9) * s, 22 * s, 2 * s); } };
    for (const [a, b, s] of [[300, 770, .8], [430, 785, .95], [760, 770, .75], [980, 790, 1.05], [1180, 775, .8], [1560, 790, 1], [1720, 775, .8]]) house(a, b, s); hill(815, 20, .006, '#aab8e2', 5); for (let i = 0; i < 26; i++) pine(R() * 2048, 850 + R() * 70, 90 + R() * 90, '#14223a', 'rgba(220,230,255,.85)'); hill(905, 18, .005, '#c9d5f5', 2);
    // shot like a real window: the village is out of focus
    const c2 = document.createElement('canvas'); c2.width = 512; c2.height = 256; const g2 = c2.getContext('2d'); g2.imageSmoothingQuality = 'high'; g2.drawImage(c, 0, 0, 512, 256); g2.globalAlpha = .5; for (const [a, b] of [[-1.5, 0], [1.5, 0], [0, -1.5], [0, 1.5]]) g2.drawImage(c2, a, b); g2.globalCompositeOperation = 'multiply'; g2.globalAlpha = .55; g2.fillStyle = '#7d86a8'; g2.fillRect(0, 0, 512, 256);
    const t = new THREE.CanvasTexture(c2); t.colorSpace = THREE.SRGBColorSpace; const m = this.skyM = new THREE.MeshBasicMaterial({ map: t }); m.color.setScalar(.85); const lawn = new THREE.Mesh(new THREE.PlaneGeometry(14, 8), new THREE.MeshBasicMaterial({ color: '#7f8aa8' })); lawn.rotation.x = -Math.PI / 2; lawn.rotation.z = Math.PI / 2; lawn.position.set(x + 4.2, -1.1, -(y0 + y1) / 2); this.scene.add(lawn); const p = new THREE.Mesh(new THREE.PlaneGeometry(14, 7), m); p.position.set(x + 5.5, 1.9, -(y0 + y1) / 2); p.rotation.y = -Math.PI / 2; this.scene.add(p);
    const n = 1100, a = new Float32Array(n * 4); for (let i = 0; i < n * 4; i++) a[i] = R(); const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3)); sg.setAttribute('s', new THREE.BufferAttribute(a, 4));
    this.snow = new THREE.Points(sg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: L.time, o: { value: new V3(x + .25, .4, -(y0 + y1) / 2) } }, vertexShader: `attribute vec4 s;uniform float t;uniform vec3 o;varying float a;void main(){vec3 p=o+vec3(s.x*4.2,mod(s.y*3.4-t*(.18+.22*s.w),3.4),(s.z-.5)*5.+sin(t*.6+s.w*20.)*.12);vec4 m=viewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=clamp((14.+18.*s.w)/-m.z,1.5,16.);a=.35+.6*s.w;}`, fragmentShader: `varying float a;void main(){float d=length(gl_PointCoord-.5);gl_FragColor=vec4(vec3(.85,.9,1.),smoothstep(.5,.1,d)*a);}` })); this.snow.frustumCulled = false; this.scene.add(this.snow);
    // fireworks
    const F = 7000; const dot = document.createElement('canvas'); dot.width = dot.height = 64; { const q = dot.getContext('2d'), h = q.createRadialGradient(32, 32, 0, 32, 32, 32); h.addColorStop(0, '#fff'); h.addColorStop(.18, 'rgba(255,255,255,.85)'); h.addColorStop(.45, 'rgba(255,255,255,.18)'); h.addColorStop(1, 'rgba(255,255,255,0)'); q.fillStyle = h; q.fillRect(0, 0, 64, 64); } this.fwN = F; this.fw = { p: new Float32Array(F * 3), v: new Float32Array(F * 3), c: new Float32Array(F * 3), l: new Float32Array(F), i: 0, rockets: [] }; const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.BufferAttribute(this.fw.p, 3)); fg.setAttribute('color', new THREE.BufferAttribute(this.fw.c, 3)); this.fwPts = new THREE.Points(fg, new THREE.PointsMaterial({ size: .085, map: new THREE.CanvasTexture(dot), vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })); this.fwPts.frustumCulled = false; this.fwPts.visible = false; this.fw.p.fill(-50); this.scene.add(this.fwPts); this.wc = new V3(x, (z0 + z1) / 2, -(y0 + y1) / 2);
  }
  firework(snd) { const w = this.wc; this.fw.rockets.push({ p: new V3(w.x + 2.4 + Math.random() * 2.2, .9, w.z + (Math.random() - .5) * 3.6), v: 1.6 + Math.random() * .5, t: .75 + Math.random() * .3, snd }); this.fwPts.visible = true; }
  burst(p) { const W = this.fw, hue = Math.random(), col = new THREE.Color().setHSL(hue, .9, .6), c2 = new THREE.Color().setHSL((hue + .15) % 1, .9, .65); const n = 420, sp = 1.15 + Math.random() * .75, cat = Math.random() < .35; for (let k = 0; k < n; k++) { const i = W.i = (W.i + 1) % this.fwN; W.p.set([p.x, p.y, p.z], i * 3); let v; if (cat) { const a = k / n * 6.283; let r = 1; const da = Math.abs(((a - .95 + Math.PI) % 6.283) - Math.PI), db = Math.abs(((a - 2.19 + Math.PI) % 6.283) - Math.PI); r += Math.max(0, .55 - Math.min(da, db) * 1.9); if (k % 9 === 0) { const e = k % 2 ? 1 : -1; v = [0, .22 + Math.random() * .1, e * .38]; } else v = [(Math.random() - .5) * .1, Math.sin(a) * r, Math.cos(a) * r]; } else { const u = Math.random() * 2 - 1, a = Math.random() * 6.283, s = Math.sqrt(1 - u * u); v = [s * Math.cos(a), u, s * Math.sin(a)]; } const j = cat ? 1 : .8 + Math.random() * .3; W.v.set(v.map(q => q * sp * j), i * 3); W.l[i] = 1; const c = Math.random() < .3 ? c2 : col; W.c.set([c.r * 5, c.g * 5, c.b * 5], i * 3); } L.flash.set(col.r, col.g, col.b).multiplyScalar(5); }
  // Framed pictures: painted winter scenes that get swapped for photos of the cats you find.
  frames() {
    this.pics = [[[-1.32, 1.75, -2.462], 0, .45, .45], [[-2.972, 1.55, 1.55], Math.PI / 2, .39, .51], [[-2.972, 1.62, 2.05], Math.PI / 2, .29, .37]].map(([p, ry, w, h], i) => {
      const c = document.createElement('canvas'); c.width = 384; c.height = Math.round(384 * h / w); paint(c, i); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
      const m = this.material('|#ffffff|0.45|0|0', 'dyn', this.shFor('pic' + i)); m.map = t; const e = new THREE.Mesh(new THREE.PlaneGeometry(w, h), m); e.position.set(...p); e.rotation.y = ry; this.scene.add(e); return { c, t, e, p: new V3(...p) };
    });
  }
  setPic(i, src) { const q = this.pics[i], x = q.c.getContext('2d'), W = q.c.width, H = q.c.height, k = Math.max((W - 36) / src.width, (H - 36) / src.height), w = (W - 36) / k, h = (H - 36) / k; x.fillStyle = '#efe7d6'; x.fillRect(0, 0, W, H); x.drawImage(src, (src.width - w) / 2, (src.height - h) / 2, w, h, 18, 18, W - 36, H - 36); q.t.needsUpdate = true; }
  setupEnv() { // one interior reflection capture
    const rt = new THREE.WebGLCubeRenderTarget(256, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter }), cc = new THREE.CubeCamera(.05, 30, rt); cc.position.set(0, 1.25, .1); const tm = this.r.toneMapping; this.r.toneMapping = THREE.NoToneMapping; L.env.value = 0; cc.update(this.r, this.scene); const pm = new THREE.PMREMGenerator(this.r); this.scene.environment = pm.fromCubemap(rt.texture).texture; L.env.value = 1; this.r.toneMapping = tm; rt.dispose();
  }
  // Bake SH probes per light group (dev only; result shipped as probes.json)
  // Indirect light comes from the cube render; direct light is added from the exact lamp list Blender baked, with ray-traced visibility.
  async bakeProbes(pts) {
    const lights = await fetch('assets/lights.json').then(r => r.json()), rc = new THREE.Raycaster(), rooms = []; this.room.traverse(m => m.isMesh && rooms.push(m));
    const samples = GROUPS.map(g => lights[g].flatMap(l => {
      if (l.k === 'P') return [{ p: b2t(l.p), w: l.e / (4 * Math.PI), c: l.c }];
      const o = [], m = l.m, N = 4, n = b2t([-m[2], -m[5], -m[8]]); for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) { const a = ((i + .5) / N - .5) * l.s[0], b = ((j + .5) / N - .5) * l.s[1]; o.push({ p: b2t([l.p[0] + m[0] * a + m[1] * b, l.p[1] + m[3] * a + m[4] * b, l.p[2] + m[6] * a + m[7] * b]), w: l.e / Math.PI / (N * N), c: l.c, n }); } return o;
    }));
    const direct = (p, g, sh) => { const d = new V3(), b = new Array(9).fill(0); let S = samples[g]; const k = S.length > 60 ? 3 : 1; S = S.filter((_, i) => i % k === 0); for (const s of S) { d.copy(s.p).sub(p); const r = Math.max(.12, d.length()); d.normalize(); let w = s.w * k / (r * r); if (s.n) w *= Math.max(0, -d.dot(s.n)); if (w < .002) continue; rc.set(p, d); rc.near = .06; rc.far = Math.max(.07, r - .26); if (rc.intersectObjects(rooms, false).length) continue; THREE.SphericalHarmonics3.getBasisAt(d, b); for (let q = 0; q < 9; q++) { sh[q].x += b[q] * w * s.c[0]; sh[q].y += b[q] * w * s.c[1]; sh[q].z += b[q] * w * s.c[2]; } } };
    const S = 24, rt = new THREE.WebGLCubeRenderTarget(S, { type: THREE.FloatType }), cc = new THREE.CubeCamera(.02, 30, rt); this.scene.add(cc); const out = []; const tm = this.r.toneMapping; this.r.toneMapping = THREE.NoToneMapping; const buf = new Float32Array(S * S * 4), keep = L.w.map(v => v.clone()); L.env.value = 0; const dirs = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]; const v = new V3(), b = new Array(9).fill(0);
    const hid = this.scene.children.filter(o => o !== this.room && !o.name.startsWith('fx_') && o !== cc && o.visible && !o.isCamera); hid.forEach(o => o.visible = false);
    for (const p of pts) { const gs = []; for (let g = 0; g < 4; g++) { L.w.forEach((w, i) => w.setScalar(i === g ? 1 : 0)); (this.shades || []).forEach(m => m.emissiveIntensity = 0); this.fireM.uniforms.k.value = 0; this.candM.uniforms.k.value = 0; this.bulbM.uniforms.on.value = 0; this.bulbM.uniforms.tr.value = 0; this.skyM.color.setScalar(0); this.star.material.emissiveIntensity = 0; cc.position.copy(p); cc.update(this.r, this.scene); const sh = Array.from({ length: 9 }, () => new V3()); let tw = 0; for (let f = 0; f < 6; f++) { this.r.readRenderTargetPixels(rt, 0, 0, S, S, buf, f); for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const u = -1 + (x + .5) * 2 / S, w = -1 + (y + .5) * 2 / S; switch (f) { case 0: v.set(1, -w, -u); break; case 1: v.set(-1, -w, u); break; case 2: v.set(u, 1, w); break; case 3: v.set(u, -1, -w); break; case 4: v.set(u, -w, 1); break; default: v.set(-u, -w, -1); } const ls = v.lengthSq(), wt = 4 / (Math.sqrt(ls) * ls); v.normalize(); tw += wt; THREE.SphericalHarmonics3.getBasisAt(v, b); const i = (y * S + x) * 4; for (let k = 0; k < 9; k++) { sh[k].x += buf[i] * b[k] * wt; sh[k].y += buf[i + 1] * b[k] * wt; sh[k].z += buf[i + 2] * b[k] * wt; } } } const nm = 4 * Math.PI / tw; sh.forEach(q => q.multiplyScalar(nm)); direct(p, g, sh); gs.push(sh.flatMap(q => [q.x, q.y, q.z].map(z => +z.toFixed(4)))); } out.push({ p: [p.x, p.y, p.z].map(a => +a.toFixed(3)), g: gs }); }
    L.w.forEach((w, i) => w.copy(keep[i])); L.env.value = 1; this.r.toneMapping = tm; this.scene.remove(cc); hid.forEach(o => o.visible = true); return out;
  }
  // blend nearest probes + current light weights into an SH set
  sampleSH(pos, out, only = -1) {
    const D = probes.data; for (const v of out) v.set(0, 0, 0); if (!D) { out[0].set(1.6, 1.3, 1.1); return; }
    let W = 0; const add = (P, w) => { for (let g = 0; g < 4; g++) { const a = P.g[g], lw = L.w[g]; for (let k = 0; k < 9; k++) { out[k].x += a[k * 3] * w * lw.x; out[k].y += a[k * 3 + 1] * w * lw.y; out[k].z += a[k * 3 + 2] * w * lw.z; } } W += w; };
    if (only >= 0) add(D[only], 1); else for (const P of D) { const dx = P.p[0] - pos.x, dy = (P.p[1] - pos.y) * .8, dz = P.p[2] - pos.z, d = dx * dx + dy * dy + dz * dz; if (d < 1.4) add(P, 1 / (d * d + .004)); }
    if (W) for (const v of out) v.multiplyScalar(1 / W); else out[0].set(1, .8, .6);
  }
  update(dt, t) {
    L.time.value = t; const fl = .86 + .10 * Math.sin(t * 7.3) * Math.sin(t * 3.1) + .09 * Math.sin(t * 13.7 + 1) * Math.sin(t * 5.3) + .05 * Math.sin(t * 23); const tw = .95 + .05 * Math.sin(t * 1.1);
    this.cur ||= [1, 1, 1, 1]; for (let g = 0; g < 4; g++) this.cur[g] += (L.target[g] - this.cur[g]) * (1 - Math.exp(-7 * dt)); const c = this.cur, b = L.base;
    L.w[0].setScalar(c[0] * b[0]); L.w[1].set(1.05, .80, .72).multiplyScalar(c[1] * b[1] * fl); L.w[2].setScalar(c[2] * b[2] * tw); L.w[3].setScalar(c[3] * b[3]).add(L.flash); L.flash.multiplyScalar(Math.exp(-2.6 * dt)); L.env.value = .12 + .88 * (c[0] * .6 + c[1] * .25 * fl + c[2] * .15);
    (this.shades || []).forEach(m => m.emissiveIntensity = m.userData.em * c[0]); this.fireM.uniforms.k.value = c[1]; this.candM.uniforms.k.value = Math.min(1, c[0] + .2); this.bulbM.uniforms.on.value = c[0]; this.bulbM.uniforms.tr.value = c[2]; this.star.material.emissiveIntensity = .1 + 1.6 * c[2]; this.pics.forEach((q, i) => this.sampleSH(q.p, this.shFor('pic' + i))); this.shake.value *= Math.exp(-1.8 * dt);
    const P = this.sparks.geometry.attributes.position; for (let i = 0; i < this.sparkL.length; i++) { this.sparkL[i] += dt * .9; if (this.sparkL[i] > 1.6 + (i % 5) * .3) { this.sparkL[i] = 0; this.sparkX[i] = (Math.random() - .5) * .4; } const l = this.sparkL[i]; P.setXYZ(i, this.f0.x + this.sparkX[i] + Math.sin(l * 9 + i) * .02, c[1] > .2 && l < 1 ? this.f0.y + .05 + l * .42 : -5, this.f0.z + .05 + Math.sin(i) * .08); } P.needsUpdate = true;
    if (this.fwPts.visible) { const W = this.fw; W.rockets = W.rockets.filter(r => { r.t -= dt; r.p.y += r.v * dt; const i = W.i = (W.i + 1) % this.fwN; W.p.set([r.p.x, r.p.y, r.p.z], i * 3); W.v.fill(0, i * 3, i * 3 + 3); W.l[i] = .45; W.c.set([4, 2.6, 1.2], i * 3); if (r.t <= 0) { this.burst(r.p); r.snd?.(); return false; } return true; }); const dr = Math.exp(-1.5 * dt); for (let i = 0; i < this.fwN; i++) if (W.l[i] > 0) { W.l[i] -= dt * .55; W.v[i * 3 + 1] -= .32 * dt; for (let k = 0; k < 3; k++) { W.v[i * 3 + k] *= dr; W.p[i * 3 + k] += W.v[i * 3 + k] * dt; W.c[i * 3 + k] *= Math.exp(-1.25 * dt); } if (W.l[i] <= 0) W.p[i * 3 + 1] = -50; } this.fwPts.geometry.attributes.position.needsUpdate = true; this.fwPts.geometry.attributes.color.needsUpdate = true; }
  }
}
// ---------- tiny static BVH ----------
export class BVH {
  constructor(meshes) {
    let n = 0; for (const m of meshes) n += m.geometry.index.count / 3; const T = this.T = new Float32Array(n * 9); let o = 0; const v = new V3();
    for (const m of meshes) { const p = m.geometry.attributes.position, ix = m.geometry.index; for (let i = 0; i < ix.count; i++) { v.fromBufferAttribute(p, ix.getX(i)).applyMatrix4(m.matrixWorld); T[o++] = v.x; T[o++] = v.y; T[o++] = v.z; } }
    const id = this.id = new Uint32Array(n), C = new Float32Array(n * 3); for (let i = 0; i < n; i++) { id[i] = i; for (let k = 0; k < 3; k++) C[i * 3 + k] = (T[i * 9 + k] + T[i * 9 + 3 + k] + T[i * 9 + 6 + k]) / 3; }
    const B = [], N = []; this.B = B; this.N = N;
    const build = (s, e) => { const me = N.length; N.push([s, e, -1, -1]); const b = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9], c = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]; for (let i = s; i < e; i++) { const t = id[i] * 9; for (let j = 0; j < 9; j += 3) for (let k = 0; k < 3; k++) { const x = T[t + j + k]; if (x < b[k]) b[k] = x; if (x > b[k + 3]) b[k + 3] = x; } for (let k = 0; k < 3; k++) { const x = C[id[i] * 3 + k]; if (x < c[k]) c[k] = x; if (x > c[k + 3]) c[k + 3] = x; } } B.push(b); if (e - s > 8) { const d = [c[3] - c[0], c[4] - c[1], c[5] - c[2]], a = d.indexOf(Math.max(...d)), m = (c[a] + c[a + 3]) / 2; let i = s, j = e - 1; while (i <= j) { if (C[id[i] * 3 + a] < m) i++; else { const q = id[i]; id[i] = id[j]; id[j--] = q; } } if (i === s || i === e) i = (s + e) >> 1; N[me][2] = build(s, i); N[me][3] = build(i, e); } return me; }; build(0, n);
  }
  ray(o, d, max = 50) { const T = this.T, inv = [1 / d.x, 1 / d.y, 1 / d.z], O = [o.x, o.y, o.z]; let best = max, tri = -1; const st = [0]; while (st.length) { const i = st.pop(), b = this.B[i]; let t0 = 0, t1 = best; for (let k = 0; k < 3; k++) { const a = (b[k] - O[k]) * inv[k], c = (b[k + 3] - O[k]) * inv[k]; t0 = Math.max(t0, Math.min(a, c)); t1 = Math.min(t1, Math.max(a, c)); } if (t0 > t1) continue; const [s, e, l, r] = this.N[i]; if (l >= 0) { st.push(l, r); continue; } for (let q = s; q < e; q++) { const t = this.id[q] * 9, ax = T[t], ay = T[t + 1], az = T[t + 2], e1x = T[t + 3] - ax, e1y = T[t + 4] - ay, e1z = T[t + 5] - az, e2x = T[t + 6] - ax, e2y = T[t + 7] - ay, e2z = T[t + 8] - az; const px = d.y * e2z - d.z * e2y, py = d.z * e2x - d.x * e2z, pz = d.x * e2y - d.y * e2x, det = e1x * px + e1y * py + e1z * pz; if (Math.abs(det) < 1e-12) continue; const f = 1 / det, sx = o.x - ax, sy = o.y - ay, sz = o.z - az, u = f * (sx * px + sy * py + sz * pz); if (u < 0 || u > 1) continue; const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x, v = f * (d.x * qx + d.y * qy + d.z * qz); if (v < 0 || u + v > 1) continue; const h = f * (e2x * qx + e2y * qy + e2z * qz); if (h > 1e-4 && h < best) { best = h; tri = t; } } } return tri < 0 ? null : { t: best, tri }; }
  sphere(c, r, out) { // deepest contact -> {d,n}
    const T = this.T, st = [0], tr = BVH.tr, q = BVH.q; let bd = r * r, hit = false; while (st.length) { const i = st.pop(), b = this.B[i]; if (c.x + r < b[0] || c.x - r > b[3] || c.y + r < b[1] || c.y - r > b[4] || c.z + r < b[2] || c.z - r > b[5]) continue; const [s, e, l, rr] = this.N[i]; if (l >= 0) { st.push(l, rr); continue; } for (let k = s; k < e; k++) { const t = this.id[k] * 9; tr.a.set(T[t], T[t + 1], T[t + 2]); tr.b.set(T[t + 3], T[t + 4], T[t + 5]); tr.c.set(T[t + 6], T[t + 7], T[t + 8]); tr.closestPointToPoint(c, q); const d = q.distanceToSquared(c); if (d < bd) { bd = d; hit = true; out.p.copy(q); } } } if (hit) { out.d = Math.sqrt(bd); out.n.copy(c).sub(out.p).normalize(); } return hit;
  }
}
BVH.tr = new THREE.Triangle(); BVH.q = new V3();

function paint(c, i) { // small oil-style winter landscapes
  const x = c.getContext('2d'), W = c.width, H = c.height; let sd = 7 + i * 31; const R = () => (sd = (sd * 16807) % 2147483647) / 2147483647; const P = [['#1c2c4c', '#6d7fa6', '#e6c9a8'], ['#3a4f6e', '#b9a7b0', '#f0c594'], ['#152238', '#43608a', '#a9bdd0']][i];
  const g = x.createLinearGradient(0, 0, 0, H * .7); P.forEach((q, k) => g.addColorStop(k / 2, q)); x.fillStyle = g; x.fillRect(0, 0, W, H); x.fillStyle = '#fbf0cf'; x.beginPath(); x.arc(W * (.7 - i * .2), H * .2, W * .06, 0, 7); x.fill();
  for (let l = 0; l < 4; l++) { const y0 = H * (.48 + l * .13), v = 205 + l * 14; x.fillStyle = `rgb(${v - 40 + l * 8},${v - 25 + l * 6},${v})`; x.beginPath(); x.moveTo(0, H); for (let a = 0; a <= W; a += 6) x.lineTo(a, y0 + Math.sin(a * .014 + l * 2.1 + i) * H * .04 + Math.sin(a * .037 + l) * H * .012); x.lineTo(W, H); x.fill();
    for (let t = 0; t < 7 - l; t++) { const tx = R() * W, th = H * (.07 + l * .045) * (.7 + R() * .6), ty = y0 + H * .03 + Math.sin(tx * .014 + l * 2.1 + i) * H * .04; for (let k = 0; k < 5; k++) { x.fillStyle = `rgb(${24 + l * 6 + k * 5},${52 + l * 4 + k * 6},${50 + k * 5})`; const yy = ty - th * k / 5, ww = th * .34 * (1 - k / 5.6); x.beginPath(); x.moveTo(tx - ww, yy); x.lineTo(tx, yy - th * .36); x.lineTo(tx + ww, yy); x.fill(); } } }
  if (i !== 2) { const hx = W * .3, hy = H * .74; x.fillStyle = '#6b3b2a'; x.fillRect(hx, hy, W * .2, H * .09); x.fillStyle = '#f4efe6'; x.beginPath(); x.moveTo(hx - 10, hy + 2); x.lineTo(hx + W * .1, hy - H * .08); x.lineTo(hx + W * .2 + 10, hy + 2); x.fill(); x.fillStyle = '#ffd277'; x.fillRect(hx + W * .04, hy + 10, W * .035, H * .035); x.fillRect(hx + W * .12, hy + 10, W * .035, H * .035); }
  for (let k = 0; k < 2600; k++) { x.globalAlpha = .07; x.fillStyle = R() < .5 ? '#fff' : '#1a1a2a'; x.fillRect(R() * W, R() * H, 2 + R() * 14, 1.5); } x.globalAlpha = 1;
}
