// Fit the projected surface, not the tunnel, streamline seeds or a vehicle-specific box.
// For perspective, each vertex bounds the camera centre by u ± (distance - depth)*slope.
// Their intersection gives the closest distance that still contains every vertex.
export function fitSurface(sets,unit,yaw,pitch,w,h,tan=0,dimensions=false){
  const c=Math.cos(yaw),s=Math.sin(yaw),a=Math.cos(pitch),b=Math.sin(pitch);
  const padY=Math.min(.19,Math.max(.085,56/h));
  const fx=.88/(dimensions?1.28:1),fy=(1-2*padY)/(dimensions?1.28:1);
  const hx=tan*fx*w/h,hy=tan*fy;
  let l=Infinity,r=-Infinity,lo=Infinity,hi=-Infinity,near=-Infinity,far=Infinity;
  for(const xyz of sets)for(let i=0;i<xyz.length;i+=3){
    const x=xyz[i]*unit,y=xyz[i+1]*unit,z=xyz[i+2]*unit;
    const p=c*x+s*y,u=-s*x+c*y,v=a*z-b*p,d=a*p+b*z;
    l=Math.min(l,u-hx*d);r=Math.max(r,u+hx*d);
    lo=Math.min(lo,v-hy*d);hi=Math.max(hi,v+hy*d);
    near=Math.max(near,d);far=Math.min(far,d)
  }
  if(!Number.isFinite(l+r+lo+hi)||!(w>0&&h>0))return null;
  const u=(l+r)/2,v=(hi+lo)/2,d=(near+far)/2;
  if(!tan){
    const scale=Math.min(w*fx/Math.max(.001,r-l),h*fy/Math.max(.001,hi-lo));
    return {scale,ox:-u*scale,oy:(v-.59*a)*scale}
  }
  const p=d*a-v*b;
  const target=[c*p-s*u,s*p+c*u,d*b+v*a];
  const distance=Math.max((r-l)/(2*hx),(hi-lo)/(2*hy),near+.1)-d;
  return {target,distance}
}

export function surfaceSize(xyz,unit,meta){
  let x0=Infinity,y0=Infinity,z0=Infinity,x1=-Infinity,y1=-Infinity,z1=-Infinity;
  for(let i=0;i<xyz.length;i+=3){
    const x=xyz[i]*unit,y=xyz[i+1]*unit,z=xyz[i+2]*unit;
    x0=Math.min(x0,x);x1=Math.max(x1,x);
    y0=Math.min(y0,y);y1=Math.max(y1,y);
    z0=Math.min(z0,z);z1=Math.max(z1,z)
  }
  const wheelbase=Number.isFinite(meta.wheelbase_m)&&meta.wheelbase_m>0?meta.wheelbase_m:null;
  const length=x1-x0,width=y1-y0,height=z1-z0;
  const mm=n=>Math.round(n*1000);
  const labels=['网格长 '+mm(length),'宽 '+mm(width),'高 '+mm(height)];
  if(wheelbase)labels.push('轴距 '+mm(wheelbase));
  return {x0,x1,y0,y1,z0,z1,wheelbase,length,width,height,labels}
}
