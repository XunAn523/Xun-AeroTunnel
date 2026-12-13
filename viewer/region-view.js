'use strict';
const regionView=(()=>{
 const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
 const neutral=[188,198,210],inc=[248,74,38],dec=[19,134,240];
 const mix=(a,b,t)=>[a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),a[2]+t*(b[2]-a[2])];
 const sign=x=>mix(neutral,x<0?dec:inc,Math.sqrt(clamp(Math.abs(x))));
 const sep=[[102,116,133],[73,176,201],[255,207,67],[255,63,36]];
 async function read(r,signal){
   const get=async suffix=>{
     const request=()=>fetch('/api/region-field/'+r.field_id+suffix,{signal});
     let res=await request();
     if(res.status>=500&&!signal?.aborted){
        await new Promise(f=>setTimeout(f,800));
        res=await request()
     }
     if(!res.ok)throw Error('场数据读取失败 '+res.status);
     return res.arrayBuffer()
   };
   const [buf,loads]=await Promise.all([get(''),get('?vertical=true')]);
   const [version,count,slices]=new Uint32Array(buf,0,3);
   if(loads.byteLength!==count*12)throw Error('垂向壁面数据长度不符');
   const vertical=new Float32Array(loads);
   if(!vertical.every(Number.isFinite))throw Error('垂向壁面数据无效');
   if(version!==1||buf.byteLength!==12+4*(14*count+15*slices))throw Error('末场网格长度不符');
   const wall=new Float32Array(buf,12,count*14),wake=new Float32Array(buf,12+count*56);
   const pos=new Float32Array(count*9);
   for(let i=0;i<count;i++)for(let j=0;j<9;j++)pos[i*9+j]=wall[i*14+j];
   return {r,wall,wake,pos,count,vertical}
 }
 // Rasterize the actual triangles at pixel centres; shared by wake cuts and CPU fallback.
 function triangle(x0,y0,x1,y1,x2,y2,w,h,visit){
    const ax=x1-x0,ay=y1-y0,bx=x2-x0,by=y2-y0,z=ax*by-ay*bx;
    if(Math.abs(z)<1e-7)return;
    const l=Math.max(0,Math.ceil(Math.min(x0,x1,x2)-.5)),r=Math.min(w-1,Math.floor(Math.max(x0,x1,x2)-.5));
    const t=Math.max(0,Math.ceil(Math.min(y0,y1,y2)-.5)),b=Math.min(h-1,Math.floor(Math.max(y0,y1,y2)-.5));
    for(let y=t;y<=b;y++)for(let x=l;x<=r;x++){
       const px=x+.5-x0,py=y+.5-y0,u=(px*by-py*bx)/z,v=(py*ax-px*ay)/z;
       if(u>=-1e-6&&v>=-1e-6&&u+v<=1.000001)visit(y*w+x,u,v)
    }
 }
 function gpu(canvas,pos){
    const gl=canvas.getContext('webgl2',{antialias:true,alpha:true,preserveDrawingBuffer:true});
    if(!gl)return null;
    const program=gl.createProgram();
    for(const [type,src] of [[gl.VERTEX_SHADER,'layout(location=0) in vec3 xyz;layout(location=1) in vec3 rgb;uniform mat3 frame; uniform vec3 origin; uniform vec2 zoom;out vec3 pt;out vec3 color;void main(){pt=frame*(xyz-origin);color=rgb;gl_Position=vec4(pt.xy*zoom,-pt.z*.08,1.);}'],
       [gl.FRAGMENT_SHADER,'in vec3 pt;in vec3 color;out vec4 frag;void main(){vec3 n=normalize(cross(dFdx(pt),dFdy(pt)));float s=.72+.30*abs(dot(n,normalize(vec3(.1,.6,.9))));frag=vec4(s*color,1.);}']]){
      const sh=gl.createShader(type);gl.shaderSource(sh,'#version 300 es\nprecision highp float;\n'+src);gl.compileShader(sh);
      if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
      gl.attachShader(program,sh);gl.deleteShader(sh)
    }
    gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('显卡无法创建分区视图');
    gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
    const buffers=[gl.createBuffer(),gl.createBuffer()];
    buffers.forEach((buf,i)=>{
       gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.enableVertexAttribArray(i);
       gl.vertexAttribPointer(i,3,i?gl.UNSIGNED_BYTE:gl.FLOAT,!!i,0,0);
       if(!i)gl.bufferData(gl.ARRAY_BUFFER,pos,gl.STATIC_DRAW)
    });
    return {
      paint(c){gl.bindBuffer(gl.ARRAY_BUFFER,buffers[1]);gl.bufferData(gl.ARRAY_BUFFER,c,gl.DYNAMIC_DRAW)},
      draw(f,o,s,w,h){
        gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
        gl.uniformMatrix3fv(gl.getUniformLocation(program,'frame'),false,f);
        gl.uniform3fv(gl.getUniformLocation(program,'origin'),o);
        gl.uniform2f(gl.getUniformLocation(program,'zoom'),2*s/w,2*s/h);
        gl.drawArrays(gl.TRIANGLES,0,pos.length/3)
      },
      close(){buffers.forEach(b=>gl.deleteBuffer(b));gl.deleteProgram(program);gl.getExtension('WEBGL_lose_context')?.loseContext()}
    }
 }
 function surface(canvas,data){
    const {pos,wall,count,r}=data,gl=gpu(canvas,pos),color=new Uint8Array(count*9);
    const [lo,hi]=r.bounds,L=hi[0]-lo[0],H=hi[2];
    const origin=[(lo[0]+hi[0])/2,0,H*.55];
    let last,painted='';
    function draw(state,fast=false){
      const {mode,key,metric,values,span,az,el,scale}=state;
      const signature=[mode,key,metric,span,state.local].join('/');
      if(painted!==signature){
        const local=i=>{
           const p=data.vertical[3*i],v=data.vertical[3*i+1],m=data.vertical[3*i+2]/r.wheelbase_m;
           return sign((metric==='front_down_N'?(p+v)/2-m:metric==='rear_down_N'?(p+v)/2+m:
             metric==='pressure_down_N'?p:metric==='viscous_down_N'?v/.015:p+v)/r.q_Pa)
        };
        const bands=r.regions.map(q=>sign(values[q.key]/span));
        for(let i=0;i<count;i++){
           const j=14*i,k=wall[j+9],reg=r.regions[k].key;
           const c=key&&reg!==key?[66,78,95]:mode==='separation'?sep[wall[j+13]]:
             state.local?local(i):mode==='density'?sign((metric==='viscous_N'?wall[j+11]/.015:metric==='pressure_N'?wall[j+10]:wall[j+10]+wall[j+11])/r.q_Pa):bands[k];
           const p=i*9;
           for(let a=0;a<3;a++)color[p+a]=color[p+a+3]=color[p+a+6]=Math.round(c[a])
        }
        gl?.paint(color);painted=signature
      }
      const c=Math.cos(az),s=Math.sin(az),a=Math.cos(el),b=Math.sin(el),f=[c,-s*b,s*a,s,c*b,-c*a,0,a,b];
      const dpr=gl?Math.min(devicePixelRatio,2):fast?.68:Math.min(1.4,devicePixelRatio);
      const w=Math.max(2,Math.round(canvas.clientWidth*dpr)),h=Math.max(2,Math.round(canvas.clientHeight*dpr));
      if(w!==canvas.width||h!==canvas.height){canvas.width=w;canvas.height=h}
      const z=scale*.91*Math.min(w/(L*Math.abs(c)+2*hi[1]*Math.abs(s)),h/(H*1.19*Math.abs(a)+(L*Math.abs(s)+2*hi[1]*Math.abs(c))*Math.abs(b)));
      last={w,h,z,f};
      if(gl)return gl.draw(f,origin,z,w,h);
      raster()
    }
    function raster(pick=null){
       const {w,h,z,f}=last;
       const ctx=pick?null:canvas.getContext('2d'),img=ctx?.createImageData(w,h),pixels=img?.data;
       const depth=new Float32Array(pick?1:w*h).fill(-Infinity);
       const t=new Float64Array(9);
       let found='';
       for(let i=0;i<count;i++){
          const j=9*i;
          for(let k=0;k<9;k+=3){
            const x=pos[j+k]-origin[0],y=pos[j+k+1],v=pos[j+k+2]-origin[2];
            t[k]=w/2+z*(f[0]*x+f[3]*y)-(pick?pick.x-.5:0);
            t[k+1]=h/2-z*(f[1]*x+f[4]*y+f[7]*v)-(pick?pick.y-.5:0);
            t[k+2]=z*(f[2]*x+f[5]*y+f[8]*v)
          }
          if(pick&&(Math.min(t[0],t[3],t[6])>.5||Math.max(t[0],t[3],t[6])<.5||
              Math.min(t[1],t[4],t[7])>.5||Math.max(t[1],t[4],t[7])<.5))continue;
          const x=t[3]-t[0],y=t[4]-t[1],u=t[6]-t[0],v=t[7]-t[1],e=t[5]-t[2],g=t[8]-t[2];
          const nx=y*g-e*v,ny=e*u-x*g,nz=x*v-y*u;
          const gain=.72+.28*Math.abs(.1*nx-.6*ny+.9*nz)/Math.max(1e-10,Math.sqrt(nx*nx+ny*ny+nz*nz));
          triangle(t[0],t[1],t[3],t[4],t[6],t[7],pick?1:w,pick?1:h,(p,l,m)=>{
             const at=t[2]+l*e+m*g;
             if(at<=depth[p])return;
             depth[p]=at;
             if(pick){found=r.regions[wall[14*i+9]].key;return}
             p*=4;pixels[p]=color[j]*gain;pixels[p+1]=color[j+1]*gain;pixels[p+2]=color[j+2]*gain;pixels[p+3]=255
          })
       }
       if(!pick)ctx.putImageData(img,0,0);
       return found
    }
    return {draw,pick(e){const a=canvas.getBoundingClientRect();return last?raster({x:(e.clientX-a.left)/a.width*last.w,y:(e.clientY-a.top)/a.height*last.h}):''},
      close(){gl?.close()},backend:gl?'gpu':'cpu'}
 }
 const ramp=x=>x<0?[239,56,75]:x<.55?mix([255,143,31],[252,217,90],x/.55):
   x<.9?mix([252,217,90],[33,184,198],(x-.55)/.35):mix([33,184,198],[32,60,145],clamp((x-.9)/.28));
 function wake(canvas,data,station,vectors,previous=null){
   const {r,wake:u}=data,[lo,hi]=r.bounds,L=hi[0]-lo[0],side=station<0,U=r.speed_kmh/3.6;
   const width=side?1.45*L:2.6*Math.max(-lo[1],hi[1]),height=1.35*hi[2];
   const x0=side?hi[0]-.45*L:-width/2;
   const w=900,h=Math.round(w*height/width),scale=w/width;
   canvas.width=w;canvas.height=h;
   const ctx=canvas.getContext('2d'),vel=new Float32Array(w*h).fill(NaN),index=new Int32Array(w*h).fill(-1);
   const img=ctx.createImageData(w,h),buf=img.data;
   for(let j=0;j<u.length;j+=15){
      if(Math.abs(u[j]-station)>1e-4)continue;
      const a=j+(side?6:7),ux=u[j+3]/U;
      triangle((u[a]-x0)*scale,h-u[j+8]*scale,(u[a+3]-x0)*scale,h-u[j+11]*scale,(u[a+6]-x0)*scale,h-u[j+14]*scale,w,h,i=>{
         vel[i]=ux;index[i]=j
      })
   }
   for(let i=0;i<vel.length;i++){
     if(index[i]<0||previous&&!Number.isFinite(previous[i]))continue;
     const c=previous?sign((vel[i]-previous[i])/.4):ramp(vel[i]);
     buf.set(c,4*i);buf[4*i+3]=255
   }
   ctx.putImageData(img,0,0);
   if(vectors&&!previous){
     ctx.strokeStyle='rgba(3,19,37,.76)';ctx.lineWidth=1.65;
     for(let y=16;y<h;y+=32)for(let x=16;x<w;x+=32){
        const j=index[y*w+x];if(j<0)continue;
        const ax=u[j+(side?3:4)]/U,ay=-u[j+5]/U,s=Math.hypot(ax,ay);
        if(s<.025)continue;
        ctx.save();ctx.translate(x,y);ctx.rotate(Math.atan2(ay,ax));const len=clamp(24*s,7,23);
        ctx.beginPath();ctx.moveTo(-len/2,0);ctx.lineTo(len/2,0);ctx.lineTo(len/2-4,-3);ctx.moveTo(len/2,0);ctx.lineTo(len/2-4,3);ctx.stroke();ctx.restore()
     }
   }
   if(side){
     const x=Math.round((hi[0]-x0)*scale);
     ctx.setLineDash([6,5]);ctx.strokeStyle='rgba(255,255,255,.8)';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()
   }
   canvas.onpointermove=e=>{
      const box=canvas.getBoundingClientRect();
      const px=Math.floor((e.clientX-box.left)/box.width*w),py=Math.floor((e.clientY-box.top)/box.height*h);
      const i=py*w+px,j=index[i],el=canvas.parentElement.querySelector('.rgProbe');
      if(j==null||j<0||(previous&&!Number.isFinite(previous[i]))){el.hidden=true;return}
      const xy=side?'距尾端 '+(x0+(px+.5)/scale-hi[0]).toFixed(2):'Y '+(x0+(px+.5)/scale).toFixed(2);
      el.textContent=xy+' m · Z '+((h-py-.5)/scale).toFixed(2)+' m · '+(previous?'ΔUx '+((vel[i]-previous[i])*U).toFixed(2)+' m/s':
        'Ux '+u[j+3].toFixed(2)+' m/s · Ux/U∞ '+vel[i].toFixed(2));
      el.hidden=false;
   };
   canvas.onpointerleave=()=>{canvas.parentElement.querySelector('.rgProbe').hidden=true};
   return vel
 }
 return {read,surface,wake}
})();
