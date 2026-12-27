// In archived vehicle coordinates, +X is downstream, Z is height above the road.
// One continuous inlet. These masks only affect visibility at the current position.
export function zonePlan(meta,xyz){
 const [low,high]=meta.bounds;
 const [a,b]=meta.body;
 const L=b[0]-a[0],W=(b[1]-a[1])/2,H=b[2]-low[2],mid=(a[1]+b[1])/2;
 const cell=high.map((v,i)=>(v-low[i])/meta.dims[i]);
 const limit=(x,l,h)=>Math.min(h,Math.max(x,l));
 const ground=low[2],gap=a[2]-ground;
 const floor=ground+limit(gap*.44,.64*cell[2],.10*H);
 // For old archives lacking a verified wing mesh, estimate the rear envelope from the displayed wall.
 let top=-Infinity,wingX=b[0]-.067*L;
 if(meta.wing_bounds){
   const [front,back]=meta.wing_bounds;
   top=back[2];wingX=(front[0]+back[0])*.5
 }else if(meta.wing)for(let k=0;k<xyz.length;k+=3){
   if(xyz[k]<b[0]-.16*L||Math.abs(xyz[k+1]-mid)>.9*W||xyz[k+2]<=top)continue;
   top=xyz[k+2];wingX=xyz[k]
 }
 if(!Number.isFinite(top))top=ground+.965*H;
 // Boundaries feather across several volume cells. With all regions visible
 // the shader bypasses this partition entirely.
 const cutX=limit(wingX-.26*L,a[0]+.52*L,a[0]+.8*L);
 const under=ground+limit(Math.max(1.24*gap,3*cell[2]),.115*H,.25*H);
 const cutZ=limit(top-.37*H,ground+.39*H,ground+.78*H);
 const inlet=[low[0],low[1],high[1],low[2],high[2]];
 const limits=[cutX,b[0]+.032*L,under,cutZ];
 const width=high[1]-low[1],height=high[2]-ground;
 const exit=Math.min(high[0],b[0]+.46*L);
 const overview={target:[(low[0]+exit)/2,mid,ground+.365*height],
   width:(exit-low[0])*1.025+width*.13,height:height*1.14+width*.18,
   direction:[-.135,-1,.135]};
 const view=(x,z,width,height,direction)=>({target:[x,mid,z],width:width*L,height:height*H,direction});
 return {vehicle:meta.vehicle_id,inlet,limits,
   views:{
     all:overview,
     nose:view(a[0]+.118*L,ground+.48*H,.72,1.68,[-.42,-1,.21]),
     floor:view(a[0]+.53*L,floor,1.47,2.31,[0,-.21,-1]),
     // The oblique view separates the tip trails along the line of sight.
     wing:view(wingX+.145*L,top-.115*H,.65,1.28,[1.38,-1,.51]),
     wake:view(b[0]+.17*L,ground+.68*H,.89,1.75,[1.17,-1,.59])
   }}
}
