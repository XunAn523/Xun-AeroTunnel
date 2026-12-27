import * as T from 'three';
import {zonePlan} from './flow-zones.js';
import {fetchReplay} from './unsteady.js';
import {liveFlow} from './live-flow.js';
const kinds=['off','slice','speed','slow','reverse','curl','q','smoke'];
const fragmentShader=`
 precision highp sampler3D;
 uniform sampler3D velocity,aux;
 uniform int mode,axis;
 uniform float location3,threshold,reference,alpha;
 uniform vec3 low,span;
 varying vec3 world;
 vec3 ramp(float t){
   return mix(mix(vec3(.91,.22,.08),vec3(.96,.74,.18),smoothstep(0.,.6,t)),
              mix(vec3(.05,.66,.71),vec3(.1,.18,.65),smoothstep(.92,1.35,t)),smoothstep(.55,.99,t));
 }
 void main(){
   vec3 ray=normalize(world-cameraPosition);
   vec3 a=(low-cameraPosition)/ray,b=(low+span-cameraPosition)/ray;
   vec3 near3=min(a,b),far3=max(a,b);
   float start=max(0.,max(near3.x,max(near3.y,near3.z)));
   float finish=min(far3.x,min(far3.y,far3.z));
   if(finish<=start)discard;
   float stepLen=length(span)/200.;
   bool slice=mode==1;
   if(slice){
     float t=(low[axis]+span[axis]*location3-cameraPosition[axis])/ray[axis];
     if(t<start||t>finish||abs(ray[axis])<1e-6)discard;
     start=t;
   }
   vec4 color=vec4(0.);float first=-1.;
   for(int i=0;i<205;i++){
     float t=start+float(i)*stepLen;
     if(t>finish||(slice&&i>0))break;
     vec3 p=(cameraPosition+ray*t-low)/span;
     vec4 v=texture(velocity,p);
     if(v.w<.997)continue;
     float speed=length(v.xyz)/reference;
     float s=speed;
     if(mode==4)s=v.x/reference;
     if(mode>=5){vec2 u=texture(aux,p).rg;s=mode==5?u.x:u.y;}
     if(mode==3&&s>threshold)continue;
     if(mode==4&&s>=0.)continue;
     if(mode>=5&&s<threshold)continue;
     if(mode>=3&&i>0){
       float l=t-stepLen,h=t;
       for(int j=0;j<5;j++){
         float mid=.5*(l+h);
         vec3 m=(cameraPosition+ray*mid-low)/span;
         vec4 u=texture(velocity,m);
         vec2 auxV=texture(aux,m).rg;
         float value=mode==3?length(u.xyz)/reference:mode==4?u.x/reference:mode==5?auxV.x:auxV.y;
         if(u.w>=.997&&(mode==3?value<=threshold:mode==4?value<0.:value>=threshold)){h=mid;s=value;}else l=mid;
       }
       t=h;
       if(mode==3)speed=s;
     }
     vec3 c=mode==4?vec3(.94,.12,.24):mode>=5?ramp(1.4-0.48*s/max(threshold,.001)):ramp(speed);
     float opacity=mode==2?clamp(abs(speed-1.)*.14,0.,.22):1.;
     if(opacity<.006)continue;
     if(first<0.)first=t;
     color+=(1.-color.a)*vec4(c,1.)*opacity;
     if(color.a>.98)break;
   }
   vec3 hit=cameraPosition+ray*first;
   vec3 normal=normalize(cross(dFdx(hit),dFdy(hit))+vec3(0.,0.,.00000001));
   if(first<0.)discard;
   if(mode>=3)color.rgb*=.65+.35*abs(dot(normal,normalize(vec3(.2,.4,1.))));
   vec4 clip=projectionMatrix*viewMatrix*vec4(cameraPosition+ray*first,1.);
   gl_FragDepth=clip.z/clip.w*.5+.5;
   gl_FragColor=vec4(color.rgb/max(.001,color.a),alpha*color.a);
 }`;
function texture(a,dims,format,linear){
 const tex=new T.Data3DTexture(a,...dims);
 tex.format=format;tex.type=T.FloatType;
 tex.minFilter=tex.magFilter=linear?T.LinearFilter:T.NearestFilter;
 tex.unpackAlignment=1;tex.needsUpdate=true;return tex
}
export function fieldView(scene,renderer,invalidate,preview,stage,cam,geo){
 let realtime,creating,disposeTimer,plan,replay;
 const running=()=>current==='smoke';
 function jet(x){
    const [lo,hi]=meta.bounds,span=hi.map((n,i)=>n-lo[i]);
    const p=x.origin||[.067,.5,.36];
    if(x.anchor&&meta.body){
      const [a,b]=meta.body,[front,rear]=meta.axles;
      const world={nose:[a[0]-.12*meta.length_m,0,b[2]*.55],under:[a[0]-.07*meta.length_m,0,Math.max(.035,a[2]*.55)],
        wheel:[front[0]-.6,front[1],front[2]],back:[rear[0],rear[1],rear[2]+.4],
        wing:[b[0]-.23*meta.length_m,0,b[2]*1.05]}[x.anchor];
      if(world)world.forEach((v,i)=>p[i]=(v-lo[i])/span[i])
    }
    return {...x,origin:lo.map((a,i)=>a+span[i]*Math.min(.99,Math.max(.01,p[i]))),
       radius:x.radius||.25,decay:x.decay??1.8}
 }
 const id=new URLSearchParams(location.search).get('id');
 let mesh,meta,velocity,loading,revision=0,current='off';
 async function load(live){
   const res=await fetch('/api/gpu/volume/'+encodeURIComponent(id)+(live?'?cached=true':''));
   if(!res.ok)throw Error((await res.json()).detail||'缺少归档三维场');
   const m=JSON.parse(res.headers.get('X-Field'));
   const raw=new Float32Array(await res.arrayBuffer()),n=m.dims.reduce((a,b)=>a*b,1);
   if(m.run!==id||raw.length!==6*n||!(m.speed>0))throw Error('速度场版本不符');
   velocity=new Float32Array(4*n);const vorticity=new Float32Array(2*n);
   for(let i=0;i<n;i++){
     for(let j=0;j<4;j++)velocity[i*4+j]=raw[i*6+j];
     vorticity[i*2]=raw[i*6+4];vorticity[i*2+1]=raw[i*6+5]
   }
   const lo=new T.Vector3(...m.bounds[0]),size=new T.Vector3(...m.bounds[1]).sub(lo);
   const linear=renderer.extensions.has('OES_texture_float_linear');
   const uniforms={mode:0,axis:0,location3:.5,threshold:.7,reference:m.speed,alpha:.65,low:lo,span:size,
      velocity:texture(velocity,m.dims,T.RGBAFormat,linear),aux:texture(vorticity,m.dims,T.RGFormat,linear)};
   const mat=new T.ShaderMaterial({side:T.BackSide,transparent:true,depthWrite:false,
     uniforms:Object.fromEntries(Object.entries(uniforms).map(([k,value])=>[k,{value}])),
     vertexShader:`varying vec3 world;void main(){world=(modelMatrix*vec4(position,1.)).xyz;gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);}`,
     fragmentShader:'uniform mat4 projectionMatrix;\n'+fragmentShader});
   mesh=new T.Mesh(new T.BoxGeometry(size.x,size.y,size.z),mat);
   mesh.position.copy(lo).addScaledVector(size,.5);mesh.visible=false;scene.add(mesh);
   meta=m;
   if(m.body)plan=zonePlan(m,geo.attributes.position.array)
 }
 function releaseIdle(){
   clearTimeout(disposeTimer);
   if(realtime)disposeTimer=setTimeout(()=>{if(!running()){realtime?.dispose();realtime=creating=replay=null}},30000);
 }
 function hide(){
   revision++;current='off';stage.classList.remove('liveZones');
   realtime?.hide();releaseIdle();
   if(mesh)mesh.visible=false;
   invalidate()
 }
 async function show(options){
   const {mode,axis=0,position=.5,threshold=.75,opacity=.72}=options;
   hide();if(mode==='off')return '';
   if(!id||preview||!kinds.includes(mode)||document.querySelector('#viewport.live'))throw Error('请切换至已求解的车型和方案');
   const ticket=revision;
   if(!meta)await (loading??=load(mode==='smoke').catch(e=>{loading=null;throw e}));
   if(ticket!==revision)return '';
   if(mode==='smoke'){
     if(!realtime)await (creating??=liveFlow(meta,velocity,stage,cam,geo).then(r=>{realtime=r;releaseIdle()}).catch(e=>{creating=null;throw e}));
     if(ticket!==revision)return '';
     const config=jet({source:'steady',...options,opacity});
     if(config.source!=='steady'){
       if(!['replay','gpu'].includes(config.source))throw Error('未知流场来源');
       await realtime.prepareSource();
       if(ticket!==revision)return '';
       if(config.source==='replay'){
         config.sequence=await (replay??=fetchReplay(id,meta).catch(e=>{replay=null;throw e}));
         if(ticket!==revision)return ''
       }
     }
     if(config.shape==='zones'){
       if(!plan)throw Error('缺少车身包络，请选择手动喷口');
       config.plan=options.plan||plan;
       stage.classList.add('liveZones');
       clearTimeout(disposeTimer);
       realtime.set(config);current=mode;invalidate();
       const dz=(meta.bounds[1][2]-meta.bounds[0][2])/meta.dims[2];
       const [lo,hi]=meta.bounds;
       return '自适应入口 '+(hi[1]-lo[1]).toFixed(2)+' × '+(hi[2]-lo[2]).toFixed(2)+' m'+
          (meta.wing?'':' · 尾翼区为车尾上沿参照')+
          (meta.body[0][2]<3*dz?' · 车底展示网格不足 3 层，仅供观察':'')
     }
     const index=config.origin.map((p,i)=>Math.floor((p-meta.bounds[0][i])/(meta.bounds[1][i]-meta.bounds[0][i])*meta.dims[i]));
     const offset=((index[2]*meta.dims[1]+index[1])*meta.dims[0]+index[0])*4;
     const open=velocity[offset+3]>.997;
     let filled=0,all=0;
     const [x,y,z]=index;
     for(let i=-2;i<=2;i++)for(let j=-2;j<=2;j++){
       const u=y+i,v=z+j;if(u<0||u>=meta.dims[1]||v<0||v>=meta.dims[2])continue;
       all++;if(velocity[4*((v*meta.dims[1]+u)*meta.dims[0]+x)+3]>.997)filled++
     }
     const local=Math.hypot(...velocity.subarray(offset,offset+3));
     clearTimeout(disposeTimer);
     realtime.set(config);current=mode;invalidate();
     const dz=(meta.bounds[1][2]-meta.bounds[0][2])/meta.dims[2];
     return (config.anchor==='wing'&&!meta.wing?'未装尾翼，使用车尾上沿 · ':'')+
       (config.anchor==='under'&&meta.body?.[0][2]<3*dz?'底部不足 3 层展示网格 · ':'')+
       '邻域有效 '+Math.round(100*filled/all)+'% · 喷口 '+config.origin.map(n=>n.toFixed(2)).join(' / ')+' m'+(open?' · 近邻 '+local.toFixed(1)+' m/s':' · 中心落在无效区，请调整位置')
   }
   const u=mesh.material.uniforms;
   u.mode.value=kinds.indexOf(mode);u.axis.value=axis;u.threshold.value=threshold;
   u.location3.value=position;u.alpha.value=opacity;mesh.visible=true
   current=mode;invalidate();
   const coord=meta.bounds[0][axis]*(1-position)+meta.bounds[1][axis]*position;
   return (mode==='slice'?'XYZ'[axis]+' = '+coord.toFixed(2)+' m · ':'')+meta.dims.join(' × ')+' · 末步稳态场'
 }
 return {hide,show,velocitySnapshot:()=>realtime?.velocitySnapshot(),wakeSnapshot:(fine=false)=>realtime?.wakeSnapshot(fine),plan:()=>plan,
   async prepare(){if(!meta&&!preview&&id)await (loading??=load(true).catch(e=>{loading=null;throw e}));return plan},
   filter(mask){if(running())realtime.filter(mask)},
   bounds:()=>meta?.bounds,playing:()=>!!realtime?.playing(),
   reset(){realtime?.reset();invalidate()},live:()=>realtime?.stats(),dynamic:running,
   advance(t,input){if(running())return realtime?.frame(t,1,false,input)},
   recover(){realtime?.dispose();realtime=creating=null;hide()},
   frame(t,rate){if(running())realtime?.frame(t,rate,realtime.external())},
   snapshot:()=>realtime?.snapshot(),blend(canvas){
     if(!running()||!realtime?.stats().running)return canvas;
     realtime.snapshot();
     const out=document.createElement('canvas');out.width=canvas.width;out.height=canvas.height;
     const ctx=out.getContext('2d');ctx.drawImage(canvas,0,0);ctx.drawImage(realtime.canvas,0,0,out.width,out.height);return out
   },state:()=>current}
}
