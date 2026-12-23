'use strict';
// One instance per archived triangle. Change only uniforms when selecting a metric.
const gpuRegions=(()=>{
 function pipeline(gl,vs,fs){
   const p=gl.createProgram();
   for(const [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
     const sh=gl.createShader(type);
     gl.shaderSource(sh,'#version 300 es\nprecision highp float;precision highp int;\n'+src);
     gl.compileShader(sh);
     if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
     gl.attachShader(p,sh);gl.deleteShader(sh)
   }
   gl.linkProgram(p);
   if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
   gl.useProgram(p);
   return k=>gl.getUniformLocation(p,k)
 }
 function upload(gl,data,stride,attrs){
   const buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buf);
   gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
   for(const [id,n,offset] of attrs){
     gl.enableVertexAttribArray(id);gl.vertexAttribPointer(id,n,gl.FLOAT,false,stride*4,offset*4);
     gl.vertexAttribDivisor(id,1)
   }
 }
 const signed=`vec3 signedColor(float x){return mix(vec3(188.,198.,210.),x<0.?vec3(19.,134.,240.):vec3(248.,74.,38.),sqrt(clamp(abs(x),0.,1.)))/255.;}`;
 function surface(canvas,{wall,vertical,r,count}){
   if(r.regions.length>128)return null;
   const gl=canvas.getContext('webgl2',{antialias:false,preserveDrawingBuffer:true});
   if(!gl)return null;
   const loc=pipeline(gl,`
     layout(location=0)in vec3 a;layout(location=1)in vec3 b;layout(location=2)in vec3 c;
     layout(location=3)in vec3 drag;layout(location=4)in float separation;layout(location=5)in vec3 load;
     uniform mat3 frame;uniform vec3 origin;uniform vec2 zoom;
     uniform float bands[128],wb,q;uniform int selected,metric,mode;
     out vec3 pt;flat out vec3 color;flat out int zone;
     ${signed}
     void main(){
       pt=frame*((gl_VertexID==0?a:gl_VertexID==1?b:c)-origin);
       gl_Position=vec4(pt.xy*zoom,-pt.z*.08,1.);
       zone=int(drag.x);
       float value=bands[zone];
       if(mode==1)value=(metric==1?drag.z/.015:metric==2?drag.y:drag.y+drag.z)/q;
       if(mode==2){
         float total=load.x+load.y;
         value=(metric==3?.5*total-load.z/wb:metric==4?.5*total+load.z/wb:metric==5?load.x:metric==6?load.y/.015:total)/q;
       }
       color=signedColor(value);
       if(mode==3)color=(separation==0.?vec3(102,116,133):separation==1.?vec3(73,176,201):separation==2.?vec3(255,207,67):vec3(255,63,36))/255.;
       if(selected>=0&&selected!=zone)color=vec3(66,78,95)/255.;
     }`,`
     in vec3 pt;flat in vec3 color;flat in int zone;uniform bool picking;out vec4 frag;
     void main(){
       vec3 n=normalize(cross(dFdx(pt),dFdy(pt)));
       float light=.72+.30*abs(dot(n,normalize(vec3(.1,.6,.9))));
       frag=picking?vec4(float(zone+1)/255.,0.,0.,1.):vec4(light*color,1.);
     }`);
   gl.enable(gl.DEPTH_TEST);gl.disable(gl.DITHER);
   upload(gl,wall,14,[[0,3,0],[1,3,3],[2,3,6],[3,3,9],[4,1,13]]);
   upload(gl,vertical,3,[[5,3,0]]);
   gl.uniform1f(loc('wb'),r.wheelbase_m);gl.uniform1f(loc('q'),r.q_Pa);
   const draw=()=>{gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.drawArraysInstanced(gl.TRIANGLES,0,3,count)};
   return {
     paint(s){
       gl.uniform1i(loc('selected'),r.regions.findIndex(t=>t.key===s.key));
       gl.uniform1i(loc('mode'),s.mode==='separation'?3:s.local?2:s.mode==='density'?1:0);
       gl.uniform1i(loc('metric'),['','viscous_N','pressure_N','front_down_N','rear_down_N','pressure_down_N','viscous_down_N'].indexOf(s.metric));
       gl.uniform1fv(loc('bands[0]'),Float32Array.from(r.regions,t=>(s.values[t.key]||0)/s.span))
     },
     draw(f,o,z,w,h){
       gl.viewport(0,0,w,h);gl.uniformMatrix3fv(loc('frame'),false,f);
       gl.uniform3fv(loc('origin'),o);gl.uniform2f(loc('zoom'),2*z/w,2*z/h);draw()
     },
     pick({x,y}){
       const pixel=new Uint8Array(4),u=Math.floor(x),v=canvas.height-1-Math.floor(y);
       gl.enable(gl.SCISSOR_TEST);gl.scissor(u,v,1,1);gl.uniform1i(loc('picking'),1);
       draw();gl.readPixels(u,v,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
       gl.uniform1i(loc('picking'),0);draw();gl.disable(gl.SCISSOR_TEST);
       return r.regions[pixel[0]-1]?.key||''
     },
     close(){gl.getExtension('WEBGL_lose_context')?.loseContext()}
   }
 }
 // Both cross-sections share a reusable offscreen context. Render native
 // triangles, including the velocity lookup used by arrows and pointer probes.
 let cut,gl,loc;
 function wake(ctx,u,w,h,x0,width,height,side,station,speed,previous){
   if(!cut){
     cut=document.createElement('canvas');gl=cut.getContext('webgl2',{antialias:false,preserveDrawingBuffer:true});
     if(!gl)return null;
     loc=pipeline(gl,`
       layout(location=0)in vec3 a;layout(location=1)in vec3 b;layout(location=2)in vec3 c;
       layout(location=3)in vec3 v;layout(location=4)in float d;
       uniform bool side;uniform float station,x0,speed;uniform vec2 span;
       flat out float ratio;flat out int face;
       void main(){
         vec3 p=gl_VertexID==0?a:gl_VertexID==1?b:c;
         vec2 uv=vec2((side?p.x:p.y)-x0,p.z)/span;
         gl_Position=abs(d-station)<.0001?vec4(2.*uv-1.,0.,1.):vec4(3.,3.,3.,1.);
         ratio=v.x/speed;face=gl_InstanceID+1;
       }`,`
       flat in float ratio;flat in int face;out vec4 frag;
       uniform bool pick,diff;uniform sampler2D prev;
       ${signed}
       void main(){
         if(pick){frag=vec4(float(face&255),float((face>>8)&255),float((face>>16)&255),255.)/255.;return;}
         float x=ratio;
         vec3 rgb=x<0.?vec3(239,56,75):x<.55?mix(vec3(255,143,31),vec3(252,217,90),x/.55):
            x<.9?mix(vec3(252,217,90),vec3(33,184,198),(x-.55)/.35):mix(vec3(33,184,198),vec3(32,60,145),clamp((x-.9)/.28,0.,1.));
         if(diff){float old=texelFetch(prev,ivec2(gl_FragCoord.xy),0).r;if(isnan(old))discard;rgb=255.*signedColor((x-old)/.4);}
         frag=vec4(rgb/255.,1.);
       }`);
     gl.disable(gl.DITHER);gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
     for(const key of [gl.TEXTURE_MAG_FILTER,gl.TEXTURE_MIN_FILTER])gl.texParameteri(gl.TEXTURE_2D,key,gl.NEAREST)
   }
   if(!gl||gl.isContextLost())return null;
   cut.width=w;cut.height=h;gl.viewport(0,0,w,h);
   upload(gl,u,15,[[0,3,6],[1,3,9],[2,3,12],[3,3,3],[4,1,0]]);
   gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
   gl.texImage2D(gl.TEXTURE_2D,0,gl.R32F,w,h,0,gl.RED,gl.FLOAT,previous||null);
   gl.uniform1i(loc('side'),+side);gl.uniform1i(loc('diff'),+!!previous);
   gl.uniform1f(loc('x0'),x0);gl.uniform1f(loc('speed'),speed);gl.uniform2f(loc('span'),width,height);gl.uniform1f(loc('station'),station);
   function render(pick){gl.uniform1i(loc('pick'),pick);gl.clear(gl.COLOR_BUFFER_BIT);gl.drawArraysInstanced(gl.TRIANGLES,0,3,u.length/15)}
   render(0);ctx.drawImage(cut,0,0);render(1);
   const ids=new Uint8Array(w*h*4);gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,ids);
   gl.deleteBuffer(gl.getParameter(gl.ARRAY_BUFFER_BINDING));
   return ids
 }
 return {surface,wake}
})();
