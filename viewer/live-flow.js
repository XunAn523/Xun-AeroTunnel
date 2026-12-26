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
fn blockId(b:vec3u,dim:vec3u)->u32{
 let blocks=(dim+vec3u(7,3,3))/vec3u(8,4,4);
 return b.x+blocks.x*(b.y+blocks.y*b.z);
}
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
@group(0) @binding(5) var<storage,read_write> filled:array<atomic<u32>>;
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
 if(f.pixels.w>0. && a>.00085){
   // Include the one-voxel interpolation halo even at block edges.
   let mn=(max(i,vec3u(1))-vec3u(1))/vec3u(8,4,4);
   let mx=min(i+vec3u(1),dim-vec3u(1))/vec3u(8,4,4);
   for(var z=mn.z;z<=mx.z;z++){for(var y=mn.y;y<=mx.y;y++){for(var x=mn.x;x<=mx.x;x++){
     atomicStore(&filled[blockId(vec3u(x,y,z),dim)],1u);
   }}}
 }
}`;
const fog=`
@group(0) @binding(3) var smoke:texture_3d<f32>;
@group(0) @binding(4) var wall:texture_depth_2d;
@group(0) @binding(5) var<storage,read> filled:array<u32>;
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
 let stepSign=select(vec3f(0.),vec3f(1.),dir>vec3f(0.));
 let blockSize=vec3f(8.,4.,4.)/vec3f(textureDimensions(smoke));
 var c=vec4f(0.);
 for(var j=0;j<182;j++){
    let s=start+(f32(j)+.5)*step;
    if(s>=stop||c.a>.98){break;}
    let q=uv(eye+s*dir);
    if(f.pixels.w>0.){
      let dim=textureDimensions(smoke);
      let b=min(vec3u(max(q,vec3f(0.))*vec3f(dim)),dim-vec3u(1))/vec3u(8,4,4);
      if(filled[blockId(b,dim)]==0u){
        let boundary=(vec3f(b)+stepSign)*blockSize;
        let delta=(boundary-q)*f.span.xyz/dir;
        let jump=min(delta.x,min(delta.y,delta.z));
        j+=i32(clamp(floor(jump/step)-1.,0.,180.));
        continue;
      }
    }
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
 const timed=ad.features.has('timestamp-query');
 const device=await ad.requestDevice({requiredFeatures:timed?['timestamp-query']:[]});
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
 const body=group(car,[uniform]),slots=[],history=[];
 const cells=nx*ny*nz,texBytes=8*cells;
 let points,lineGroup,smoke=[],tiles,depth,fogGroups,lastMatrix,quality=1,step=0,clock=0,last=0,config;
 let count=0,slow=0,good=0,dt=1/1200,rendered=0,redraws=0,carry=0,first,firstDelay=null;
 const values=new Float32Array(64),vp=new Matrix4(),inv=new Matrix4();
 const frames=[],times={};let sampling=false,hangs=0,interval=0;
 const timestamps=timed?device.createQuerySet({type:'timestamp',count:6}):null;
 const resolved=timed?buffer(256,B.QUERY_RESOLVE|B.COPY_SRC):null;
 const staging=timed?device.createBuffer({size:48,usage:B.COPY_DST|B.MAP_READ}):null;
 const unit=.95*span[0]/nx/meta.speed;
 const length=meta.length_m||span[0]/2.33;
 stage.append(canvas);
 function forget(){for(const h of history)h.data.destroy();history.length=0}
 function reset(){forget();step=clock=last=carry=0;slow=good=0}
 function set(next){
   if(error)throw Error(error);
   if(!next.origin.every(Number.isFinite))throw Error('喷口坐标无效');
   const n=clamp(Math.round(next.count||131072),8192,1048576);
   const key=JSON.stringify([next.mode,next.origin,next.radius,next.shape,n,next.decay,next.external]);
   if(key!==config?.key){
     reset();quality=1;rendered=redraws=hangs=0;frames.length=0;first=performance.now();firstDelay=null;
     lastMatrix=null;for(const slot of slots)slot?.b.destroy();slots.length=0;
     if(next.mode==='tracers'){
       if(smoke.length){smoke.forEach(t=>t.destroy());tiles.destroy();tiles=null;smoke=[];fogGroups=null}
       if(points?.size!==n*32){
         points?.destroy();points=buffer(n*32,B.STORAGE|B.COPY_SRC);
         lineGroup=group(lines,[uniform,{buffer:points}])
       }
     }else if(!smoke.length){
       points?.destroy();points=lineGroup=null;
       tiles=buffer(4*Math.ceil(nx/8)*Math.ceil(ny/4)*Math.ceil(nz/4),B.STORAGE|B.COPY_SRC);
       smoke=[0,1].map(()=>tex(T.TEXTURE_BINDING|T.STORAGE_BINDING|T.COPY_SRC|T.COPY_DST));
       fogGroups=null
     }
   }
   config={...next,key,count:n};running=true;canvas.style.display='block';
 }
 function hide(){running=false;last=0;canvas.style.display='none'}
 function size(){
   const scale=Math.min(devicePixelRatio,1.35)*quality*(config.mode==='smoke'?.8:1);
   const w=Math.max(1,Math.round(stage.clientWidth*scale)),h=Math.max(1,Math.round(stage.clientHeight*scale));
   if(!depth||w!==canvas.width||h!==canvas.height){
     canvas.width=w;canvas.height=h;depth?.destroy();
     depth=device.createTexture({size:[w,h],format:'depth32float',usage:T.RENDER_ATTACHMENT|T.TEXTURE_BINDING});
     fogGroups=lastMatrix=null
   }
   if(smoke.length&&!fogGroups)fogGroups=smoke.map(t=>group(march,[...shared,t.createView(),depth.createView(),{buffer:tiles}]))
 }
 // One uniform per dispatch within a submission. Queue writes precede all passes.
 function bind(i,traces){
   let slot=slots[i];
   if(!slot){
     const b=buffer(256,B.UNIFORM),base=[{buffer:b},shared[1],linear];
     const groups=traces?[group(move,[...base,{buffer:points}])]:
       [0,1].map(j=>group(advect,[...base,smoke[j].createView(),smoke[1-j].createView(),{buffer:tiles}]));
     slots[i]=slot={b,groups}
   }
   queue.writeBuffer(slot.b,0,values);
   return slot.groups[traces?0:step%2]
 }
 function save(enc,traces){
   if(!step||step%120||history.some(x=>x.step===step)||points?.size>8*1024**2)return;
   const old=history.length===2?history.shift():null;
   const data=old?.data||(traces?buffer(points.size,B.COPY_SRC):tex(T.COPY_DST|T.COPY_SRC));
   if(traces)enc.copyBufferToBuffer(points,0,data,0,points.size);
   else enc.copyTextureToTexture({texture:smoke[step%2]},{texture:data},meta.dims);
   history.push({step,data})
 }
 function rewind(enc,target,traces){
   const best=history.filter(h=>h.step<=target).sort((a,b)=>b.step-a.step)[0];
   step=best?.step||0;
   if(best){
     if(traces)enc.copyBufferToBuffer(best.data,0,points,0,points.size);
     else enc.copyTextureToTexture({texture:best.data},{texture:smoke[step%2]},meta.dims)
   }
   clock=step*dt
 }
 function stats(){
   const a=frames.slice().sort((a,b)=>a-b),at=q=>a[Math.floor(a.length*q)]||0;
   const resident=texBytes+xyz.byteLength+idx.byteLength+(points?.size||0)+smoke.length*texBytes+
     history.length*(points?.size||texBytes)+(tiles?.size||0)+canvas.width*canvas.height*4+slots.length*256;
   return {running,error,step,clock,count,quality,rendered,redraws,dt,limit:unit,speed:meta.speed,length,
     checkpoints:history.length,firstMs:firstDelay,p50:at(.5),p95:at(.95),p99:at(.99),hangs,
     fps:a.length?1000*a.length/a.reduce((a,b)=>a+b,0):0,gpuMs:timed?{...times}:null,
     bytes:resident,width:canvas.width,height:canvas.height,device:ad.info?.description||ad.info?.vendor}
 }
 function frame(t,rate,still=false,direct=null){
   if(!running||disposed||!stage.clientWidth||!stage.clientHeight)return;
   const {origin,radius,opacity,shape,decay,mode,paused}=config;
   const traces=mode==='tracers',active=!still&&(!paused||direct);
   const dtMs=last?Math.max(0,t-last):1000/60;
   if(active){
     if(last&&dtMs>0){frames.push(dtMs);if(frames.length>360)frames.shift();if(dtMs>50)hangs++}
     last=t;
     if(!config.fixed&&!direct?.seeking){
       slow=dtMs>43?slow+1:0;good=dtMs<21?good+1:0;
       if(slow>=12&&quality>.55){quality=Math.max(.55,quality-.15);slow=0}
       if(good>=120&&quality<1){quality=Math.min(1,quality+.15);good=0}
     }
   }
   size();cam.updateMatrixWorld();
   vp.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse);inv.copy(vp).invert();
   count=traces?Math.floor(config.count*quality*quality):0;
   const quantum=direct?.dt||Math.min(unit,1/1200);
   if(!still&&Math.abs(dt-quantum)>1e-10){reset();dt=quantum}
   let target=step;
   if(direct)target=direct.step;
   else if(active&&!config.external){
     carry+=Math.min(120,dtMs)*(config.rate||rate)/20000;
     const n=Math.min(16,Math.floor(carry/dt+1e-6));target+=n;carry=Math.min(16*dt,carry-n*dt)
   }
   const enc=device.createCommandEncoder();
   if(target<step)rewind(enc,target,traces);
   const n=Math.min(16,target-step),sample=timed&&!sampling&&!still&&rendered%24===0;
   const stamp=(idx)=>sample?{timestampWrites:{querySet:timestamps,beginningOfPassWriteIndex:idx,endOfPassWriteIndex:idx+1}}:{};
   values.set(vp.elements);values.set(inv.elements,16);
   values.set([...cam.position.toArray(),clock,...lo,0,...span,0,...origin,radius,dt,meta.speed,step,step?0:1,
      shape==='sheet'?1:shape==='rake'?2:0,opacity,decay,count,canvas.width,canvas.height,Math.max(1,1.25*quality),0],32);
   // Keep the full simulated population coherent across adaptive drawing and backward seeks.
   for(let i=0;i<n;i++){
     values[35]=clock;values[50]=step;values[51]=step?0:1;values[55]=traces?config.count:0;
     if(!traces&&i===n-1)enc.clearBuffer(tiles);
     values[59]=i===n-1&&config.skip!==false?1:0;
     const calc=enc.beginComputePass(sample&&(i===0||i===n-1)?{timestampWrites:{querySet:timestamps,...(i===0?{beginningOfPassWriteIndex:0}:{}),...(i===n-1?{endOfPassWriteIndex:1}:{})}}:{});
     calc.setPipeline(traces?move:advect);calc.setBindGroup(0,bind(i,traces));
     if(traces)calc.dispatchWorkgroups(Math.ceil(config.count/128));
     else calc.dispatchWorkgroups(Math.ceil(nx/8),Math.ceil(ny/4),Math.ceil(nz/4));
     calc.end();step++;clock=step*dt;save(enc,traces)
   }
   values[35]=clock;values[55]=count;values[59]=n>0&&config.skip!==false?1:0;
   queue.writeBuffer(un,0,values);
   const z=depth.createView(),dirty=!lastMatrix||!vp.equals(lastMatrix);
   if(dirty){
      const pass=enc.beginRenderPass({...stamp(2),colorAttachments:[],depthStencilAttachment:{view:z,depthClearValue:1,depthLoadOp:'clear',depthStoreOp:'store'}});
      pass.setPipeline(car);pass.setBindGroup(0,body);pass.setVertexBuffer(0,pos);pass.setIndexBuffer(index,'uint32');pass.drawIndexed(idx.length);pass.end();
      lastMatrix=vp.clone();redraws++;
   }
   const paint=enc.beginRenderPass({...stamp(4),colorAttachments:[{view:context.getCurrentTexture().createView(),loadOp:'clear',storeOp:'store',clearValue:[0,0,0,0]}],
     depthStencilAttachment:traces?{view:z,depthLoadOp:'load',depthStoreOp:'store'}:undefined});
   if(step){
     paint.setPipeline(traces?lines:march);paint.setBindGroup(0,traces?lineGroup:fogGroups[step%2]);
     if(traces)paint.draw(4,count);else paint.draw(3)
   }
   paint.end();
   if(sample){enc.resolveQuerySet(timestamps,0,6,resolved,0);enc.copyBufferToBuffer(resolved,0,staging,0,48)}
   queue.submit([enc.finish()]);
   if(sample){
      sampling=true;
      staging.mapAsync(GPUMapMode.READ).then(()=>{
        const q=new BigUint64Array(staging.getMappedRange()),ms=i=>Number(q[i+1]-q[i])/1e6;
        times.update=n>0?ms(0):0;times.depth=dirty?ms(2):0;times.draw=ms(4);staging.unmap()
      }).catch(()=>{}).finally(()=>sampling=false)
   }
   if(!still){rendered++;if(firstDelay===null&&step)firstDelay=performance.now()-first}
   return step
 }
 function dispose(){if(disposed)return;disposed=true;hide();window.removeEventListener('pagehide',dispose);canvas.remove();device.destroy()}
 window.addEventListener('pagehide',dispose,{once:true});
 return {frame,hide,set,reset,dispose,canvas,stats,external:()=>config?.external,
   snapshot(){frame(performance.now(),1,true);return canvas},playing:()=>running&&!config?.external&&!config?.paused}
}
// Velocity range is small. Saturate finite values and preserve the fluid mask.
const bits=new Float32Array(1),raw=new Uint32Array(bits.buffer);
function half(x){
 if(!Number.isFinite(x)||Math.abs(x)<.00006103515625)return 0;
 bits[0]=Math.min(65504,Math.max(-65504,x));
 const b=raw[0];return ((b>>>16)&32768)|((((b>>>23)&255)-112)<<10)+(((b&8388607)+4096)>>>13)
}
