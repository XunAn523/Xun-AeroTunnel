// GPU transport and optical integration of smoke and its rotating filaments.
import {predictInk,correctInk,curlDensity} from './smoke-curl.js';
import {unsteady} from './unsteady.js';
import {Matrix4} from 'three';
const frameUniform=`
struct Frame {
  vp:mat4x4f, inv:mat4x4f, eye:vec4f, lo:vec4f, span:vec4f,
  jet:vec4f, params:vec4f, opts:vec4f, pixels:vec4f,
  enabled:vec4f, limits:vec4f, style:vec4f,
  fineLo:vec4f, fineSpan:vec4f, wingLo:vec4f, wingHi:vec4f
}
@group(0) @binding(0) var<uniform> f:Frame;
`;
const common=frameUniform+`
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
// Smooth partition of unity. No jet is created or removed by a checkbox.
fn region(p:vec3f)->f32{
 if(all(f.enabled==vec4f(1.))){return 1.;}
 let size=f.style.x;
 let dist=vec4f(p.xx,p.zz)-f.limits;
 let feather=vec4f(.065,.05,.014,.042)*size;
 let k=smoothstep(-feather,feather,dist);
 let below=1.-k.z;
 let upper=k.x*k.w;
 return mix(mix(mix(f.enabled.x,f.enabled.z,upper),f.enabled.y,below),f.enabled.w,k.y);
}
fn tint(speed:f32)->vec3f{
 if(speed<0.){return vec3f(.83,.055,.45);}
 if(f.opts.x==3.){
   let cool=mix(vec3f(.09,.17,.87),vec3f(.0,.57,.62),smoothstep(.28,.98,speed));
   return mix(cool,vec3f(1.,.37,.035),smoothstep(1.,1.21,speed));
 }
 let cool=mix(vec3f(.06,.28,.82),vec3f(.04,.68,.69),smoothstep(.2,.97,speed));
 return mix(cool,vec3f(1.,.37,.055),smoothstep(.98,1.24,speed));
}
`;
const transport=`
@group(0) @binding(3) var before:texture_3d<f32>;
@group(0) @binding(4) var after:texture_storage_3d<rgba16float,write>;
@group(0) @binding(5) var<storage,read_write> filled:array<atomic<u32>>;
@group(0) @binding(6) var lastWake:texture_3d<f32>;
@group(0) @binding(7) var nextWake:texture_storage_3d<rgba16float,write>;

// The first three channels carry rotation direction weighted by strength.
// The fourth is a short, convected average of dimensionless positive Q.
fn transportWake(i:vec3u,cell:vec3f,prev:vec3f,dye:f32,fluidPath:bool)->vec4f{
 let dim=textureDimensions(vel);
 if(dye<.002||any(i==vec3u(0))||any(i+1u>=dim)){return vec4f(0.);}
 let p=vec3i(i);
 let x=vec3i(1,0,0);let y=vec3i(0,1,0);let z=vec3i(0,0,1);
 let a=textureLoad(vel,p+x,0);let b=textureLoad(vel,p-x,0);
 let c=textureLoad(vel,p+y,0);let d=textureLoad(vel,p-y,0);
 let e=textureLoad(vel,p+z,0);let g=textureLoad(vel,p-z,0);
 if(min(min(a.w,b.w),min(min(c.w,d.w),min(e.w,g.w)))<.997){return vec4f(0.);}
 let dx=(a.xyz-b.xyz)*.5/cell.x;
 let dy=(c.xyz-d.xyz)*.5/cell.y;
 let dz=(e.xyz-g.xyz)*.5/cell.z;
 let scale=f.style.x/f.params.y;
 let Q=(dx.x*(dy.y+dz.z)+dy.y*dz.z-dx.y*dy.x-dx.z*dz.x-dy.z*dz.y)*scale*scale;
 let spin=vec3f(dy.z-dz.y,dz.x-dx.z,dx.y-dy.x);
 let axis=spin/max(.0001,length(spin));
 let q=max(0.,Q);
 let strength=q/(q+38.);
 var old=vec4f(0.);
 if(f.params.w<.5&&fluidPath){old=textureSampleLevel(lastWake,lin,uv(prev),0.);}
 // Decay over a short convective distance. Avoid bridging counter-rotating structures.
 let retain=exp(-f.params.x/(scale*.031))*smoothstep(-.65,.1,dot(axis,old.xyz));
 return mix(vec4f(axis,1.)*strength,old,retain)*smoothstep(.002,.028,dye);
}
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
 var a=vec4f(0.);
 let fluidPath=min(halfV.w,flow(prev).w)>.997;
 if(f.params.w<.5 && fluidPath){
    a=textureSampleLevel(before,lin,uv(prev),0.)*exp(-dt*f.opts.z);
 }
 if(f.opts.x==3.){
   // One full YZ boundary. Carry mass, mass-weighted inlet coordinates
   // and travel time in vehicle lengths. No source terms behind the nose.
   a.w+=a.x*dt*f.params.y/f.style.x;
   if(i.x==0u&&v.x>0.){a=vec4f(1.,q.yz,0.);}
 }else{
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
 // A local dye source never modifies the engineering field.
 let pulse=.72+.28*cos(78.539816*f.eye.w);
 let jet=pulse*exp(-1.9*radius*radius)*smoothstep(0.,.7,1.-abs(rel.x)/max(1.45*cell.x,dt*f.params.y));
   a.x=max(a.x,jet);
 }
 if(v.w<=.997){a=vec4f(0.);}
 textureStore(after,i,a);
 textureStore(nextWake,i,transportWake(i,cell,prev,a.x,fluidPath));
 if(f.pixels.w>0. && a.x>.0002){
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
@group(0) @binding(6) var grain:texture_3d<f32>;
@group(0) @binding(7) var tile:sampler;
${curlDensity}
fn cloud(w:vec4f)->f32{
 // Reconstruct the material coordinates of this parcel. The two scales
 // of continuous dye detail move with the archived flow, not the camera.
 let coords=w.yzw/max(.0001,w.x);
 let phase=coords.z-f.eye.w*f.params.y/f.style.x;
 let p=vec3f(phase,coords.xy*f.span.yz/f.style.x);
 let broad=textureSampleLevel(grain,tile,p*vec3f(.27,.58,.58),0.).x;
 let fine=textureSampleLevel(grain,tile,p.zxy*vec3f(1.63,.68,1.63),0.).x;
 let filaments=textureSampleLevel(grain,tile,p.yzx*vec3f(3.3,4.4,.82)+vec3f(.089*broad,.068*fine,0.),0.).x;
 return .055+2.72*smoothstep(.32,.81,.52*broad+.27*fine+.21*filaments);
}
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
 let step=max((stop-start)/350.,f.style.w);
 let stepSign=select(vec3f(0.),vec3f(1.),dir>vec3f(0.));
 let blockSize=vec3f(8.,4.,4.)/vec3f(textureDimensions(smoke));
 var c=vec4f(0.);
 for(var j=0;j<352;j++){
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
    let dyeField=textureSampleLevel(smoke,lin,q,0.);
    let zoned=f.opts.x==3.;
    var rho=dyeField.x;
    let visible=select(1.,region(eye+s*dir),zoned);
    rho*=visible;
    if(rho<.001){continue;}
    let u=textureSampleLevel(vel,lin,q,0.);
    if(u.w<.997){continue;}
    let ratio=length(u.xyz)/f.params.y;
    var k=12.;
    if(zoned){
      let edge=smoothstep(0.,.016,q.x)*(1.-smoothstep(.968,1.,q.x));
      let turn=length(u.yz)/f.params.y;
      let dev=smoothstep(.012,.31,abs(1.-ratio)+.75*turn);
      // Scale extinction by the physical path length through this volume.
      let path=1./length(dir/f.span.xyz);
      k=(.50+2.68*dev)/path;
      // For a low, isolated slab, compensate for the much shorter optical path.
      if(f.style.z>1.){
        let vertical=abs(dir.z);
        k*=mix(1.,f.style.z,vertical*vertical);
      }
      rho*=edge*cloud(dyeField);
    }
    // Integrate the coefficients of the clear and rolling portions together.
    let rot=textureSampleLevel(rotation,lin,q,0.);
    let density=swirl(eye+s*dir,rot,dyeField);
    let base=rho*k*select(.65,.76,zoned);
    // Compress high optical densities where multiple compact folds overlap.
    let accent=density/(1.+1.56*density)*visible*172./f.style.x;
    let extinction=base+accent;
    let alpha=1.-exp(-extinction*f.opts.y*step);
    let color=mix(tint(select(ratio,-ratio,zoned&&u.x<0.)),vec3f(.78,.89,.96),.17);
    let lavender=mix(vec3f(.37,.30,.69),vec3f(.52,.37,.80),.5+.5*rot.x);
    let dye=mix(color,lavender,accent/max(.00001,extinction));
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
 // The fine grid spans the wake, including the underbody. Its domain comes
 // from this vehicle's own geometry, never its comparison partner.
 const values=new Float32Array(88);
 const L=meta.length_m||span[0]/2.33,tail=meta.body?.[1]?.[0]??lo[0]+1.22*L;
 const wing=meta.wing_bounds;
 const begin=Math.max(lo[0],Math.min(tail-.23*L,(wing?.[0][0]??tail)-.06*L));
 const end=Math.min(hi[0],tail+1.03*L);
 const upper=Math.min(hi[2],Math.max(wing?.[1][2]??lo[2],meta.body?.[1][2]??hi[2])+.102*L);
 const extent=[end-begin,span[1],upper-lo[2]];
 const dims=extent.map((v,i)=>Math.ceil(clamp(v/L*[154,244,248][i],48,[208,200,128][i])/8)*8);
 const fineBytes=8*dims[0]*dims[1]*dims[2];
 values.set([begin,lo[1],lo[2],0,...extent,0],72);
 if(wing)values.set([...wing[0],1,...wing[1],1],80);
 const un=buffer(values.byteLength,B.UNIFORM);
 const xyz=geo.attributes.position.array,idx=geo.index.array;
 const pos=buffer(xyz.byteLength,B.VERTEX,xyz),index=buffer(idx.byteLength,B.INDEX,idx);
 const linear=device.createSampler({magFilter:'linear',minFilter:'linear'});
 const tex=usage=>device.createTexture({size:meta.dims,dimension:'3d',format:'rgba16float',usage});
 const vel=tex(T.TEXTURE_BINDING|T.COPY_DST|T.STORAGE_BINDING|T.COPY_SRC);
 let temporal,starting;
 function prepareSource(){
   return starting??=unsteady({device,vel,meta,tex,buffer,linear,packed,smoke})
     .then(engine=>temporal=engine).catch(e=>{starting=null;throw e})
 }
 async function readTexture(texture,shape=meta.dims){
   const [nx,ny,nz]=shape;
   const row=Math.ceil(nx*8/256)*256;
   const output=buffer(row*ny*nz,B.MAP_READ);
   const enc=device.createCommandEncoder();
   enc.copyTextureToBuffer({texture},{buffer:output,bytesPerRow:row,rowsPerImage:ny},shape);
   queue.submit([enc.finish()]);
   try{
     await output.mapAsync(GPUMapMode.READ);
     const data=new Uint16Array(output.getMappedRange()),result=new Uint16Array(nx*ny*nz*4);
     for(let i=0;i<ny*nz;i++)result.set(data.subarray(i*row/2,i*row/2+nx*4),i*nx*4);
     return result
   }finally{output.destroy()}
 }
 const packed=new Uint16Array(velocity.length);
 for(let i=0;i<velocity.length;i++)packed[i]=half(velocity[i]);
 queue.writeTexture({texture:vel},packed,{bytesPerRow:nx*8,rowsPerImage:ny},meta.dims);
 // Small, deterministic, tileable dye texture shared by the two smoke buffers.
 const grain=device.createTexture({dimension:'3d',size:[32,32,32],format:'r8unorm',usage:T.TEXTURE_BINDING|T.COPY_DST});
 const noise=new Uint8Array(32**3);
 let rng=0x151749;
 for(let i=0;i<noise.length;i++){
   rng^=rng<<13;rng^=rng>>>17;rng^=rng<<5;noise[i]=rng>>>24
 }
 queue.writeTexture({texture:grain},noise,{bytesPerRow:32,rowsPerImage:32},[32,32,32]);
 const grainView=grain.createView();
 const tile=device.createSampler({magFilter:'linear',minFilter:'linear',
   addressModeU:'repeat',addressModeV:'repeat',addressModeW:'repeat'});
 const modules=new Map();
 const mod=code=>modules.get(code);
 for(const code of [transport,depthCode,fog,predictInk,correctInk]){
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
      primitive:{topology:'triangle-list'},
      depthStencil:vertex==='fullscreen'?undefined:{format:'depth32float',depthWriteEnabled:!fragment,depthCompare:'less-equal'},
      fragment:fragment?{module,entryPoint:fragment,targets:[{format,blend:{color:blend,alpha:blend}}]}:undefined})
 }
 let advect,car,march,predict,correct;
 try{[advect,car,march,predict,correct]=await Promise.all([calc(transport,'advect'),
    paint(depthCode,'car'),paint(fog,'fullscreen','shade'),calc(predictInk,'predictInk'),calc(correctInk,'correctInk')])}
 catch(e){disposed=true;device.destroy();throw e}
 const group=(pipe,resources)=>device.createBindGroup({layout:pipe.getBindGroupLayout(0),entries:resources.map((resource,binding)=>({resource,binding}))});
 const uniform={buffer:un},shared=[uniform,vel.createView(),linear];
 const body=group(car,[uniform]),slots=[],history=[];
 const cells=nx*ny*nz,texBytes=8*cells;
 const pair=()=>[0,1].map(()=>tex(T.TEXTURE_BINDING|T.STORAGE_BINDING|T.COPY_SRC|T.COPY_DST));
 const smoke=pair(),wake=pair();
 const makeInk=(usage=T.COPY_DST|T.COPY_SRC|T.TEXTURE_BINDING|T.STORAGE_BINDING)=>
   device.createTexture({size:dims,dimension:'3d',format:'rgba16float',usage});
 const pigment=[makeInk(),makeInk()],predicted=makeInk(T.TEXTURE_BINDING|T.STORAGE_BINDING);
 const tiles=buffer(4*Math.ceil(nx/8)*Math.ceil(ny/4)*Math.ceil(nz/4),B.STORAGE);
 let lead=0,leadDt=0;
 let depth,fogGroups,lastMatrix,quality=1,step=0,clock=0,last=0,config;
 let slow=0,good=0,dt=1/1200,rendered=0,redraws=0,carry=0,first,firstDelay=null;
 const vp=new Matrix4(),inv=new Matrix4();
 const frames=[],times={};let sampling=false,hangs=0,interval=0;
 const timestamps=timed?device.createQuerySet({type:'timestamp',count:8}):null;
 const resolved=timed?buffer(256,B.QUERY_RESOLVE|B.COPY_SRC):null;
 const staging=timed?device.createBuffer({size:64,usage:B.COPY_DST|B.MAP_READ}):null;
 const unit=.95*span[0]/nx/meta.speed;
 const length=L;
 const center=meta.body?meta.body[0].map((v,i)=>(v+meta.body[1][i])*.5):lo;
 const cellSize=Math.min(...span.map((s,i)=>s/meta.dims[i]));
 stage.append(canvas);
 function forget(){for(const h of history){h.flow?.destroy();h.data.destroy();h.wake.destroy();h.ink.destroy()}history.length=0}
 function reset(){forget();step=clock=last=carry=lead=leadDt=0;slow=good=0}
 function set(next){
   if(error)throw Error(error);
   if(!next.origin.every(Number.isFinite))throw Error('喷口坐标无效');
   const key=JSON.stringify([next.source,next.mode,next.origin,next.radius,next.shape,next.decay,next.external]);
   if(key!==config?.key){
     temporal?.configure(next.source||'steady',next.sequence);fogGroups=null;
     reset();quality=1;rendered=redraws=hangs=0;frames.length=0;first=performance.now();firstDelay=null;
     lastMatrix=null;for(const slot of slots)slot?.b.destroy();slots.length=0;
   }
   config={mask:[1,1,1,1],...next,key};running=true;canvas.style.display='block';
 }
 function hide(){running=false;last=0;canvas.style.display='none'}
 function size(){
   const scale=Math.min(devicePixelRatio,1.35)*quality;
   const w=Math.max(1,Math.round(stage.clientWidth*scale)),h=Math.max(1,Math.round(stage.clientHeight*scale));
   if(!depth||w!==canvas.width||h!==canvas.height){
     canvas.width=w;canvas.height=h;depth?.destroy();
     depth=device.createTexture({size:[w,h],format:'depth32float',usage:T.RENDER_ATTACHMENT|T.TEXTURE_BINDING});
     fogGroups=lastMatrix=null
   }
   if(!fogGroups)fogGroups=smoke.map((t,j)=>group(march,[...shared,t.createView(),depth.createView(),{buffer:tiles},grainView,tile,wake[j].createView(),pigment[j].createView()]))
 }
 // One uniform per dispatch within a submission. Queue writes precede all passes.
 function bind(i){
   let slot=slots[i];
   if(!slot){
     const b=buffer(values.byteLength,B.UNIFORM),base=[{buffer:b},shared[1],linear];
     const groups=[0,1].map(j=>group(advect,[...base,smoke[j].createView(),smoke[1-j].createView(),
        {buffer:tiles},wake[j].createView(),wake[1-j].createView()]));
     const ink=[0,1].map(j=>{
       const sources=[...base,pigment[j].createView()],input=smoke[1-j].createView();
       return [group(predict,[...sources,predicted.createView(),input]),
         group(correct,[...sources,pigment[1-j].createView(),predicted.createView(),input,wake[1-j].createView()])]
     });
     slots[i]=slot={b,groups,ink}
   }
   queue.writeBuffer(slot.b,0,values);
   return slot.groups[step%2]
 }
 function save(enc){
   if(!step||(lead?step!==lead:step%120!==0)||history.some(x=>x.step===step))return;
   const old=history.length===2?history.shift():null;
   const data=old?.data||tex(T.COPY_DST|T.COPY_SRC);
   const core=old?.wake||tex(T.COPY_DST|T.COPY_SRC);
   enc.copyTextureToTexture({texture:smoke[step%2]},{texture:data},meta.dims);
   enc.copyTextureToTexture({texture:wake[step%2]},{texture:core},meta.dims);
   const ink=old?.ink||makeInk(T.COPY_DST|T.COPY_SRC);
   enc.copyTextureToTexture({texture:pigment[step%2]},{texture:ink},dims);
   let flow;
   if(config.source==='gpu'){
     flow=old?.flow||tex(T.COPY_DST|T.COPY_SRC);
     enc.copyTextureToTexture({texture:vel},{texture:flow},meta.dims)
   }
   history.push({step,data,wake:core,flow,ink})
 }
 function rewind(enc,target){
   const best=history.filter(h=>h.step<=target).sort((a,b)=>b.step-a.step)[0];
   step=best?.step||0;
   if(best){
     enc.copyTextureToTexture({texture:best.ink},{texture:pigment[step%2]},dims);
     if(best.flow)enc.copyTextureToTexture({texture:best.flow},{texture:vel},meta.dims);
     enc.copyTextureToTexture({texture:best.data},{texture:smoke[step%2]},meta.dims);
     enc.copyTextureToTexture({texture:best.wake},{texture:wake[step%2]},meta.dims)
   }
   clock=Math.max(0,step-lead)*dt
 }
 function stats(){
   const a=frames.slice().sort((a,b)=>a-b),at=q=>a[Math.floor(a.length*q)]||0;
   const resident=(temporal?.bytes()||0)+(3+history.length)*fineBytes+(5+history.length*(config?.source==='gpu'?3:2))*texBytes+
     noise.length+xyz.byteLength+idx.byteLength+tiles.size+canvas.width*canvas.height*4+(1+slots.length)*values.byteLength;
   return {running,error,step:Math.max(0,step-lead),tick:step-lead,leading:step<lead,clock,source:config?.source||'steady',
     duration:config?.sequence?.times.at(-1),frames:config?.sequence?.times.length,maxCo:config?.sequence?.maxCo,
     zones:config?.shape==='zones'?config.mask:null,
     inlet:config?.shape==='zones'?config.plan.inlet:null,
     cuts:config?.shape==='zones'?config.plan.limits:null,quality,rendered,redraws,dt,limit:unit,speed:meta.speed,length,
     checkpoints:history.length,firstMs:firstDelay,p50:at(.5),p95:at(.95),p99:at(.99),hangs,
     fps:a.length?1000*a.length/a.reduce((a,b)=>a+b,0):0,gpuMs:timed?{...times}:null,
     inkDims:dims,bytes:resident,width:canvas.width,height:canvas.height,device:ad.info?.description||ad.info?.vendor}
 }
 function frame(t,rate,still=false,direct=null){
   if(!running||disposed||!stage.clientWidth||!stage.clientHeight)return;
   const {origin,radius,opacity,shape,decay,paused}=config;
   const active=!still&&(!paused||direct);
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
   // Adaptive ray spacing never changes the flow state or the shared A/B clock.
   const tunnel=shape==='zones';
   const distance=Math.max(length*.18,Math.hypot(cam.position.x-center[0],cam.position.y-center[1],cam.position.z-center[2]));
   const pixelsPerM=canvas.height*cam.projectionMatrix.elements[5]/(2*distance);
   const mask=config.mask;
   const floorOnly=tunnel&&mask[1]&&!mask[0]&&!mask[2]&&!mask[3];
   const slab=floorOnly?clamp(span[2]/(config.plan.limits[2]-lo[2]),1,12):1;
   const spacing=clamp(.9/pixelsPerM,.25*cellSize,.52*cellSize);
   const quantum=direct?.dt||Math.min(unit,1/1200);
   if(!still&&Math.abs(dt-quantum)>1e-10){reset();dt=quantum}
   let target=step;
   if(direct){
     lead=config.sequence?direct.lead||0:0;leadDt=direct.leadDt||dt;
     target=Math.max(0,direct.step+lead)
   }
   else if(active&&!config.external){
     carry+=Math.min(120,dtMs)*(config.rate||rate)/20000;
     const n=Math.min(16,Math.floor(carry/dt+1e-6));target+=n;carry=Math.min(16*dt,carry-n*dt)
   }
   const enc=device.createCommandEncoder();
   if(config.sequence)target=Math.min(target,lead+Math.floor(config.sequence.times.at(-1)/dt+1e-6));
   if(target<step)rewind(enc,target);
   if(step<=lead&&config.source!=='steady')temporal?.restore(enc);
   const n=Math.min(16,target-step),sample=timed&&!sampling&&!still&&rendered%24===0;
   const stamp=(idx)=>sample?{timestampWrites:{querySet:timestamps,beginningOfPassWriteIndex:idx,endOfPassWriteIndex:idx+1}}:{};
   values.set(vp.elements);values.set(inv.elements,16);
   values.set([...cam.position.toArray(),clock,...lo,0,...span,0,...origin,radius,dt,meta.speed,step,step?0:1,
      shape==='sheet'?1:shape==='rake'?2:shape==='zones'?3:0,opacity,decay,0,canvas.width,canvas.height,0,0],32);
   values.set([length,tail,slab,spacing],68);
   if(shape==='zones'){
     values.set(config.mask,60);
     values.set(config.plan.limits,64);
   }
   // Negative ticks transport smoke using frozen U0. Only recorded times advance the CFD clock.
   for(let i=0;i<n;i++){
     const leading=step<lead;
     values[35]=Math.min(step,lead)*leadDt+clock;
     values[48]=leading?leadDt:dt;
     values[50]=step;values[51]=step?0:1;
     if(i===n-1)enc.clearBuffer(tiles);
     values[59]=i===n-1&&config.skip!==false?1:0;
     const temporalStamp=sample&&i===0&&config.source!=='steady'&&!leading;
     if(!leading)temporal?.advance(enc,i,step-lead,dt,temporalStamp?
       {timestampWrites:{querySet:timestamps,beginningOfPassWriteIndex:0}}:{});
     const start=sample&&i===0&&!temporalStamp,finish=sample&&i===n-1;
     const calc=enc.beginComputePass(start||finish?{timestampWrites:{querySet:timestamps,
        ...(start?{beginningOfPassWriteIndex:0}:{}),...(finish?{endOfPassWriteIndex:1}:{})}}:{});
     calc.setPipeline(advect);calc.setBindGroup(0,bind(i));
     calc.dispatchWorkgroups(Math.ceil(nx/8),Math.ceil(ny/4),Math.ceil(nz/4));
     calc.end();
     const ink=slots[i].ink[step%2];
     const tag=enc.beginComputePass(sample&&i===n-1?stamp(6):{});
     tag.setPipeline(predict);tag.setBindGroup(0,ink[0]);
     tag.dispatchWorkgroups(dims[0]/8,dims[1]/4,dims[2]/4);
     tag.setPipeline(correct);tag.setBindGroup(0,ink[1]);
     tag.dispatchWorkgroups(dims[0]/8,dims[1]/4,dims[2]/4);
     tag.end();step++;clock=Math.max(0,step-lead)*dt;save(enc)
   }
   values[35]=Math.min(step,lead)*leadDt+clock;values[59]=n>0&&config.skip!==false?1:0;
   queue.writeBuffer(un,0,values);
   const z=depth.createView(),dirty=!lastMatrix||!vp.equals(lastMatrix);
   if(dirty){
      const pass=enc.beginRenderPass({...stamp(2),colorAttachments:[],depthStencilAttachment:{view:z,depthClearValue:1,depthLoadOp:'clear',depthStoreOp:'store'}});
      pass.setPipeline(car);pass.setBindGroup(0,body);pass.setVertexBuffer(0,pos);pass.setIndexBuffer(index,'uint32');pass.drawIndexed(idx.length);pass.end();
      lastMatrix=vp.clone();redraws++;
   }
   const colorView=context.getCurrentTexture().createView();
   const paint=enc.beginRenderPass({...stamp(4),colorAttachments:[
     {view:colorView,loadOp:'clear',storeOp:'store',clearValue:[0,0,0,0]}]});
   if(step){paint.setPipeline(march);paint.setBindGroup(0,fogGroups[step%2]);paint.draw(3)}
   paint.end();
   if(sample){enc.resolveQuerySet(timestamps,0,8,resolved,0);enc.copyBufferToBuffer(resolved,0,staging,0,64)}
   queue.submit([enc.finish()]);
   if(sample){
      sampling=true;
      staging.mapAsync(GPUMapMode.READ).then(()=>{
        const q=new BigUint64Array(staging.getMappedRange()),ms=i=>Number(q[i+1]-q[i])/1e6;
        times.curl=n>0?ms(6):0;times.update=(n>0?ms(0):0)+times.curl;times.depth=dirty?ms(2):0;times.draw=ms(4);staging.unmap()
      }).catch(()=>{}).finally(()=>sampling=false)
   }
   if(!still){rendered++;if(firstDelay===null&&step)firstDelay=performance.now()-first}
   return step-lead
 }
 function dispose(){if(disposed)return;disposed=true;hide();window.removeEventListener('pagehide',dispose);canvas.remove();device.destroy()}
 window.addEventListener('pagehide',dispose,{once:true});
 return {frame,hide,set,reset,dispose,canvas,stats,prepareSource,velocitySnapshot:()=>readTexture(vel),
   wakeSnapshot:async(fine=false)=>{
      const phase=step%2;
      const [dye,core,ink]=await Promise.all([readTexture(smoke[phase]),readTexture(wake[phase]),
         fine?readTexture(pigment[phase],dims):undefined]);
      return {dye,core,ink,coarseDims:meta.dims,dims,origin:[begin,lo[1],lo[2]],extent};
   },external:()=>config?.external,
   filter(mask){
     if(!running||config.shape!=='zones')return;
     config.mask=mask;
     frame(performance.now(),1,true)
   },
   snapshot(){frame(performance.now(),1,true);return canvas},playing:()=>running&&!config?.external&&!config?.paused}
}
// Velocity range is small. Saturate finite values and preserve the fluid mask.
const bits=new Float32Array(1),raw=new Uint32Array(bits.buffer);
function half(x){
 if(!Number.isFinite(x)||Math.abs(x)<.00006103515625)return 0;
 bits[0]=Math.min(65504,Math.max(-65504,x));
 const b=raw[0];return ((b>>>16)&32768)|((((b>>>23)&255)-112)<<10)+(((b&8388607)+4096)>>>13)
}
