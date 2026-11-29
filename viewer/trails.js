// Travel time from archived OpenFOAM samples. No synthetic wind or extrapolated wake.
import * as T from 'three';
export function travel(a){
  const times=new Float64Array(a.length/4);
  for(let i=1;i<times.length;i++){
    const j=i*4;
    const ds=Math.hypot(a[j]-a[j-4],a[j+1]-a[j-3],a[j+2]-a[j-2]);
    times[i]=times[i-1]+ds/Math.max(.1,(a[j+3]+a[j-1])*.5);
  }
  return times
}
export function flowTrails(tracks,reference,ratio){
  const width=768,height=Math.max(1,tracks.length),pixels=new Float32Array(width*height*4);
  const vertices=[],duration=[],order=[];
  const heads=4,steps=48;
  tracks.forEach(({samples:a,isLow,idx},row)=>{
    if(a.length<8||a.length%4||!a.every(Number.isFinite))return;
    const times=travel(a),total=times.at(-1);
    if(!Number.isFinite(total)||total<=0)return;
    let i=1;
    // Equal travel-time spacing lets a shader interpolate without any per-frame CPU searches.
    for(let col=0;col<width;col++){
      const t=total*col/(width-1);
      while(i<times.length-1&&times[i]<t)i++;
      const f=(t-times[i-1])/(times[i]-times[i-1]||1);
      for(let k=0;k<4;k++)pixels[4*(row*width+col)+k]=a[(i-1)*4+k]*(1-f)+a[i*4+k]*f
    }
    for(let j=0;j<heads;j++)for(let k=0;k<steps;k++){
      vertices.push(row,(row*.618033989+j/heads)%1,k/(steps-1));
      duration.push(total);order.push((idx+1)*(isLow?-1:1))
    }
  });
  const map=new T.DataTexture(pixels,width,height,T.RGBAFormat,T.FloatType);
  map.magFilter=map.minFilter=T.NearestFilter;map.needsUpdate=true;
  const geo=new T.BufferGeometry();
  geo.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
  geo.setAttribute('period',new T.Float32BufferAttribute(duration,1));
  geo.setAttribute('track',new T.Float32BufferAttribute(order,1));
  const u={paths:{value:map},elapsed:{value:0},limits:{value:new T.Vector2()},pixelRatio:{value:ratio},inlet:{value:reference}};
  const mat=new T.ShaderMaterial({
    uniforms:u,transparent:true,depthWrite:false,depthTest:true,toneMapped:false,
    vertexShader:`
      uniform sampler2D paths;
      uniform float elapsed,inlet,pixelRatio;
      uniform vec2 limits;
      attribute float period,track;
      varying vec4 shade;
      void main(){
        if(track>limits.x || -track>limits.y){
          gl_Position=vec4(2.,2.,2.,1.);gl_PointSize=1.;return;
        }
        float trail=position.z;
        float phase=fract(position.y+elapsed/period);
        float f=phase-trail*min(0.065,0.018/period);
        float x=clamp(f,0.,1.)*float(textureSize(paths,0).x-1);
        ivec2 p=ivec2(int(x),int(position.x));
        vec4 flow=mix(texelFetch(paths,p,0),texelFetch(paths,ivec2(min(p.x+1,textureSize(paths,0).x-1),p.y),0),fract(x));
        vec4 mv=modelViewMatrix*vec4(flow.xyz,1.);
        gl_Position=projectionMatrix*mv;
        float speed=clamp(flow.w/(1.5*inlet),0.,1.)*4.;
        vec3 c=speed<1.?mix(vec3(.051,.044,.324),vec3(.016,.168,.468),speed):
          speed<2.?mix(vec3(.016,.168,.468),vec3(.0,.265,.226),speed-1.):
          speed<3.?mix(vec3(.0,.265,.226),vec3(.604,.246,.016),speed-2.):
          mix(vec3(.604,.246,.016),vec3(.451,.058,.023),speed-3.);
        float fade=smoothstep(0.,.012,f)*(1.-smoothstep(.985,1.,f));
        shade=vec4(c*(.7+.30*trail),fade*pow(1.-trail,1.65));
        gl_PointSize=clamp(7.0/max(2.,-mv.z),.55,1.8)*(1.6+2.5*pow(1.-trail,6.))*pixelRatio;
      }`,
    fragmentShader:`
      varying vec4 shade;
      void main(){
        float r=length(gl_PointCoord-.5);
        if(r>.5||shade.a<=.001)discard;
        gl_FragColor=vec4(shade.rgb,shade.a*(1.-smoothstep(.30,.50,r)));
        #include <colorspace_fragment>
      }`
  });
  const points=new T.Points(geo,mat);points.frustumCulled=false;points.renderOrder=2;
  let seconds=0,last=null,frames=0;
  return {points,
    show(above,below,play){
      u.limits.value.set(above,below);
      points.visible=!!(play&&(above+below)&&vertices.length);
      if(!points.visible)last=null
    },
    frame(t,rate){
      if(last!==null)seconds+=Math.max(0,Math.min(t-last,100))*.00005*rate;
      last=t;u.elapsed.value=seconds;frames++
    },
    info:()=>({renderer:'WebGL2',active:points.visible,frames,seconds,reference,tracks:tracks.length,
      above:u.limits.value.x,below:u.limits.value.y})
  }
}