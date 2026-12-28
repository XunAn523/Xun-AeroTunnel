// A passive colour label transported on a refined subvolume, independent
// of the camera. Scalar mass and its three mass-weighted material labels
// move with U. No velocity or force is ever written to the archive.
export const refineWake=`
fn fineUV(p:vec3f)->vec3f{return (p-f.fineLo.xyz)/f.fineSpan.xyz;}
fn finePoint(i:vec3u,n:vec3u)->vec3f{
 return f.fineLo.xyz+(vec3f(i)+.5)/vec3f(n)*f.fineSpan.xyz;
}
`;
export const predictInk=refineWake+`
@group(0) @binding(3) var old:texture_3d<f32>;
@group(0) @binding(4) var predicted:texture_storage_3d<rgba16float,write>;
@group(0) @binding(5) var smokeNow:texture_3d<f32>;
@compute @workgroup_size(8,4,4)
fn predictInk(@builtin(global_invocation_id) i:vec3u){
 let n=textureDimensions(predicted);if(any(i>=n)){return;}
 let p=finePoint(i,n);
 var ink=vec4f(0.);
 if(f.params.w<.5&&textureSampleLevel(smokeNow,lin,uv(p),0.).x>.002){
   let u=flow(p);
   let mid=flow(p-.5*f.params.x*u.xyz);
   let back=p-f.params.x*mid.xyz;
   let q=fineUV(back);
   if(inside(q)&&min(u.w,min(mid.w,flow(back).w))>.997){
     ink=textureSampleLevel(old,lin,q,0.);
   }
 }
 textureStore(predicted,i,ink);
}
`;
export const correctInk=refineWake+`
@group(0) @binding(3) var old:texture_3d<f32>;
@group(0) @binding(4) var next:texture_storage_3d<rgba16float,write>;
@group(0) @binding(5) var predicted:texture_3d<f32>;
@group(0) @binding(6) var smokeNow:texture_3d<f32>;
@group(0) @binding(7) var curls:texture_3d<f32>;

// Semi-Lagrangian MacCormack correction, limited to the departure
// stencil. Revert to first order at walls and open boundaries.
fn correct(p:vec3f,i:vec3i,u:vec3f,state:vec4f)->vec4f{
 let dt=f.params.x;
 let m0=flow(p-.5*dt*u);
 let m1=flow(p+.5*dt*u);
 let p0=p-dt*m0.xyz;let p1=p+dt*m1.xyz;
 let q=fineUV(p0);let r=fineUV(p1);
 let n=textureDimensions(old);
 let start=vec3i(floor(q*vec3f(n)-.5));
 if(any(start<vec3i(0))||any(start+1>=vec3i(n))||!inside(r)||
    min(min(m0.w,m1.w),min(flow(p0).w,flow(p1).w))<.997){return state;}
 let error=.5*(textureLoad(old,i,0)-textureSampleLevel(predicted,lin,r,0.));
 var low=state;var high=state;
 for(var j=0;j<8;j++){
   let a=textureLoad(old,start+vec3i(j&1,(j>>1)&1,(j>>2)&1),0);
   low=min(low,a);high=max(high,a);
 }
 return clamp(state+.94*error,low,high);
}
fn colour(p:vec3f,q:vec3f,u:vec3f,dye:f32,i:vec3i)->vec4f{
 let L=f.style.x;let dc=f.params.x*f.params.y/L;
 let r=textureSampleLevel(curls,lin,q,0.);
 let turn=length(r.xyz);
 var ink=textureLoad(predicted,i,0);
 if(ink.x>.0001){
   ink=correct(p,i,u,ink);
   ink.w+=ink.x*dc;
   ink*=exp(-dc*(1.7+1.85*(1.-smoothstep(.06,.45,turn)))-f.params.x*f.opts.z);
 }
 // Colour the fraction of existing inlet smoke crossing a local rolling
 // shear layer. The part envelope narrows the observation band, never
 // prescribes a trajectory or an independent smoke source.
 let aft=(p.x-f.style.y)/L;
 let intensity=smoothstep(.18,.66,turn);
 var rate=2.9*intensity*intensity*(1.-smoothstep(.01,.24,aft));
 if(f.wingHi.w>0.){
   let tip=min(abs(p.y-f.wingLo.y),abs(p.y-f.wingHi.y));
   let chord=max(f.wingHi.x-f.wingLo.x,.02*L);
   let trailing=(p.x-f.wingHi.x)/L;
   let dz=(p.z-f.wingHi.z+.065*chord)/L;
   let ribbon=dz-.004*clamp(u.z/f.params.y*4.,-1.,1.);
   let across=tip/(.027*L);
   let band=exp(-across*across-ribbon*ribbon/.000016);
   let near=1.-smoothstep(.004,.019,abs(trailing-.003));
   let deflected=smoothstep(.047,.215,length(u.yz)/f.params.y);
   let guide=max(smoothstep(.015,.31,turn),deflected*.68);
   rate+=107.*band*near*guide;
 }
 let colourable=smoothstep(.003,.18,dye);
 let fraction=(1.-exp(-dc*rate))*colourable;
 let yz=(p.yz-f.lo.yz)/L;
 ink=mix(ink,vec4f(1.,yz,0.),fraction);
 return ink*smoothstep(.002,.021,dye);
}
@compute @workgroup_size(8,4,4)
fn correctInk(@builtin(global_invocation_id) id:vec3u){
 let n=textureDimensions(next);if(any(id>=n)){return;}
 let p=finePoint(id,n);
 let q=uv(p);
 let dye=textureSampleLevel(smokeNow,lin,q,0.).x;
 let u=flow(p);
 var ink=vec4f(0.);
 if(dye>.002&&u.w>.997){ink=colour(p,q,u.xyz,dye,vec3i(id));}
 textureStore(next,id,ink);
}
`;
export const curlDensity=refineWake+`
@group(0) @binding(8) var rotation:texture_3d<f32>;
@group(0) @binding(9) var colourField:texture_3d<f32>;
fn swirl(p:vec3f,rot:vec4f,dye:vec4f)->f32{
 let q=fineUV(p);
 let cover=smoothstep(.002,.054,dye.x);
 let general=.053*smoothstep(.265,.72,length(rot.xyz));
 if(!inside(q)){return cover*general;}
 let ink=textureSampleLevel(colourField,lin,q,0.);
 if(ink.x<.001){return cover*general;}
 let label=ink.yzw/ink.x;
 let t=label.z-f.eye.w*f.params.y/f.style.x;
 let coord=vec3f(t,label.xy);
 let a=textureSampleLevel(grain,tile,coord*vec3f(.45,1.8,1.8),0.).r;
 let b=textureSampleLevel(grain,tile,coord*vec3f(1.65,3.1,3.1),0.).r;
 let h=textureSampleLevel(grain,tile,coord.zxy*vec3f(5.4,3.1,5.4),0.).r;
 let filaments=textureSampleLevel(grain,tile,coord.yzx*vec3f(8.8,10.1,2.33)+vec3f(.07*b,.071*a,.00),0.).r;
 let detail=.06+1.90*smoothstep(.32,.77,.26*a+.19*b+.16*h+.39*filaments);
 // A stretched sheet catches more light at its folds. Estimate its
 // spatial slope with one grid interval, independent of camera angle.
 let dh=1./vec3f(textureDimensions(colourField));
 let y=vec3f(0.,dh.y,0.);let z=vec3f(0.,0.,dh.z);
 let dy=textureSampleLevel(colourField,lin,q+y,0.).x-textureSampleLevel(colourField,lin,q-y,0.).x;
 let dz=textureSampleLevel(colourField,lin,q+z,0.).x-textureSampleLevel(colourField,lin,q-z,0.).x;
 let folds=length(vec2f(dy,dz));
 let edge=smoothstep(0.,.045,q.x)*(1.-smoothstep(.90,1.,q.x));
 return cover*(general+edge*ink.x*detail*(.29+1.27*smoothstep(.12,1.14,folds/(ink.x+.01))));
}
`;

