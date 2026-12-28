// A bounded velocity perturbation solver on the visualisation lattice.
// The archived velocity and solid mask are immutable. Neither branch writes loads.
const kernels=`
struct Params {
 h:vec4f,                 // dx,dy,dz,dt
 body:vec4f,              // upstream x,tail x,car length,U infinity
 time:vec4f               // step, lower frame, upper frame, interpolation
}
@group(0) @binding(0) var<uniform> s:Params;
@group(0) @binding(1) var reference:texture_3d<f32>;
@group(0) @binding(2) var vel:texture_3d<f32>;
@group(0) @binding(3) var lin:sampler;
@group(0) @binding(4) var spinOut:texture_storage_3d<rgba16float,write>;
@group(0) @binding(5) var spin:texture_3d<f32>;
@group(0) @binding(6) var provisional:texture_storage_3d<rgba16float,write>;
@group(0) @binding(7) var delta:texture_3d<f32>;
@group(0) @binding(8) var<storage,read_write> rhs:array<vec2f>;
@group(0) @binding(9) var<storage,read> pin:array<f32>;
@group(0) @binding(10) var<storage,read_write> pout:array<f32>;
@group(0) @binding(11) var result:texture_storage_3d<rgba16float,write>;
@group(0) @binding(13) var inletDye:texture_3d<f32>;
@group(0) @binding(12) var<storage,read> sequence:array<u32>;
@group(0) @binding(14) var potential:texture_3d<f32>;
@group(0) @binding(15) var repeatSampler:sampler;
const X=vec3i(1,0,0);
const Y=vec3i(0,1,0);
const Z=vec3i(0,0,1);
fn idx(p:vec3i)->u32{
 let d=textureDimensions(reference);
 return u32(p.x)+d.x*(u32(p.y)+d.y*u32(p.z));
}
fn openCell(p:vec3i)->bool{
 return all(p>=vec3i(0))&&all(p<vec3i(textureDimensions(reference)))&&textureLoad(reference,p,0).w>.997;
}
fn faces(p:vec3i)->vec3f{
 return select(vec3f(0.),vec3f(1.),vec3<bool>(openCell(p+X),openCell(p+Y),openCell(p+Z)));
}
fn field(p:vec3i,c:vec3f)->vec3f{
 let v=textureLoad(vel,p,0);
 return select(c,v.xyz,v.w>.997);
}
fn norm(p:vec3i)->f32{
 return textureLoad(spin,clamp(p,vec3i(0),vec3i(textureDimensions(spin))-1),0).w;
}
fn meanVelocity(p:vec3i,centre:vec3f)->vec3f{
 let u=textureLoad(reference,p,0);
 return select(centre,u.xyz,u.w>.997);
}
fn referenceCurl(p:vec3i,c:vec3f)->vec3f{
 let dx=(meanVelocity(p+X,c)-meanVelocity(p-X,c))*.5/s.h.x;
 let dy=(meanVelocity(p+Y,c)-meanVelocity(p-Y,c))*.5/s.h.y;
 let dz=(meanVelocity(p+Z,c)-meanVelocity(p-Z,c))*.5/s.h.z;
 return vec3f(dy.z-dz.y,dz.x-dx.z,dx.y-dy.x);
}
fn perturb(p:vec3i)->vec3f{
 if(!openCell(p)){return vec3f(0.);}
 return textureLoad(vel,p,0).xyz-textureLoad(reference,p,0).xyz;
}
// Curl of a convected random vector potential on a periodic lattice.
fn A(t:vec3f)->vec3f{
 return textureSampleLevel(potential,repeatSampler,t/48.,0.).xyz;
}
fn eddy(t:vec3f)->vec3f{
 let dx=A(t+.5*vec3f(X))-A(t-.5*vec3f(X));
 let dy=A(t+.5*vec3f(Y))-A(t-.5*vec3f(Y));
 let dz=A(t+.5*vec3f(Z))-A(t-.5*vec3f(Z));
 return vec3f(dy.z-dz.y,dz.x-dx.z,dx.y-dy.x);
}
@compute @workgroup_size(8,4,4)
fn curl(@builtin(global_invocation_id) id:vec3u){
 if(any(id>=textureDimensions(vel))){return;}
 let p=vec3i(id);let u=textureLoad(vel,p,0);
 let dx=(field(p+X,u.xyz)-field(p-X,u.xyz))*.5/s.h.x;
 let dy=(field(p+Y,u.xyz)-field(p-Y,u.xyz))*.5/s.h.y;
 let dz=(field(p+Z,u.xyz)-field(p-Z,u.xyz))*.5/s.h.z;
 let w=vec3f(dy.z-dz.y,dz.x-dx.z,dx.y-dy.x);
 textureStore(spinOut,p,select(vec4f(0.),vec4f(w,length(w)),u.w>.997));
}
// RK2 backtrace of the evolving full velocity with a reference-field relaxation,
// local vorticity confinement and a small repeatable shear-layer disturbance.
@compute @workgroup_size(8,4,4)
fn predict(@builtin(global_invocation_id) id:vec3u){
 let d=textureDimensions(reference);
 if(any(id>=d)){return;}
 let p=vec3i(id);let base=textureLoad(reference,p,0);
 let x=s.body.x+(f32(id.x)+.5)*s.h.x;
 let L=s.body.z;let speed=s.body.w;
 let aft=smoothstep(-.65,-.15,(x-s.body.y)/L);
 if(base.w<.997||aft<=0.){textureStore(provisional,p,vec4f(0.));return;}
 let q=(vec3f(id)+.5)/vec3f(d);
 let dt=s.h.w;
 let ds=dt/(vec3f(d)*s.h.xyz);
 let u=textureLoad(vel,p,0).xyz;
 let mid=textureSampleLevel(vel,lin,q-.5*u*ds,0.);
 let orig=textureSampleLevel(vel,lin,q-mid.xyz*ds,0.);
 let adv=select(u,orig.xyz,min(orig.w,mid.w)>.997);
 // Remove most of the base flow's own transport residual: the steady
 // pressure gradient and RANS stress balance are absent on this lattice.
 let mid0=textureSampleLevel(reference,lin,q-.5*base.xyz*ds,0.);
 let orig0=textureSampleLevel(reference,lin,q-mid0.xyz*ds,0.);
 let drift=select(vec3f(0.),orig0.xyz-base.xyz,min(orig0.w,mid0.w)>.997&&min(orig.w,mid.w)>.997);
 let w=textureLoad(spin,p,0);
 let grad=vec3f(norm(p+X)-norm(p-X),norm(p+Y)-norm(p-Y),norm(p+Z)-norm(p-Z))*.5/s.h.xyz;
 let h=min(s.h.x,min(s.h.y,s.h.z));
 let dv=2.*(u-base.xyz);
 let lap=(perturb(p+X)+perturb(p-X)-dv)/(s.h.x*s.h.x)
        +(perturb(p+Y)+perturb(p-Y)-dv)/(s.h.y*s.h.y)
        +(perturb(p+Z)+perturb(p-Z)-dv)/(s.h.z*s.h.z);
 // Only shear in the archived flow can feed the disturbance. A convected
 // fluctuation can stretch or decay, but may not drive its own noise source.
 let seed=length(referenceCurl(p,base.xyz));
 let limit=min(1.,(1.5*seed+.017*speed/h)/max(.001,w.w));
 let confinement=.154*speed*cross(grad/max(length(grad),.001),w.xyz)*limit;
 // Disturbances enter through local shear, then roll up under the velocity solve.
 // Coordinates and force are scaled by vehicle length and free stream speed.
 // Blend instantaneous and mean vorticity and limit the feedback in weak shear.
 let jetShear=min(.5*(seed+w.w),1.5*seed)*h/speed;
 let shear=smoothstep(.035,.29,jetShear);
 var kick=vec3f(0.);
 if(shear>0.){
    let pos=vec3f(id)*s.h.xyz;
    let travelled=s.time.x*dt*speed;
    // A broad wandering shear layer and shorter lived eddies. Project
    // their combined momentum increment with the existing pressure solve.
    let big=(pos-vec3f(.71,.012,-.026)*travelled)/(.072*L);
    let small=(pos-vec3f(.53,-.047,.006)*travelled)/(.028*L);
    let sub=(pos-vec3f(.81,.017,.025)*travelled)/(.014*L);
    kick=.96*eddy(big)+.82*eddy(small)+.50*eddy(sub);
 }
 // High-speed separated layers entrain faster than the recirculation bubble.
 let mixRate=mix(.055,.143,smoothstep(.40,1.05,length(base.xyz)/speed));
 let force=confinement+mixRate*speed*speed/h*shear*kick+.015*speed*h*lap;
 let edge=min(min(q.y,1.-q.y),1.-q.z);
 let ramp=aft*smoothstep(.01,.105,edge);
 let fluct=(adv-base.xyz-.86*drift+dt*force)*exp(-dt*speed/L*3.)*ramp;
 let cap=.42*speed;
 let update=fluct*(cap/max(cap,length(fluct)));
 textureStore(provisional,p,vec4f(update*faces(p),1.));
}
// Backward divergence and matching forward gradient on positive faces;
// blocked faces are closed. Start the Neumann solve at zero every step.
@compute @workgroup_size(8,4,4)
fn divergence(@builtin(global_invocation_id) id:vec3u){
 if(any(id>=textureDimensions(reference))){return;}
 let p=vec3i(id);let j=idx(p);
 let back=select(vec3f(0.),vec3f(textureLoad(delta,p-X,0).x,textureLoad(delta,p-Y,0).y,textureLoad(delta,p-Z,0).z),p>vec3i(0));
 let inv=1./s.h.xyz;
 let div=dot(textureLoad(delta,p,0).xyz-back,inv);
 let neg=select(vec3f(0.),vec3f(1.),vec3<bool>(openCell(p-X),openCell(p-Y),openCell(p-Z)));
 let den=dot(faces(p)+neg,inv*inv);
 rhs[j]=vec2f(div,select(0.,1./max(.001,den),openCell(p)&&den>0.));
 pout[j]=0.;
}
fn pressure(p:vec3i)->f32{
 if(!openCell(p)){return 0.;}
 return pin[idx(p)];
}
@compute @workgroup_size(8,4,4)
fn jacobi(@builtin(global_invocation_id) id:vec3u){
 if(any(id>=textureDimensions(reference))){return;}
 let p=vec3i(id);let j=idx(p);
 let sum=vec3f(pressure(p-X)+pressure(p+X),pressure(p-Y)+pressure(p+Y),pressure(p-Z)+pressure(p+Z));
 let b=rhs[j];
 pout[j]=(dot(sum,1./(s.h.xyz*s.h.xyz))-b.x)*b.y;
}
@compute @workgroup_size(8,4,4)
fn project(@builtin(global_invocation_id) id:vec3u){
 if(any(id>=textureDimensions(reference))){return;}
 let p=vec3i(id);let u=textureLoad(reference,p,0);
 let dp=(vec3f(pressure(p+X),pressure(p+Y),pressure(p+Z))-pin[idx(p)])/s.h.xyz;
 let dv=(textureLoad(delta,p,0).xyz-dp)*faces(p);
 // Steady U is already present throughout the archive. Grow *only* the
 // preview disturbance where material transported from the inlet has arrived.
 let wet=select(smoothstep(.003,.12,textureLoad(inletDye,p,0).x),0.,s.time.x<.5);
 let v=u.xyz+wet*dv*min(1.,.55*s.body.w/max(.001,length(dv)));
 textureStore(result,p,select(u,vec4f(v,u.w),u.w>.997&&p.x>0));
}
// Some storage-texture implementations truncate to f16. Round to nearest
// even explicitly, including subnormal values, to avoid a cumulative bias.
fn halfEven(v:vec3f)->vec3f{
 let bits=bitcast<vec3u>(v);
 let rounded=bitcast<vec3f>((bits+vec3u(4095u)+((bits>>vec3u(13u))&vec3u(1u)))&vec3u(0xffffe000u));
 return select(rounded,round(v*16777216.)/16777216.,abs(v)<vec3f(.00006103515625));
}
// Little-endian half3 increments relative to the archived U, frame 0 implicit.
fn increment(frame:u32,index:u32)->vec3f{
 if(frame==0u){return vec3f(0.);}
 let d=textureDimensions(reference);
 let n=3u*((frame-1u)*d.x*d.y*d.z+index);
 let a=unpack2x16float(sequence[n>>1u]);
 let b=unpack2x16float(sequence[(n>>1u)+1u]);
 return select(vec3f(a,b.x),vec3f(a.y,b),(n&1u)==1u);
}
@compute @workgroup_size(8,4,4)
fn replay(@builtin(global_invocation_id) id:vec3u){
 if(any(id>=textureDimensions(reference))){return;}
 let p=vec3i(id);let j=idx(p);
 let u=textureLoad(reference,p,0);
 var du=increment(u32(s.time.y),j);
 if(s.time.w>0.){du=mix(du,increment(u32(s.time.z),j),s.time.w);}
 textureStore(result,p,select(u,vec4f(halfEven(u.xyz+du),u.w),u.w>.997));
}
`;


export async function fetchReplay(id,base){
 const r=await fetch('/api/gpu/replay/'+encodeURIComponent(id),{cache:'no-store'});
 if(!r.ok)throw Error((await r.json()).detail||'缺少瞬态速度序列');
 const bytes=await r.arrayBuffer();
 const n=new DataView(bytes).getUint32(0,true);
 if(n<1||n>8192)throw Error('瞬态文件头异常');
 const m=JSON.parse(new TextDecoder().decode(new Uint8Array(bytes,4,n)));
 const cells=base.dims.reduce((a,b)=>a*b,1);
 if(m.format!=='xa-pimple-u1'||m.run!==id||!m.base||m.base!==base.field_sha||m.manifest!==base.manifest||
    !['dims','bounds'].every(k=>JSON.stringify(m[k])===JSON.stringify(base[k]))||
    m.times.length<2||m.times[0]!==0||!m.times.every((v,i,a)=>Number.isFinite(v)&&(!i||v>a[i-1]))||
    bytes.byteLength-4-n!==cells*6*(m.times.length-1))throw Error('瞬态序列与当前工况不匹配');
 return {...m,payload:bytes.slice(4+n)}
}
export async function unsteady({device,vel,meta,tex,buffer,linear,packed,smoke}){
 const module=device.createShaderModule({code:kernels,label:'Wake velocity'});
 const bad=(await module.getCompilationInfo()).messages.find(m=>m.type==='error');
 if(bad)throw Error('流体内核 '+bad.lineNum+' '+bad.message);
 const names=['replay','curl','predict','divergence','jacobi','project'];
 const pipes={};
 await Promise.all(names.map(async entryPoint=>{
   pipes[entryPoint]=await device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint}})
 }));
 const B=GPUBufferUsage,T=GPUTextureUsage;
 const [nx,ny,nz]=meta.dims,cells=nx*ny*nz;
 const [lo,hi]=meta.bounds,h=lo.map((x,i)=>(hi[i]-x)/meta.dims[i]);
 const reference=tex(T.TEXTURE_BINDING|T.COPY_DST|T.COPY_SRC);
 device.queue.writeTexture({texture:reference},packed,{bytesPerRow:nx*8,rowsPerImage:ny},meta.dims);
 const saved=[],slots=[];
 let source='steady',sequence,resources,bytes=0;
 function restore(enc){
   enc.copyTextureToTexture({texture:reference},{texture:vel},meta.dims)
 }
 function configure(mode,data){
   if(mode===source&&sequence===data)return;
   for(const b of saved)b.destroy();
   slots.length=saved.length=bytes=0;
   const enc=device.createCommandEncoder();
   restore(enc);device.queue.submit([enc.finish()]);
   source=mode;sequence=data;
   resources={1:reference.createView(),2:vel.createView(),3:linear,11:vel.createView()};
   const temp=()=>{
     const t=tex(T.TEXTURE_BINDING|T.STORAGE_BINDING);
     saved.push(t);bytes+=cells*8;return t.createView()
   };
   const alloc=(n,usage=B.STORAGE,data)=>{
     const b=buffer(n,usage,data);saved.push(b);bytes+=n;return {buffer:b}
   };
   if(source==='gpu'){
     const potential=device.createTexture({size:[48,48,48],dimension:'3d',format:'rgba8unorm',usage:T.TEXTURE_BINDING|T.COPY_DST});
     const seeds=new Uint8Array(4*48**3);
     let r=0x3db59217;
     for(let i=0;i<seeds.length;i++){r^=r<<13;r^=r>>>17;r^=r<<5;seeds[i]=r>>>24}
     device.queue.writeTexture({texture:potential},seeds,{bytesPerRow:192,rowsPerImage:48},[48,48,48]);
     saved.push(potential);bytes+=seeds.byteLength;
     resources[14]=potential.createView();
     resources[15]=device.createSampler({minFilter:'linear',magFilter:'linear',addressModeU:'repeat',addressModeV:'repeat',addressModeW:'repeat'});
     resources[4]=resources[5]=temp();
     resources[6]=resources[7]=temp();
     resources[8]=alloc(cells*8);
     resources[9]=alloc(cells*4);resources[10]=alloc(cells*4);
   }else if(source==='replay'){
     const n=Math.ceil(data.payload.byteLength/4)*4;
     const words=new Uint8Array(n);words.set(new Uint8Array(data.payload));
     resources[12]=alloc(n,B.STORAGE,words)
   }
   function slot(){
     const uniform=alloc(48,B.UNIFORM);
     const bind=(name,bindings,swap=false,parity=0)=>{
       const pipeline=pipes[name];
       const group=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),
         entries:bindings.map(binding=>({binding,resource:binding===0?uniform:binding===13?smoke[parity].createView():
           resources[swap&&(binding===9||binding===10)?19-binding:binding]}))});
       return pass=>{
         pass.setPipeline(pipeline);pass.setBindGroup(0,group);
         pass.dispatchWorkgroups(Math.ceil(nx/8),Math.ceil(ny/4),Math.ceil(nz/4))
       }
     };
     if(source==='replay')return {uniform,run:bind('replay',[0,1,11,12])};
     const curl=bind('curl',[0,2,4]),predict=bind('predict',[0,1,2,3,5,6,14,15]);
     const div=bind('divergence',[0,1,7,8,10],true);
     const a=bind('jacobi',[0,1,8,9,10]),b=bind('jacobi',[0,1,8,9,10],true);
     const project=[0,1].map(j=>bind('project',[0,1,7,9,11,13],false,j));
     return {uniform,run:(pass,parity)=>{
        curl(pass);predict(pass);div(pass);
        for(let i=0;i<4;i++){a(pass);b(pass)}
        project[parity](pass)
     }}
   }
   resources.slot=slot;
 }
 function advance(enc,i,step,dt,stamp={}){
   if(source==='steady')return;
   const slot=slots[i]??=resources.slot();
   let a=0,b=0,w=0;
   if(source==='replay'){
     const t=(step+1)*dt,ts=sequence.times;
     b=1;
     while(b<ts.length-1&&ts[b]<t)b++;
     a=b-1;w=Math.min(1,(t-ts[a])/(ts[b]-ts[a]));
     if(w>1-1e-8){a=b;w=0}else if(w<1e-8)w=0
   }
   const length=meta.length_m||(hi[0]-lo[0])/2.33;
   device.queue.writeBuffer(slot.uniform.buffer,0,new Float32Array([
     ...h,dt,lo[0],meta.body?.[1][0]??lo[0]+1.5*length,length,meta.speed,step,a,b,w]));
   const pass=enc.beginComputePass(stamp);
   slot.run(pass,step%2);pass.end()
 }
 return {advance,configure,restore,bytes:()=>bytes+cells*8}

}

