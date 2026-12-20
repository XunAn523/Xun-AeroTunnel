import * as T from 'three';

// One indexed draw for all archived streamlines, with a shared velocity palette.
export function streamMesh(tracks,speed,stops){
 const n=tracks.reduce((s,t)=>s+t.samples.length/4,0);
 const pos=new Float32Array(n*3),data=new Float32Array(n*2),index=[];
 let i=0;
 for(const {samples:a,idx,isLow} of tracks){
   for(let j=0;j<a.length;j+=4,i++){
     pos[i*3]=a[j];pos[i*3+1]=a[j+1];pos[i*3+2]=a[j+2];
     data[i*2]=a[j+3]/(1.5*speed);data[i*2+1]=(idx+1)*(isLow?-1:1);
     if(j)index.push(i-1,i)
   }
 }
 const g=new T.BufferGeometry();
 g.setAttribute('position',new T.BufferAttribute(pos,3));
 g.setAttribute('track',new T.BufferAttribute(data,2));g.setIndex(index);
 const uniforms={limits:{value:new T.Vector2()},stops:{value:stops},moving:{value:false}};
 const mat=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,
   vertexShader:`attribute vec2 track;uniform vec3 stops[5];uniform vec2 limits;uniform bool moving;
    varying vec4 shade;
    void main(){
      float v=clamp(track.x*4.,0.,3.999999);
      int id=int(v);
      shade=vec4(mix(stops[id],stops[id+1],fract(v)),track.y<0.?(moving?.42:.84):(moving?.22:.53));
      gl_Position=track.y>limits.x||-track.y>limits.y?vec4(2.,2.,2.,1.):projectionMatrix*modelViewMatrix*vec4(position,1.);
    }`,
   fragmentShader:`varying vec4 shade;
   void main(){
     gl_FragColor=shade;
     #include <colorspace_fragment>
   }`
 });
 const lines=new T.LineSegments(g,mat);
 lines.show=(a,b,play)=>{lines.visible=a+b>0;uniforms.limits.value.set(a,b);uniforms.moving.value=play};
 return lines
}
