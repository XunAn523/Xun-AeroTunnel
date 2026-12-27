import {BufferGeometry,BufferAttribute,EdgesGeometry} from 'three';
import {travel} from './trails.js';
import {fitSurface,surfaceSize} from './framing.js';
import {data,scales,array,counts,indicators,chooseFlows,pressureProbe,sceneCondition} from './dashboard.js';
// Small offline fallback for browsers without WebGL 2. Same solved triangles, CPU z-buffer.
export function software(){
  const colors=scales.cp,edges=array(data.wall.edges,Uint32Array);
  const flows=[data.lines,data.low].map(a=>a.map(item=>array(item)));
  const times=flows.map(a=>a.map(travel));let seconds=0,frames=0;
  let mode=data.meta.preview?'mesh':'cp',selected='home',probe=null,motionId=0,station=null;
  const $=k=>document.getElementById(k),root=$('stage'),c=document.createElement('canvas');
  root.replaceChildren(c);
  c.style.width=c.style.height='100%';
  const ctx=c.getContext('2d'),original=array(data.wall.x,Int16Array),originalIdx=array(data.wall.i,Uint32Array),rawCp=data.meta.preview?new Float32Array(original.length/3):array(data.wall.cp);
  const size=surfaceSize(original,.0001,data.meta);
  let yaw=-2.23,pitch=.34,zoom=1,ox=0,oy=0,start,spin=false,queued=false;
  let cp=rawCp,pressureSpan=0;
  let live=null,pos=original,idx=originalIdx,pts=new Float32Array(pos.length);
  let previewPos,previewIdx,previewPts,faces=0,pickAt,partIds,partNames;
  const outlines=new WeakMap();
  function featureEdges(vertices){
    if(!outlines.has(vertices)){
      const g=new BufferGeometry();
      g.setAttribute('position',new BufferAttribute(vertices,3));
      const lines=new EdgesGeometry(g,16);
      outlines.set(vertices,lines.attributes.position.array);
      g.dispose();lines.dispose();
    }
    return outlines.get(vertices);
  }
  function renderAssembly(model){
    const changed=!!live!==!!model;
    live=model;probe=null;pickAt=null;$('tip').style.display='none';
    if(!live){
      pos=original;idx=originalIdx;pts=new Float32Array(pos.length);
    }else{
      const {stock,pieces}=live;
      const extra=Object.values(pieces).reduce((sum,v)=>sum+v.length,0);
      const size=stock.xyz.length+extra;
      if(!previewPos||previewPos.length<size){
        previewPos=new Float32Array(size+8192);
        previewPts=new Float32Array(previewPos.length);
        for(let i=0;i<stock.xyz.length;i++)previewPos[i]=stock.xyz[i]*10000;
        previewIdx=new Uint32Array(stock.index.length+Math.ceil((extra+8192)/3));
        previewIdx.set(stock.index);
        for(let i=stock.index.length;i<previewIdx.length;i++)previewIdx[i]=stock.xyz.length/3+i-stock.index.length;
      }
      let offset=stock.xyz.length;
      partIds=new Uint8Array(extra/9);partNames=['',...Object.keys(pieces)];
      let first=0;
      for(const [i,a] of Object.values(pieces).entries()){
        partIds.fill(i+1,first,first+a.length/9);first+=a.length/9;
        for(const n of a)previewPos[offset++]=n*10000
      }
      pos=previewPos.subarray(0,size);pts=previewPts;faces=stock.index.length;
      idx=previewIdx.subarray(0,faces+extra/3);
    }
    if(changed&&selected&&!spin)fitSelected();
    redraw();
  }
  function shade(a,b,d,part,det){
    const ux=pos[b]-pos[a],uy=pos[b+1]-pos[a+1],uz=pos[b+2]-pos[a+2];
    const vx=pos[d]-pos[a],vy=pos[d+1]-pos[a+1],vz=pos[d+2]-pos[a+2];
    const x=uy*vz-uz*vy,y=uz*vx-ux*vz,z=ux*vy-uy*vx;
    // Match DoubleSide rendering for either winding convention. Screen Y points down.
    const facing=det>0?-1:1;
    const light=clampLight(facing*(-.33*x-.55*y+.77*z)/(Math.sqrt(x*x+y*y+z*z)||1));
    const k=part?.84+.16*light:.69+.31*light;
    const rgb=part?(live.selected&&partNames[part]!==live.selected?[22,158,156]:[255,126,35]):[203,216,227];
    return 0xff000000|(rgb[0]*k)|((rgb[1]*k)<<8)|((rgb[2]*k)<<16);
  }
  const clampLight=n=>Math.max(-.35,Math.min(n,1));
  const palette=colors.map(c=>parseInt(c.slice(1),16));
  const lut=new Uint32Array(256);
  for(let i=0;i<256;i++){
    const s=i*4.999/255,j=s|0,h=s-j;
    let v=0xff000000;
    for(let k=0;k<3;k++){
      let a=(palette[j]>>(8*k))&255,b=(palette[j+1]>>(8*k))&255;
      v|=Math.round(a*(1-h)+b*h)<<(16-8*k);
    }
    lut[i]=v;
  }
  function redraw(){if(!queued){queued=true;requestAnimationFrame(render)}}
  function render(){
    queued=false;
    if(!root.clientWidth||!root.clientHeight)return;
    const ratio=Math.min(1,(start||spin?670:1320)/root.clientWidth);
    const W=c.width=Math.round(root.clientWidth*ratio),H=c.height=Math.round(root.clientHeight*ratio);
    const pressures=live?null:new Float32Array(W*H).fill(NaN);
    const pic=ctx.createImageData(W,H),pixels=new Uint32Array(pic.data.buffer),Z=new Float32Array(W*H);
    Z.fill(-Infinity);
    const si=Math.sin(yaw),co=Math.cos(yaw),ct=Math.cos(pitch),st=Math.sin(pitch),scale=zoom*Math.min(W/5.42,H/3.87)/10000;
    const owners=live?new Uint8Array(W*H):null;
    if(live)pickAt=e=>{
       const b=c.getBoundingClientRect(),u=Math.round((e.clientX-b.left)*W/b.width),v=Math.round((e.clientY-b.top)*H/b.height),k=v*W+u;
       if(u<0||v<0||u>=W||v>=H||!Number.isFinite(Z[k]))return;
       if(owners[k])return window.parent.selectDraftPart?.(partNames[owners[k]]);
       if(!e.shiftKey)return;
       const x=(u-W/2-ox*ratio)/scale,y=(v-H/2-oy*ratio)/scale,p=y*st+Z[k]*ct;
       window.parent.mountDraftPoint?.([(p*co-x*si)/10000,(p*si+x*co)/10000,(Z[k]*st-y*ct+5900)/10000])
    };
    for(let i=0;i<pos.length;i+=3){
      let x=pos[i],y=pos[i+1],z=pos[i+2]-5900,p=co*x+si*y;
      pts[i]=W/2+ox*ratio+(-si*x+co*y)*scale;
      pts[i+1]=H/2+oy*ratio+(p*st-z*ct)*scale;
      pts[i+2]=p*ct+z*st;
    }
    for(let t=0;t<idx.length;t+=3){
      const a=3*idx[t],b=3*idx[t+1],d=3*idx[t+2],x=pts[a],y=pts[a+1],u=pts[b],v=pts[b+1],m=pts[d],n=pts[d+1];
      const det=(u-x)*(n-y)-(v-y)*(m-x);
      if(Math.abs(det)<1e-7)continue;
      const xmax=Math.min(W-1,Math.max(x,u,m)),ymax=Math.min(H-1,Math.max(y,v,n));
      const xmin=Math.max(0,Math.ceil(Math.min(x,u,m))),ymin=Math.max(0,Math.ceil(Math.min(y,v,n)));
      const owner=live&&t>=faces?partIds[(t-faces)/3]:0;
      const tint=live?shade(a,b,d,owner,det):0;
      const cut=live&&t<faces&&live.cut;
      const fa=cp[a/3],fb=cp[b/3],fc=cp[d/3];
      for(let j=ymin;j<=ymax;j++)for(let i=xmin;i<=xmax;i++){
        const l=((i-x)*(n-y)-(j-y)*(m-x))/det,h=((j-y)*(u-x)-(i-x)*(v-y))/det;
        if(l<0||h<0||l+h>1)continue;
        const zz=pts[a+2]*(1-l-h)+pts[b+2]*l+pts[d+2]*h,k=j*W+i;
        if(zz>Z[k]){
          if(live){
            if(cut){
              const x=(pos[a]*(1-l-h)+pos[b]*l+pos[d]*h)*.0001;
              if(x>cut[0]&&x<cut[1]){
                const y=(pos[a+1]*(1-l-h)+pos[b+1]*l+pos[d+1]*h)*.0001;
                const z=(pos[a+2]*(1-l-h)+pos[b+2]*l+pos[d+2]*h)*.0001;
                if(Math.abs(y)<cut[2]&&z>.09&&z<cut[3]+(x-cut[0])*cut[4])continue;
              }
            }
            Z[k]=zz;pixels[k]=tint;owners[k]=owner;continue;
          }
          Z[k]=zz;const val=fa*(1-l-h)+fb*l+fc*h;pressures[k]=val;pixels[k]=mode==="cp"?(Number.isFinite(val)?lut[Math.max(0,Math.min(255,Math.round(pressureSpan?153+val/pressureSpan*(val<0?153:102):(1.5+val)*102)))]:0xffb2aba5):0xffe9e1dc}
      }
    }

    if(!live&&mode==='mesh'){
      for(let e=0;e<edges.length;e+=2){
        const a=edges[e]*3,b=edges[e+1]*3,x=pts[a],y=pts[a+1],dx=pts[b]-x,dy=pts[b+1]-y;
        const n=Math.ceil(Math.max(Math.abs(dx),Math.abs(dy)))||1;
        for(let j=0;j<=n;j++){
          const l=j/n,i=Math.round(x+l*dx),r=Math.round(y+l*dy);
          if(i<0||r<0||i>=W||r>=H)continue;
          if((1-l)*pts[a+2]+l*pts[b+2]>=Z[r*W+i]-80)pixels[r*W+i]=0xff74573d;
        }
      }
    }
    ctx.putImageData(pic,0,0);probe={pressures,W,H,ratio};
    const project=(x,y,z)=>{
      const p=co*x+si*y;
      return [W/2+ox*ratio+(-si*x+co*y)*scale*10000,H/2+oy*ratio+(p*st-(z-.59)*ct)*scale*10000,(p*ct+(z-.59)*st)*10000]
    };
    const inside=([x,y,z])=>x>=0&&x<W&&y>=0&&y<H&&z>=Z[Math.floor(y)*W+Math.floor(x)]-12;
    const crop=(l,r,pen,width)=>{
      ctx.beginPath();ctx.strokeStyle=pen;ctx.lineWidth=width;
      let active=false;
      for(let i=0;i<=200;i++){
        const v=project(...l.map((a,j)=>a+(r[j]-a)*i/200));
        if(inside(v)){if(!active)ctx.moveTo(v[0],v[1]);else ctx.lineTo(v[0],v[1]);active=true}else active=false
      }
      ctx.stroke()
    };
    if(live){
      // Draw visible feature edges only. Shallow fins and their parent ramp
      // have parallel normals and would otherwise merge into a single colour.
      ctx.save();ctx.lineWidth=1;ctx.strokeStyle='#8b390bd9';ctx.beginPath();
      for(const vertices of Object.values(live.pieces)){
        const e=featureEdges(vertices);
        for(let k=0;k<e.length;k+=6){
          const a=project(e[k],e[k+1],e[k+2]),b=project(e[k+3],e[k+4],e[k+5]);
          const n=Math.ceil(Math.max(Math.abs(a[0]-b[0]),Math.abs(a[1]-b[1])))||1;
          let pen=false;
          for(let j=0;j<=n;j++){
            const h=j/n,x=a[0]+(b[0]-a[0])*h,y=a[1]+(b[1]-a[1])*h;
            const u=Math.round(x),v=Math.round(y);
            if(u<0||v<0||u>=W||v>=H||a[2]+(b[2]-a[2])*h<Z[v*W+u]-65){pen=false;continue}
            if(pen)ctx.lineTo(x,y);else ctx.moveTo(x,y);
            pen=true;
          }
        }
      }
      ctx.stroke();ctx.restore();
    }
    if(!live&&data.meta.preview&&data.meta.outline){
      ctx.save();ctx.setLineDash([5,3]);
      for(const [a,b] of data.meta.outline)crop(a,b,'#ee7d1a',1.3);
      ctx.restore();
    }
    if(pitch>.035&&$('floor').checked&&!start){
      const ink=live?'#7069560c':'#70695624';
      for(let i=-10;i<=10;i++){
        crop([i*.5,-4,0],[i*.5,4,0],ink,.85);
        crop([-5,i*.5,0],[5,i*.5,0],ink,.85);
      }
    }
    const show=live?[0,0]:counts(),anim=[];
    for(let side=0;side<2;side++){
      for(let k=0;k<show[side];k++){
        const path=flows[side][k],line=[];let last=null;
        for(let j=0;j<path.length;j+=4){
          const pt=project(path[j],path[j+1],path[j+2]),drawn=inside(pt);
          line.push(drawn?pt:null);
          if(last&&drawn){
            ctx.beginPath();ctx.moveTo(last[0],last[1]);ctx.lineTo(pt[0],pt[1]);
            ctx.lineWidth=side?1.45:1;ctx.globalAlpha=side?.82:.48;
            ctx.strokeStyle=scales.speed[Math.max(0,Math.min(4,Math.round(path[j+3]/(1.5*(data.meta.speed_mps||30))*4)))];ctx.stroke();
          }
          last=drawn?pt:null;
        }
        anim.push({line,ts:times[side][k]});
      }
    }
    ctx.globalAlpha=1;
    if(!live&&$('measure').checked){
      ctx.fillStyle='#2b487b';ctx.font='600 14px Microsoft YaHei';ctx.textAlign='center';
      ctx.fillText(size.labels.join('  ·  ')+' mm',W/2,Math.min(H-47,H*.84),W*.95)
    }
    const guide=$('stationGuide');
    guide.hidden=!!live||station===null||spin;
    if(!guide.hidden){
      const sample=data.meta.underbody.stations[station],x=sample.x_m;
      const [px,y]=project(x,.5,.003),yy=project(x,-.5,.003)[1];
      guide.style.left=px/ratio+'px';guide.style.top=Math.min(y,yy)/ratio+'px';
      guide.style.height=Math.abs(y-yy)/ratio+'px';
      guide.querySelector('b').textContent='X '+x.toFixed(1)+' m  ·  '+sample.mean_speed_mps.toFixed(2)+' m/s';
    }
    cancelAnimationFrame(motionId);
    if(!start&&!spin&&anim.length&&$('motion').checked){
      const backdrop=ctx.getImageData(0,0,W,H);
      let prev=0;
      function move(t){
        if(t-prev>49){
          if(prev)seconds+=Math.min(t-prev,100)*.00005*(Number($('playback')?.value)||1);
          prev=t;frames++;ctx.putImageData(backdrop,0,0);
          ctx.save();ctx.strokeStyle='#13486c';ctx.lineWidth=1.3;
          anim.forEach(({line,ts},i)=>{
            const period=ts.at(-1);
            if(!period)return;
            // The fallback brightens continuous stretches of line, never isolated dots.
            for(let j=1;j<line.length;j++){
              const a=line[j-1],b=line[j];if(!a||!b)continue;
              const phase=3*(.5*(ts[j-1]+ts[j])-seconds)/period+(i+1)*.618034;
              const wave=.5+.5*Math.cos(2*Math.PI*phase);
              if(wave<.18)continue;
              ctx.globalAlpha=.54*wave*wave;
              ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke()
            }
          });
          ctx.restore();
        }
        motionId=requestAnimationFrame(move);
      }
      motionId=requestAnimationFrame(move);
    }
    if(spin){yaw+=.012;redraw()}
  }
  root.oncontextmenu=e=>e.preventDefault();
  root.onpointerdown=e=>{station=null;c.setPointerCapture(e.pointerId);pressureProbe(null);start=[e.clientX,e.clientY,yaw,pitch,ox,oy,e.button]};
  root.onpointermove=e=>{if(!start)return;
    const dx=e.clientX-start[0],dy=e.clientY-start[1];
    if(Math.abs(dx)+Math.abs(dy)>1)selected='';
    if(start[6]===2){ox=start[4]+dx;oy=start[5]+dy}
    else{yaw=start[2]-dx*.008;pitch=Math.max(-1.57,Math.min(1.57,start[3]+dy*.008))}
    redraw()
  };
  root.onpointerup=root.onpointercancel=e=>{
    if(e.type==='pointerup'&&start&&Math.hypot(e.clientX-start[0],e.clientY-start[1])<4&&live)pickAt?.(e);
    start=null;redraw()
  };
  root.onwheel=e=>{e.preventDefault();selected='';zoom=Math.min(12,Math.max(.12,zoom*Math.exp(-.001*e.deltaY)));redraw()};
  const views={home:[-2.23,.34],top:[-1.57,1.57],base:[-1.57,-1.57],front:[-Math.PI,.02],rear:[0,.02],side:[-1.57,0]};
  let peerGeometry=null;
  function fitSelected(){
    const w=root.clientWidth,h=root.clientHeight;
    const fit=fitSurface([pos,...(peerGeometry?.()||[])],.0001,yaw,pitch,w,h,0,!live&&$('measure').checked);
    if(!fit)return;
    zoom=fit.scale/Math.min(w/5.42,h/3.87);ox=fit.ox;oy=fit.oy
  }
  function choose(k){station=null;selected=k;chooseFlows(k);indicators(mode,k);spin=false;[yaw,pitch]=views[k];fitSelected();redraw()}
  window.addEventListener('stationselect',ev=>{choose('base');station=ev.detail;redraw()});
  root.ondblclick=()=>choose('home');
  document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>choose(b.dataset.view));
  $('spin').onclick=()=>{spin=!spin;$('spin').classList.toggle('active',spin);redraw()};
  $('save').onclick=()=>{const a=document.createElement('a');a.href=c.toDataURL();a.download=live?'XunAero-draft.png':'XunAero.png';a.click()};
  $('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('viewport').requestFullscreen();

  root.addEventListener('pointermove',e=>{
    if(live||!probe?.pressures||start||mode!=='cp')return;
    const r=root.getBoundingClientRect(),x=e.clientX-r.x,y=e.clientY-r.y;
    const v=probe.pressures[Math.floor(y*probe.ratio)*probe.W+Math.floor(x*probe.ratio)];
    pressureProbe(Number.isFinite(v)?v:null,x,y,pressureSpan)
  });
  root.onpointerleave=()=>pressureProbe(null);
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;indicators(mode,selected);redraw()});
  for(const id of ['flow','lowFlow','motion','density','floor','measure'])$(id).oninput=redraw;
  $('measure').oninput=()=>{if(selected&&!spin)fitSelected();redraw()};
  $('density').max=data.low.length+data.lines.length;
  $('caption').textContent=sceneCondition();
  $('status').hidden=true;indicators(mode,selected);
  function framePart({target:[x,y,z],direction:[dx,dy,dz],width,height}){
    const yaw=Math.atan2(dy,dx),pitch=Math.atan2(dz,Math.hypot(dx,dy));
    const w=root.clientWidth,h=root.clientHeight;
    const scale=Math.min(w/width,h/height),zoom=scale/Math.min(w/5.42,h/3.87);
    const si=Math.sin(yaw),co=Math.cos(yaw);
    const ox=(si*x-co*y)*scale,oy=((z-.59)*Math.cos(pitch)-(co*x+si*y)*Math.sin(pitch))*scale;
    return {yaw,pitch,zoom,ox,oy};
  }
  window.tunnel={difference:(values,span)=>{
    if(values&&values.length!==rawCp.length)throw Error('压力网格版本不一致');
    cp=values||rawCp;pressureSpan=values?span:0;$('tip').style.display='none';redraw()
  },renderAssembly,airflow:()=>({renderer:'Canvas',reference:data.meta.speed_mps||30,frames,seconds,active:!live&&$('motion').checked&&!spin&&!!counts().reduce((a,b)=>a+b,0)}),framePart,
    size,fitGeometry:()=>[pos],unit:.0001,fitWith:get=>{peerGeometry=get;if(selected&&!spin){fitSelected();redraw()}},
    preset:()=>spin?'':selected,camera:()=>({yaw,pitch,zoom,ox,oy,spin}),setCamera:s=>{if(s.yaw!==undefined){selected='';station=null;({yaw,pitch,zoom,ox,oy}=s);redraw()}},capture:()=>c.toDataURL()};
  new ResizeObserver(()=>{if(selected&&!spin)fitSelected();redraw()}).observe(root);fitSelected();redraw();
}