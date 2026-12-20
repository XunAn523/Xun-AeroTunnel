// One WebGPU dispatch builds steady pathlines. WebGL2 plays the resulting texture
// in the same depth buffer as the car. No CPU position readback during playback.
import * as T from 'three';
let shared;
async function device(){
 if(!navigator.gpu)throw Error('当前浏览器无 WebGPU，请使用已有动态流线');
 if(!shared){
   const adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
   if(!adapter||adapter.info?.isFallbackAdapter)throw Error('未找到 WebGPU 硬件适配器');
   shared=await adapter.requestDevice();
   shared.lost.then(()=>{shared=null})
 }
 return shared
}
export async function advect(meta,velocity){
 const d=await device(),{dims:[nx,ny,nz],bounds:[lo,hi],speed}=meta;
 const size=hi.map((x,i)=>x-lo[i]),rows=2048,steps=320,dt=size[0]/(speed*230);
 const code=`
 @group(0) @binding(0) var<storage,read> field:array<vec4f>;
 @group(0) @binding(1) var<storage,read_write> paths:array<vec4f>;
 const dims=vec3i(${nx},${ny},${nz});
 const low=vec3f(${lo.join(',')});
 const span=vec3f(${size.join(',')});
 fn sampleU(p:vec3f)->vec4f {
   let q=(p-low)/span*vec3f(dims)-.5;
   let a=vec3i(floor(q));
   if(any(a<vec3i(0))||any(a+vec3i(1)>=dims)){return vec4f(0.);}
   let f=fract(q);
   var v=vec4f(0.);
   for(var j=0;j<8;j++){
     let i=vec3i(j&1,(j>>1)&1,(j>>2)&1);
     let b=a+i;
     let w=select(1.-f,f,i==vec3i(1));
     v+=field[(b.z*dims.y+b.y)*dims.x+b.x]*w.x*w.y*w.z;
   }
   return v;
 }
 @compute @workgroup_size(64)
 fn main(@builtin(global_invocation_id) index:vec3u){
   let id=i32(index.x);
   var p=low+span*vec3f(.015,(f32(id%64)+.5)/64.,(f32(id/64)+.5)/32.);
   for(var j=0;j<${steps};j++){
     let v=sampleU(p);
     if(v.w<.999||length(v.xyz)<.01){break;}
     let mid=sampleU(p+v.xyz*${dt*.5});
     if(mid.w<.999){break;}
     paths[id*${steps}+j]=vec4f(p,length(v.xyz)/f32(${speed}));
     p+=mid.xyz*${dt};
   }
 }`;
 const buffers=[];
 function create(size,usage){const b=d.createBuffer({size,usage});buffers.push(b);return b}
 try{
   const n=steps*rows*16,input=create(velocity.byteLength,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST),
     out=create(n,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC),read=create(n,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
   d.queue.writeBuffer(input,0,velocity);
   const pipe=await d.createComputePipelineAsync({layout:'auto',compute:{module:d.createShaderModule({code}),entryPoint:'main'}});
   const group=d.createBindGroup({layout:pipe.getBindGroupLayout(0),entries:[input,out].map((buffer,binding)=>({binding,resource:{buffer}}))});
   const encoder=d.createCommandEncoder(),pass=encoder.beginComputePass();
   pass.setPipeline(pipe);pass.setBindGroup(0,group);pass.dispatchWorkgroups(rows/64);pass.end();
   encoder.copyBufferToBuffer(out,0,read,0,n);d.queue.submit([encoder.finish()]);
   await read.mapAsync(GPUMapMode.READ);
   const pixels=new Float32Array(read.getMappedRange().slice(0));read.unmap();
   if(!pixels.some((x,i)=>i%4===3&&x>0))throw Error('速度场内没有有效轨迹');
   const map=new T.DataTexture(pixels,steps,rows,T.RGBAFormat,T.FloatType);map.needsUpdate=true;
   const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(new Float32Array(rows*12*3),3));
   const uniforms={paths:{value:map},tick:{value:0},density:{value:.45}};
   const mat=new T.ShaderMaterial({uniforms,depthWrite:false,transparent:true,
     vertexShader:`uniform sampler2D paths; uniform float tick,density; varying float strength;
      void main(){
        int row=gl_VertexID/12;
        float t=mod(tick+float(gl_VertexID%12)*26.667+fract(float(row)*.618034)*26.,319.);
        vec4 a=texelFetch(paths,ivec2(int(t),row),0),b=texelFetch(paths,ivec2(int(t)+1,row),0);
        strength=a.w;
        gl_Position=min(a.w,b.w)>0.&&fract(float(gl_VertexID)*.75487766)<density?projectionMatrix*modelViewMatrix*vec4(mix(a.xyz,b.xyz,fract(t)),1.):vec4(3.,3.,3.,1.);
        gl_PointSize=2.45;
      }`,
     fragmentShader:`varying float strength;
       void main(){if(distance(gl_PointCoord,vec2(.5))>.5)discard;
        vec3 c=strength<=1.?mix(vec3(.11,.32,.77),vec3(.03,.55,.65),smoothstep(.4,1.,strength)):
           mix(vec3(.03,.55,.65),vec3(.99,.37,.02),smoothstep(1.,1.38,strength));
        gl_FragColor=vec4(c,.78);}`
   });
   const points=new T.Points(g,mat);points.frustumCulled=false;
   let previous=0;
   return {points,density(x){uniforms.density.value=x},update(t,rate){
      if(previous)uniforms.tick.value+=Math.min(t-previous,60)*.00005*rate/dt;
      previous=t
   },dispose(){g.dispose();mat.dispose();map.dispose()}}
 }finally{buffers.forEach(b=>b.destroy())}
}
