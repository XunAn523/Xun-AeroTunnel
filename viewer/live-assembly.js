// Local geometry only. Keep the profiles and stations in sync with app/geometry.py
// and app/fit_geometry.py. The server still validates the sealed assembly for CFD.
import {ShapeUtils,Vector2} from 'three';
import {array} from './dashboard.js';
const rad=Math.PI/180;
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
const mean=a=>a.reduce((s,n)=>s+n,0)/a.length;
const spread=a=>Math.max(...a)-Math.min(...a);
import registry from '../app/parts.json';
const wingSection=registry.rear_wing.profile;
const bladeSection=registry.front_canard.profile;

// Index the unmodified vehicle once. A vertical or sideways ray only needs the
// triangles overlapping its X bin, even while dragging the mounting position.
function surface(wall){
  const xyz=Float32Array.from(array(wall.x,Int16Array),n=>n/10000);
  const index=array(wall.i,Uint32Array);
  let front=Infinity,rear=-Infinity;
  for(let i=0;i<xyz.length;i+=3){
    front=Math.min(front,xyz[i]);rear=Math.max(rear,xyz[i]);
  }
  if(!(rear>front)||!index.length)throw Error('原车网格为空');
  const bins=Array.from({length:128},()=>[]);
  const bin=x=>clamp(Math.floor((x-front)*bins.length/(rear-front)),0,bins.length-1);
  for(let t=0;t<index.length;t+=3){
    const a=xyz[index[t]*3],b=xyz[index[t+1]*3],c=xyz[index[t+2]*3];
    const stop=bin(Math.max(a,b,c));
    for(let j=bin(Math.min(a,b,c));j<=stop;j++)bins[j].push(t);
  }
  // Project onto XY for deck/floor, XZ for bumper. Return the outermost hit
  // along the specified direction. A miss must not produce invalid vertices.
  function hit(x,v,axis=2,sign=1){
    let best=-Infinity;
    const y=3-axis;
    for(const t of bins[bin(x)]){
      const a=3*index[t],b=3*index[t+1],c=3*index[t+2];
      const u=x-xyz[a],w=v-xyz[a+y];
      const dx=xyz[b]-xyz[a],dy=xyz[b+y]-xyz[a+y],ex=xyz[c]-xyz[a],ey=xyz[c+y]-xyz[a+y];
      const det=dx*ey-ex*dy;
      if(Math.abs(det)<1e-12)continue;
      const p=(u*ey-w*ex)/det,q=(w*dx-u*dy)/det;
      if(p< -1e-6||q< -1e-6||p+q>1.000001)continue;
      best=Math.max(best,sign*((1-p-q)*xyz[a+axis]+p*xyz[b+axis]+q*xyz[c+axis]));
    }
    return best===-Infinity?NaN:best*sign;
  }
  return {xyz,index,front,rear,length:rear-front,hit};
}

// Extrude an XZ section across the car, including both end faces. Separate
// triangle buffers let the renderer replace just the part being edited.
function prism(out,xz,lo,hi,skew=0,origin=0,sign=1){
  const ring=y=>xz.map(([x,z])=>[x,sign*(y+(x-origin)*skew),z]);
  const a=ring(lo),b=ring(hi);
  const tri=(p,q,r)=>sign===1?out.push(...p,...q,...r):out.push(...p,...r,...q);
  for(let i=0;i<a.length;i++){
    const j=(i+1)%a.length;
    tri(a[i],b[i],a[j]);tri(b[i],b[j],a[j]);
  }
  for(const [i,j,k] of ShapeUtils.triangulateShape(xz.map(p=>new Vector2(...p)),[])){
    tri(a[i],a[j],a[k]);tri(b[k],b[j],b[i]);
  }
}
function box(out,x,y,z,dx,dy,dz){
  const a=x-dx/2,b=x+dx/2,l=z-dz/2,h=z+dz/2;
  prism(out,[[a,l],[b,l],[b,h],[a,h]],y-dy/2,y+dy/2);
}
function deck(s,p,fixed){
  const x0=(fixed?1.77:s.rear-clamp(registry.rear_wing.setback*s.length,.30,.44))+p.offset_mm*.001;
  const radius=p.spacing_mm*.0005;
  let fallback;
  for(let step=0;step<=(fixed?0:8);step++){
    const x=x0-.025*step;
    if(x<.51*s.rear)break;
    const z=s.hit(x,0),pads=[-radius,radius].map(y=>s.hit(x,y));
    if(![z,...pads].every(Number.isFinite))continue;
    fallback??={x,z,pads,warning:'尾翼安装面待校验'};
    if(!fixed){
      const samples=[-radius,radius].map(y=>[-.036,0,.036].flatMap(t=>[-.02,.02].map(d=>s.hit(x+t,y+d))));
      const centers=samples.map(mean);
      if(!centers.every(Number.isFinite)||samples.some(row=>spread(row)>.075)||
         spread(centers)>.055||centers.some(value=>Math.abs(value-z)>.13))continue;
    }
    return {x,z,pads};
  }
  if(!fallback)throw Error('未找到尾翼安装面，请调整偏移或支座间距');
  return fallback;
}
function wing(out,s,p,fixed){
  const mount=deck(s,p,fixed),{x,z,pads}=mount;
  const h=z+p.height_mm*.001,c=p.chord_mm*.001,r=p.span_mm*.0005;
  const a=p.geometric_angle_deg*rad,sin=Math.sin(a),cos=Math.cos(a);
  const rotate=(t,u)=>[x+c*((t-.25)*cos-u*sin),h+c*((t-.25)*sin+u*cos)];
  const profile=wingSection.map(([t,b])=>rotate(t,b)).concat(wingSection.slice(1).reverse().map(([t,,v])=>rotate(t,v)));
  prism(out,profile,-r,r);
  for(const [i,sign] of [-1,1].entries()){
    const y=sign*p.spacing_mm*.0005,foot=pads[i]-.05;
    box(out,x+.008,y,(h+foot)/2,.098,.064,h-foot);
    if(p.endplates)box(out,x+c*.244,sign*(r-.021),h+c*.24*sin,c+.038,.042,.165);
  }
  const warning=h>1.88?'尾翼超出风洞高度':p.spacing_mm+120>p.span_mm?'支架间距超出翼面':mount.warning;
  return {warning};
}
function canards(out,s,p,fixed){
  const pos=p.position_x_mm??-1891;
  const x=fixed?pos*.001:s.front+registry.front_canard.setback*s.length+(pos+1891)*.001;
  const c=p.chord_mm*.001,slope=Math.tan(p.angle_deg*rad);
  let warning;
  for(const sign of {both:[-1,1],left:[-1],right:[1]}[p.side]){
    for(let i=0;i<p.count;i++){
      const z=p.height_mm*.001+i*.134;
      let root=.45,edge=.74,skew=.606;
      if(!fixed){
        const y=[-.4*c,0,.4*c].map(t=>sign*s.hit(x+t,z+t*slope,1,sign));
        if(!Number.isFinite(y[1])){warning='前杠未命中，请调整风刃位置';continue}
        if(!y.every(Number.isFinite)||Math.min(...y)<.25||spread(y)>.32)warning='前杠安装面待校验';
        edge=y[1];root=edge-.21;skew=clamp((y[2]-y[0])/(.8*c),-.9,.9)||0;
      }
      const profile=bladeSection.map(([t,d])=>[x+t*c,z+t*c*slope+d]);
      prism(out,profile,root,edge+p.extension_mm*.001,skew,x,sign);
    }
  }
  return {warning};
}
function diffuser(out,s,p,fixed){
  const end=fixed?2.06:s.rear-registry.rear_diffuser.setback_m,start=end-p.length_mm*.001,r=p.width_mm*.0005;
  const slope=Math.tan(p.angle_deg*rad);
  let entry=.2,warning;
  if(!fixed){
    const z=Array.from({length:9},(_,i)=>s.hit(start,(i-4)*.205*r,2,-1)).filter(Number.isFinite).sort((a,b)=>a-b);
    if(!z.length)throw Error('未找到扩散器入口，请调整长度');
    entry=Math.max(.16,z[Math.floor(z.length/2)]+.018);
    if(z.length<9||entry>.32)warning='扩散器入口待校验';
  }
  const z=x=>entry+(x-start)*slope;
  prism(out,[[start,entry],[end,z(end)],[end,z(end)+.142],[start,entry+.142]],-r,r);
  for(let i=1;i<=p.fins;i++){
    const y=-r+2*r*i/(p.fins+1),a=start+.06,b=end-.02;
    prism(out,[[a,z(a)-.053],[b,z(b)-.053],[b,z(b)+.04],[a,z(a)+.04]],y-.022,y+.022);
  }
  return {cut:[start,fixed?2.22:end+.16,r,entry,slope],warning};
}
const builders={wing,canards,diffuser};

export function assemblyPreview(wall,fixed){
  const stock=surface(wall),cache=new Map();
  return parts=>{
    const pieces={},warnings=[];
    for(const [name,p] of Object.entries(parts)){
      const base=name.split('__')[0];
      if(base==='custom_stl'||(base!=='rear_diffuser'&&p.geometry)){
        if(p.geometry){
          const raw=atob(p.geometry);
          pieces[name]=new Float32Array(Uint8Array.from(raw,c=>c.charCodeAt(0)).buffer)
        }else warnings.push(p.warning||'等待 STL 安装检查');
        continue
      }
      const key=JSON.stringify(p);
      if(cache.get(name)?.key!==key){
        const out=[];
        try{
          const meta=builders[registry[base].preview](out,stock,p,fixed);
          cache.set(name,{key,vertices:new Float32Array(out),...meta});
        }catch(err){
          cache.set(name,{key,warning:err.message});
        }
      }
      const part=cache.get(name);
      if(part.warning)warnings.push(part.warning);
      if(part.vertices?.length)pieces[name]=part.vertices;
    }
    const cut=pieces.rear_diffuser?cache.get('rear_diffuser').cut:null;
    return {stock,pieces,cut,warnings};
  };
}

// A manually requested detail view. Edits themselves never move the camera.
export function detailView(name,xyz){
  name=name.split('__')[0];
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(()=>-Infinity);
  for(let i=0;i<xyz.length;i++) {
    const axis=i%3;
    lo[axis]=Math.min(lo[axis],xyz[i]);hi[axis]=Math.max(hi[axis],xyz[i]);
  }
  const target=lo.map((n,i)=>(n+hi[i])*.5);
  if(name==='front_canard'){
    const side=lo[1]<0?-1:1;
    target[1]=side*(Math.max(-lo[1],hi[1])-.11);
    return {target,direction:[-1,side*1.05,.31],height:.88,width:1.24};
  }
  if(name==='rear_diffuser'){
    target[2]-=.07;
    return {target,direction:[1,-.55,-.74],height:1.18,width:(hi[1]-lo[1])+.72};
  }
  target[2]+=.05;
  return {target,direction:[1,-.93,.41],height:1.36,width:(hi[1]-lo[1])+.68};
}

