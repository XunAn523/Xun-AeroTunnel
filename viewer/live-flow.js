// GPU-resident tracers and a passive scalar transported by the archived velocity.
// No velocity feedback. WebGPU draws against its own matching car depth prepass.
import {Matrix4} from 'three';
const common=`
struct Frame {
  vp:mat4x4f, inv:mat4x4f, eye:vec4f, lo:vec4f, span:vec4f,
  jet:vec4f, params:vec4f, opts:vec4f, pixels:vec4f
}
@group(0) @binding(0) var<uniform> f:Frame;
@group(0) @binding(1) var vel:texture_3d<f32>;
@group(0) @binding(2) var lin:sampler;
fn uv(p:vec3f)->vec3f{return (p-f.lo.xyz)/f.span.xyz;}
fn inside(p:vec3f)->bool{return all(p>=vec3f(0.))&&all(p<=vec3f(1.));}
fn flow(p:vec3f)->vec4f{
 let q=uv(p);
 if(!inside(q)){return vec4f(0.);}
 return textureSampleLevel(vel,lin,q,0.);
}
fn clip(p:vec3f)->vec4f{
 let h=f.vp*vec4f(p,1.);
 return vec4f(h.xy,.5*(h.z+h.w),h.w);
}
fn atDepth(ndc:vec2f,z:f32)->vec3f{
 let h=f.inv*vec4f(ndc,2.*z-1.,1.);
 return h.xyz/h.w;
}
fn tint(speed:f32)->vec3f{
 let cool=mix(vec3f(.06,.28,.82),vec3f(.04,.68,.69),smoothstep(.2,.97,speed));
 return mix(cool,vec3f(1.,.37,.055),smoothstep(.98,1.24,speed));
}
`;
const tracers=`
struct Drop {p:vec4f, tail:vec4f}
@group(0) @binding(3) var<storage,read_write> particles:array<Drop>;
fn rnd(key:u32)->f32{
 var x=key*747796405u+2891336453u;
 x=((x>>((x>>28u)+4u))^x)*277803737u;
 return f32((x>>22u)^x)/4294967296.;
}
@compute @workgroup_size(128)
fn transportDrops(@builtin(global_invocation_id) id:vec3u){
 let i=id.x;
 if(i>=u32(f.opts.w)){return;}
 let dt=f.params.x;
 let d=particles[i];
 let seed=i+u32(f.params.z)*108241u;
 let life=f.span.x/f.params.y;
 var age=d.p.w;
 var p=d.p.xyz;
 if(f.params.w>0.5||age<=0.||age>life*1.55){
   let theta=rnd(seed+324u)*6.283185;
   let disk=sqrt(rnd(seed+328u))*vec2f(cos(theta),sin(theta));
   var source=f.jet.xyz;
   if(f.opts.x==1.){
     source.y+=f.jet.w*f.span.y*(rnd(seed+972u)-.5)*2.;
     source.z+=f.jet.w*0.72*(rnd(seed+783u)-.5);
   }else{source+=vec3f(0.,disk*f.jet.w);if(f.opts.x==2.){source.z+=(f32(i%5u)-2.)*f.span.z*.137;}}
   if(f.params.w>0.5){
     age=-rnd(i+721u)*life*.82;
   }else if(age<0.){
     age+=dt;
   }else{age=dt;}
   particles[i]=Drop(vec4f(source,age),vec4f(source,0.));
   return;
 }
 let u=flow(p);
 let mid=flow(p+.5*dt*u.xyz);
 let next=p+dt*mid.xyz;
 if(min(min(u.w,mid.w),flow(next).w)<.997||length(mid.xyz)<.01){
   particles[i]=Drop(vec4f(0.),vec4f(0.));return;
 }
 particles[i]=Drop(vec4f(next,age+dt),vec4f(p,length(mid.xyz)/f.params.y));
}`;
const streaks=`
struct Drop {p:vec4f, tail:vec4f}
@group(0) @binding(1) var<storage,read> particles:array<Drop>;
struct Line {@builtin(position) pos:vec4f, @location(0) speed:f32, @location(1) fade:f32}
@vertex fn streak(@builtin(vertex_index) k:u32,@builtin(instance_index) i:u32)->Line{
 let d=particles[i];
 if(d.p.w<=0. || d.tail.w<=0.){return Line(vec4f(2.,2.,2.,1.),0.,0.);}
 let h=clip(d.p.xyz);let t=clip(d.tail.xyz);
 let diff=(h.xy/h.w-t.xy/t.w)*f.pixels.xy;
 let normal=vec2f(-diff.y,diff.x)/max(.05,length(diff));
 let side=select(-1.,1.,(k&1u)==1u);
 let s=select(t,h,k>=2u);
 let offset=normal*side*f.pixels.z/f.pixels.xy*s.w;
 return Line(s+vec4f(offset,0.,0.),d.tail.w,select(.25,1.,k>=2u));
}
@fragment fn frag(in:Line)->@location(0) vec4f{
 let a=clamp(f.opts.y*in.fade*sqrt(52000./f.opts.w),0.,.92);
 return vec4f(tint(in.speed)*a,a);
}`;
const transport=`
@group(0) @binding(3) var before:texture_3d<f32>;
@group(0) @binding(4) var after:texture_storage_3d<rgba16float,write>;
@compute @workgroup_size(8,4,4)
fn advect(@builtin(global_invocation_id) i:vec3u){
 let dim=textureDimensions(after);
 if(any(i>=dim)){return;}
 let cell=f.span.xyz/vec3f(dim);
 let q=(vec3f(i)+.5)/vec3f(dim);
 let p=f.lo.xyz+q*f.span.xyz;
 let dt=f.params.x;
 let v=flow(p);
 let halfV=flow(p-.5*dt*v.xyz);
 let prev=p-dt*halfV.xyz;
 var a=0.;
 if(f.params.w<.5 && min(halfV.w,flow(prev).w)>.997){
    a=textureSampleLevel(before,lin,uv(prev),0.).x*exp(-dt*f.opts.z);
 }
 let rel=p-f.jet.xyz;
 let r=max(f.jet.w,cell.z*.68);
 var radius=length(rel.yz)/r;
 if(f.opts.x==2.){
   let pitch=f.span.z*.137;
   let shift=clamp(round(rel.z/pitch),-2.,2.);
   radius=length(vec2f(rel.y,rel.z-pitch*shift))/r;
 }
 if(f.opts.x==1.){
   radius=length(vec2f(rel.y/(f.jet.w*f.span.y),rel.z/max(.065,f.jet.w*.36)));
 }
 // Pulse the injected tracer concentration, leaving the archived velocity unmodified.
 let pulse=.72+.28*cos(78.539816*f.eye.w);
 let jet=pulse*exp(-1.9*radius*radius)*smoothstep(0.,.7,1.-abs(rel.x)/max(1.45*cell.x,dt*f.params.y));
 a=select(0.,max(a,jet),v.w>.997);
 textureStore(after,i,vec4f(a,0.,0.,0.));
}`;
const fog=`
@group(0) @binding(3) var smoke:texture_3d<f32>;
@group(0) @binding(4) var wall:texture_depth_2d;
@vertex fn fullscreen(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{
 return vec4f(select(-1.,3.,i==1u),select(-1.,3.,i==2u),0.,1.);
}
@fragment fn shade(@builtin(position) h:vec4f)->@location(0) vec4f{
 let xy=h.xy/f.pixels.xy*vec2f(2.,-2.)+vec2f(-1.,1.);
 let eye=f.eye.xyz;
 let dir=normalize(atDepth(xy,.5)-eye);
 let maxZ=textureLoad(wall,vec2i(h.xy),0);
 let a=(f.lo.xyz-eye)/dir;let b=(f.lo.xyz+f.span.xyz-eye)/dir;
 let n=min(a,b);let m=max(a,b);
 let start=max(0.,max(n.x,max(n.y,n.z)));
 let stop=min(length(atDepth(xy,maxZ)-eye),min(m.x,min(m.y,m.z)));
 if(stop<=start){discard;}
 let step=max((stop-start)/180.,f.span.x/310.);
 var c=vec4f(0.);
 for(var j=0;j<182;j++){
    let s=start+(f32(j)+.5)*step;
    if(s>=stop||c.a>.98){break;}
    let q=uv(eye+s*dir);
    let rho=textureSampleLevel(smoke,lin,q,0.).x;
    if(rho<.001){continue;}
    let u=textureSampleLevel(vel,lin,q,0.);
    if(u.w<.997){continue;}
    let alpha=1.-exp(-rho*f.opts.y*12.*step);
    let dye=mix(tint(length(u.xyz)/f.params.y),vec3f(.78,.89,.96),.16);
    c+=(1.-c.a)*vec4f(dye,1.)*alpha;
 }
 return c;
}`;
const depthCode='@vertex fn car(@location(0) p:vec3f)->@builtin(position) vec4f{return clip(p);}';
const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
export async function liveFlow(meta,velocity,stage,cam,geo){
 if(!navigator.gpu)throw Error('实时输运需要 WebGPU，可切换到静态流线');
 const ad=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
 if(!ad||ad.info?.isFallbackAdapter)throw Error('需要硬件 WebGPU 适配器');
 const device=await ad.requestDevice();
 const [nx,ny,nz]=meta.dims,[lo,hi]=meta.bounds,span=lo.map((x,i)=>hi[i]-x);
 const canvas=document.createElement('canvas');
 canvas.className='xaFlow';canvas.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;display:none';
 const context=canvas.getContext('webgpu'),format=navigator.gpu.getPreferredCanvasFormat();
 context.configure({device,format,alphaMode:'premultiplied'});
 let error='',disposed=false,running=false;
 function fail(s){if(disposed)return;error=s;running=false;canvas.style.display='none';}
 device.onuncapturederror=e=>fail(e.error.message);
 device.lost.then(()=>fail('WebGPU 设备已断开，请重新加载算例'));
 const queue=device.queue,B=GPUBufferUsage,T=GPUTextureUsage;
 function buffer(len,flags,data){
   const b=device.createBuffer({size:len,usage:flags|B.COPY_DST});
   if(data)queue.writeBuffer(b,0,data);
   return b
 }
 const un=buffer(64*4,B.UNIFORM);
 const xyz=geo.attributes.position.array,idx=geo.index.array;
 const pos=buffer(xyz.byteLength,B.VERTEX,xyz),index=buffer(idx.byteLength,B.INDEX,idx);
 const linear=device.createSampler({magFilter:'linear',minFilter:'linear'});
 const tex=usage=>device.createTexture({size:meta.dims,dimension:'3d',format:'rgba16float',usage});
 const vel=tex(T.TEXTURE_BINDING|T.COPY_DST);
 const packed=new Uint16Array(velocity.length);
 for(let i=0;i<velocity.length;i++)packed[i]=half(velocity[i]);
 queue.writeTexture({texture:vel},packed,{bytesPerRow:nx*8,rowsPerImage:ny},meta.dims);
 const smoke=[0,1].map(()=>tex(T.TEXTURE_BINDING|T.STORAGE_BINDING));
 const modules=new Map();
 const mod=code=>modules.get(code);
 for(const code of [tracers,transport,depthCode,streaks,fog]){
   const module=device.createShaderModule({code:common+code});
   const info=await module.getCompilationInfo();
   const bad=info.messages.find(m=>m.type==='error');
   if(bad){disposed=true;device.destroy();throw Error('WGSL '+bad.lineNum+' '+bad.message)}
   modules.set(code,module)
 }
 const calc=(code,entryPoint)=>device.createComputePipelineAsync({layout:'auto',compute:{module:mod(code),entryPoint}});
 const blend={srcFactor:'one',dstFactor:'one-minus-src-alpha',operation:'add'};
 function paint(code,vertex,fragment){
   const module=mod(code);
   return device.createRenderPipelineAsync({layout:'auto',vertex:{module,entryPoint:vertex,
      buffers:!fragment?[{arrayStride:12,attributes:[{shaderLocation:0,format:'float32x3',offset:0}]}]:[]},
      primitive:{topology:vertex==='streak'?'triangle-strip':'triangle-list'},
      depthStencil:vertex==='fullscreen'?undefined:{format:'depth32float',depthWriteEnabled:!fragment,depthCompare:'less-equal'},
      fragment:fragment?{module,entryPoint:fragment,targets:[{format,blend:{color:blend,alpha:blend}}]}:undefined})
 }
 let move,advect,car,lines,march;
 try{[move,advect,car,lines,march]=await Promise.all([calc(tracers,'transportDrops'),calc(transport,'advect'),
    paint(depthCode,'car'),paint(streaks,'streak','frag'),paint(fog,'fullscreen','shade')])}
 catch(e){disposed=true;device.destroy();throw e}
 const group=(pipe,resources)=>device.createBindGroup({layout:pipe.getBindGroupLayout(0),entries:resources.map((resource,binding)=>({resource,binding}))});
 const uniform={buffer:un},shared=[uniform,vel.createView(),linear];
 const body=group(car,[uniform]),cloud=[0,1].map(i=>group(advect,[...shared,smoke[i].createView(),smoke[1-i].createView()]));
 let fogGroups,depth,points,pointGroup,lineGroup,config,step=0,side=0,clock=0,last=0,quality=1,slow=0,good=0,count=0;
 const values=new Float32Array(64),vp=new Matrix4(),inv=new Matrix4();
 stage.append(canvas);
 function allocate(n){
   if(!points||points.size!==n*32){
     points?.destroy();points=buffer(n*32,B.STORAGE|B.COPY_SRC);
     pointGroup=group(move,[...shared,{buffer:points}]);lineGroup=group(lines,[uniform,{buffer:points}])
   }
 }
 function reset(){step=0;side=0;last=0;clock=0;slow=good=0}
 function set(next){
   if(error)throw Error(error);
   if(!next.origin.every(Number.isFinite))throw Error('喷口坐标无效');
   const n=clamp(Math.round(next.count||131072),8192,1048576);
   const key=JSON.stringify([next.mode,next.origin,next.radius,next.shape,n]);
   if(key!==config?.key){reset();quality=1}
   config={...next,key,count:n};
   if(next.mode==='tracers')allocate(n);
   else if(points){points.destroy();points=pointGroup=lineGroup=null}
   running=true;canvas.style.display='block';
 }
 function hide(){running=false;last=0;canvas.style.display='none'}
 function size(){
   const scale=Math.min(devicePixelRatio,1.35)*quality*(config.mode==='smoke'?.8:1);
   const w=Math.max(1,Math.round(stage.clientWidth*scale)),h=Math.max(1,Math.round(stage.clientHeight*scale));
   if(depth&&w===canvas.width&&h===canvas.height)return;
   canvas.width=w;canvas.height=h;depth?.destroy();
   depth=device.createTexture({size:[w,h],format:'depth32float',usage:T.RENDER_ATTACHMENT|T.TEXTURE_BINDING});
   fogGroups=smoke.map(t=>group(march,[...shared,t.createView(),depth.createView()]));
 }
 function frame(t,rate,still=false){
   if(!running||disposed||!stage.clientWidth||!stage.clientHeight)return;
   const dtMs=last?t-last:16.67;if(!still)last=t;
   if(!config.paused&&!still){
     slow=dtMs>43?slow+1:0;good=dtMs<21?good+1:0;
     if(slow>=12&&quality>.55){quality=Math.max(.55,quality-.15);slow=0}
     if(good>=120&&quality<1){quality=Math.min(1,quality+.15);good=0}
   }
   size();cam.updateMatrixWorld();
   vp.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse);inv.copy(vp).invert();
   const {origin,radius,opacity,shape,decay,mode,paused}=config;
   const dt=Math.min(.95*span[0]/nx/meta.speed,clamp(dtMs,1,55)*(config.rate||rate)/20000);
   const traces=mode==='tracers';
   count=traces?Math.floor(config.count*quality*quality):0;
   values.set(vp.elements);values.set(inv.elements,16);
   values.set([...cam.position.toArray(),clock,...lo,0,...span,0,...origin,radius,dt,meta.speed,step,step===0?1:0,
      shape==='sheet'?1:shape==='rake'?2:0,opacity,decay,count,canvas.width,canvas.height,Math.max(1,1.25*quality),0],32);
   queue.writeBuffer(un,0,values);
   const enc=device.createCommandEncoder();
   if((!paused&&!still)||!step){
      const calc=enc.beginComputePass();
      calc.setPipeline(traces?move:advect);calc.setBindGroup(0,traces?pointGroup:cloud[side]);
      if(traces)calc.dispatchWorkgroups(Math.ceil(count/128));
      else{calc.dispatchWorkgroups(Math.ceil(nx/8),Math.ceil(ny/4),Math.ceil(nz/4));side=1-side}
      calc.end();step++;clock+=dt;
   }
   const z=depth.createView(),pass=enc.beginRenderPass({colorAttachments:[],depthStencilAttachment:{view:z,depthClearValue:1,depthLoadOp:'clear',depthStoreOp:'store'}});
   pass.setPipeline(car);pass.setBindGroup(0,body);pass.setVertexBuffer(0,pos);pass.setIndexBuffer(index,'uint32');pass.drawIndexed(idx.length);pass.end();
   const paint=enc.beginRenderPass({colorAttachments:[{view:context.getCurrentTexture().createView(),loadOp:'clear',storeOp:'store',clearValue:[0,0,0,0]}],
     depthStencilAttachment:traces?{view:z,depthLoadOp:'load',depthStoreOp:'store'}:undefined});
   paint.setPipeline(traces?lines:march);paint.setBindGroup(0,traces?lineGroup:fogGroups[side]);
   if(traces)paint.draw(4,count);else paint.draw(3);
   paint.end();queue.submit([enc.finish()]);
 }
 function dispose(){if(disposed)return;disposed=true;hide();window.removeEventListener('pagehide',dispose);canvas.remove();device.destroy()}
 window.addEventListener('pagehide',dispose,{once:true});
 return {frame,hide,set,reset,dispose,canvas,snapshot(){frame(performance.now(),1,true);return canvas},playing:()=>running&&!config?.paused,stats:()=>({running,error,step,clock,count,quality,device:ad.info?.description||ad.info?.vendor})}
}
// Velocity range is small. Saturate finite values and preserve the fluid mask.
const bits=new Float32Array(1),raw=new Uint32Array(bits.buffer);
function half(x){
 if(!Number.isFinite(x)||Math.abs(x)<.00006103515625)return 0;
 bits[0]=Math.min(65504,Math.max(-65504,x));
 const b=raw[0];return ((b>>>16)&32768)|((((b>>>23)&255)-112)<<10)+(((b&8388607)+4096)>>>13)
}
