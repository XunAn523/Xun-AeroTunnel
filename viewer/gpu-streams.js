import * as T from 'three';
import {travel} from './trails.js';

// One indexed draw for all archived streamlines, with a shared velocity palette.
export function streamMesh(tracks,speed,stops){
 const n=tracks.reduce((s,t)=>s+t.samples.length/4,0);
 const pos=new Float32Array(n*3),data=new Float32Array(n*2),timing=new Float32Array(n*2),index=[];
 let i=0;
 for(const {samples:a,idx,isLow} of tracks){
   const times=travel(a),period=times.at(-1)||0;
   for(let j=0;j<a.length;j+=4,i++){
     timing[i*2]=times[j/4];timing[i*2+1]=period;
     pos[i*3]=a[j];pos[i*3+1]=a[j+1];pos[i*3+2]=a[j+2];
     data[i*2]=a[j+3]/(1.5*speed);data[i*2+1]=(idx+1)*(isLow?-1:1);
     if(j)index.push(i-1,i)
   }
 }
 const g=new T.BufferGeometry();
 g.setAttribute('position',new T.BufferAttribute(pos,3));
 g.setAttribute('travelTime',new T.BufferAttribute(timing,2));
 g.setAttribute('track',new T.BufferAttribute(data,2));g.setIndex(index);
 const uniforms={limits:{value:new T.Vector2()},stops:{value:stops},moving:{value:false},elapsed:{value:0}};
 const mat=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,
   vertexShader:`attribute vec2 track,travelTime;uniform float elapsed;varying float phase;uniform vec3 stops[5];uniform vec2 limits;uniform bool moving;
    varying vec4 shade;
    void main(){
      // Interpolate travel time on each continuous line. No sprite layer.
      phase=3.*(travelTime.x-elapsed)/max(.001,travelTime.y)+fract(abs(track.y)*.618034);
      float v=clamp(track.x*4.,0.,3.999999);
      int id=int(v);
      shade=vec4(mix(stops[id],stops[id+1],fract(v)),track.y<0.?.84:.53);
      gl_Position=track.y>limits.x||-track.y>limits.y?vec4(2.,2.,2.,1.):projectionMatrix*modelViewMatrix*vec4(position,1.);
    }`,
   fragmentShader:`varying vec4 shade;varying float phase;uniform bool moving;
   void main(){
     gl_FragColor=shade;
     if(moving){
       float wave=.5+.5*cos(6.2831853*phase);
       gl_FragColor.a=mix(shade.a*.42,.94,wave*wave);
     }
     #include <colorspace_fragment>
   }`
 });
 const lines=new T.LineSegments(g,mat);
 let seconds=0,last=null,frames=0;
 lines.playing=()=>lines.visible&&uniforms.moving.value&&index.length>0;
 lines.show=(a,b,play)=>{
   lines.visible=a+b>0;uniforms.limits.value.set(a,b);uniforms.moving.value=play;
   if(!lines.playing())last=null
 };
 lines.frame=(t,rate)=>{
   if(!lines.playing())return;
   if(last!==null)seconds+=Math.max(0,Math.min(t-last,100))*.00005*rate;
   last=t;uniforms.elapsed.value=seconds;frames++
 };
 lines.info=()=>({renderer:'WebGL2',active:lines.playing(),frames,seconds,reference:speed,
   tracks:tracks.length,above:uniforms.limits.value.x,below:uniforms.limits.value.y});
 return lines
}
