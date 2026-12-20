import * as T from 'three';

// Keep the indexed surface. An interpolated invalid flag masks unmatched triangles.
export function pressureSurface(renderer,mesh,cam,raw,palette){
 const geometry=mesh.geometry,uniforms={
   stops:{value:palette},span:{value:1},filterSign:{value:0},isolines:{value:false},
   opacity:{value:1},pick:{value:false}
 };
 const mat=new T.ShaderMaterial({uniforms,side:T.DoubleSide,toneMapped:false,
    vertexShader:`
      attribute float coefficient;
      varying vec2 field;
      void main(){
        field=isnan(coefficient)||isinf(coefficient)?vec2(0.,1.):vec2(coefficient,0.);
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      uniform vec3 stops[6];uniform float negative,span,opacity,filterSign;
      uniform bool pick,isolines; varying vec2 field;
      void main(){
        float p=field.x;bool invalid=field.y>0.;
        if(pick){
          uint b=invalid?0x7fc00000u:floatBitsToUint(p);
          gl_FragColor=vec4(uvec4(b,b>>8,b>>16,b>>24)&255u)/255.;return;
        }
        float x=.6+(p<0.?.6:.4)*p/(p<0.?span*negative:span);
        float t=clamp(x*5.,0.,4.99999);int i=int(t);
        vec3 rgb=mix(stops[i],stops[i+1],fract(t));
        float line=abs(fract(t*4.+.5)-.5)/max(fwidth(t*4.),.001);
        if(isolines)rgb*=.55+.45*smoothstep(.3,1.1,line);
        if(invalid||filterSign*p<0.)rgb=vec3(.376,.407,.445);
        gl_FragColor=vec4(rgb,opacity);
        #include <colorspace_fragment>
      }`
 });
 uniforms.negative={value:1.5};
 const value=new T.BufferAttribute(raw,1);
 geometry.setAttribute('coefficient',value);
 const target=new T.WebGLRenderTarget(1,1,{type:T.UnsignedByteType,depthBuffer:true});
 const pixel=new Uint8Array(4),eye=cam.clone(),clear=new T.Color();
 // Render one camera pixel into a private non-MSAA buffer. No CPU triangle traversal.
 function read(x,y){
   const canvas=renderer.domElement,w=canvas.clientWidth,h=canvas.clientHeight;
   eye.copy(cam);eye.setViewOffset(w,h,Math.floor(x),Math.floor(y),1,1);
   const old=renderer.getRenderTarget(),alpha=renderer.getClearAlpha();
   renderer.getClearColor(clear);
   uniforms.pick.value=true;
   const transparent=mat.transparent;
   try{
     mat.transparent=false;
     renderer.setRenderTarget(target);renderer.setClearColor(0xffffff,1);
     renderer.render(mesh,eye);renderer.readRenderTargetPixels(target,0,0,1,1,pixel);
   }finally{
     renderer.setRenderTarget(old);renderer.setClearColor(clear,alpha);
     mat.transparent=transparent;uniforms.pick.value=false
   }
   return pixel.every(x=>x===255)?null:new DataView(pixel.buffer).getFloat32(0,true)
 }
 let delta=0,range=1;
 function update({scale=range,opacity=uniforms.opacity.value,sign=uniforms.filterSign.value,lines=uniforms.isolines.value}={}){
   range=Math.min(3,Math.max(.2,scale));
   uniforms.span.value=range*(delta||1);uniforms.negative.value=delta?1:1.5;
   uniforms.filterSign.value=sign;uniforms.isolines.value=lines;uniforms.opacity.value=opacity;
   mat.transparent=opacity<1;mat.depthWrite=opacity>=1;
   return range
 }
 return {mat,read,update,difference(a,span){
    if(a&&(a.length!==raw.length||!(span>0)))throw Error('压力网格或范围不一致');
    value.array=a?(a instanceof Float32Array?a:Float32Array.from(a)):raw;value.needsUpdate=true;
    delta=a?span:0;update()
 }}
}

// Position and object ID share one floating-point pixel, including Shift-click seats.
export function assemblyPicker(renderer,cam){
 const fallback=new T.Raycaster();
 const floatOK=renderer.extensions.has('EXT_color_buffer_float');
 const target=new T.WebGLRenderTarget(1,1,{type:T.FloatType,depthBuffer:true});
 const eye=cam.clone(),scene=new T.Scene(),pixel=new Float32Array(4),saved=new T.Color();
 const materials=[];
 return (objects,x,y)=>{
   const w=renderer.domElement.clientWidth,h=renderer.domElement.clientHeight;
   if(!floatOK){
     fallback.setFromCamera(new T.Vector2(2*x/w-1,1-2*y/h),cam);
     return fallback.intersectObjects(objects,false)[0]
   }
   eye.copy(cam);eye.setViewOffset(w,h,Math.floor(x),Math.floor(y),1,1);
   scene.clear();
   objects.forEach((item,i)=>{
     if(!materials[i])materials[i]=new T.ShaderMaterial({side:T.DoubleSide,uniforms:{id:{value:i+1}},
       clipping:true,clipIntersection:true,
       vertexShader:`
         #include <clipping_planes_pars_vertex>
         varying vec3 xyz;
         void main(){
           xyz=position;vec4 mvPosition=modelViewMatrix*vec4(position,1.);
           gl_Position=projectionMatrix*mvPosition;
           #include <clipping_planes_vertex>
         }`,
       fragmentShader:`
         #include <clipping_planes_pars_fragment>
         varying vec3 xyz;uniform float id;
         void main(){
           #include <clipping_planes_fragment>
           gl_FragColor=vec4(xyz,id);
         }`
     });
     materials[i].clippingPlanes=item.material.clippingPlanes;
     scene.add(new T.Mesh(item.geometry,materials[i]))
   });
   const old=renderer.getRenderTarget(),alpha=renderer.getClearAlpha();renderer.getClearColor(saved);
   try{
      renderer.setRenderTarget(target);renderer.setClearColor(0,0);renderer.render(scene,eye);
      renderer.readRenderTargetPixels(target,0,0,1,1,pixel);
   }finally{renderer.setRenderTarget(old);renderer.setClearColor(saved,alpha);scene.clear()}
   if(pixel[3])return {object:objects[pixel[3]-1],point:new T.Vector3().fromArray(pixel)}
 }
}

export function frameStats(renderer){
 const gl=renderer.getContext(),debug=gl.getExtension('WEBGL_debug_renderer_info');
 const name=debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):'未知适配器';
 const software=/swiftshader|llvmpipe|software|basic render/i.test(name);
 let frames=0,last=0,dt=[];
 return {tick(t){
   if(t-last<180&&last>0)dt.push(t-last);else dt=[];
   if(dt.length>90)dt.shift();last=t;frames++
 },read(){
   const a=dt.slice().sort((a,b)=>a-b);
   return {name,software,frames,fps:a.length>2&&performance.now()-last<350?1000*a.length/a.reduce((x,y)=>x+y):0,
      p95:a[Math.floor(a.length*.95)]||0,draws:renderer.info.render.calls,triangles:renderer.info.render.triangles}
 }}
}
