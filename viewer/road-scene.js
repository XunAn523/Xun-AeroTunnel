// A separate, neutral proxy keeps archived Cp, wire geometry and every draft vertex immutable.
import * as T from 'three';
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
export function roadScene(scene,surface,pieces,redraw,cam){
 const group=new T.Group();group.visible=false;scene.add(group);
 const proxy=new T.BufferGeometry();
 proxy.setAttribute('position',surface.attributes.position);
 proxy.setAttribute('normal',surface.attributes.normal);
 proxy.setIndex(surface.index);
 const body=new T.Mesh(proxy,new T.MeshLambertMaterial({color:0xb4c3c9,side:T.DoubleSide,vertexColors:true}));
 group.add(body);
 const marker=new T.Mesh(new T.SphereGeometry(.052,18,12),new T.MeshBasicMaterial({color:0xff7021,depthTest:false,transparent:true}));
 marker.renderOrder=15;group.add(marker);marker.visible=false;
 const state={ratio:{value:new T.Vector4(1,1,1,1)},attitude:{value:new T.Vector4()},hubs:{value:new T.Vector4()}};
 body.material.onBeforeCompile=s=>{
   Object.assign(s.uniforms,state);
   s.vertexShader='attribute float hub;uniform vec4 attitude,hubs,ratio;\n'+s.vertexShader.replace('#include <begin_vertex>',`
      vec3 transformed=position;
      if(hub>=0.)transformed.z-=hubs[int(hub)];
      else{
         vec3 d=position-vec3(attitude.w,0.,0.);
         transformed.z-=attitude.x+d.x*attitude.y+d.y*attitude.z;
         transformed.xy+=d.zz*attitude.yz;
      }
   `).replace('#include <color_vertex>',`
      #include <color_vertex>
      if(hub>=0.){
        float load=ratio[int(hub)];
        vColor.rgb=load<.00001?vec3(1.,.05,.01):mix(vec3(.035,.095,.13),vec3(.06,.5,.49),clamp((load-.45)*.63,0.,1.));
      }
   `)
 };
 const arrows=[0,1].map(()=>{
   const a=new T.ArrowHelper(new T.Vector3(0,0,-1),new T.Vector3(),.6,0xe67d28);
   group.add(a);return a
 });
 const stripes=[0,1].map(()=>{
   const g=new T.PlaneGeometry(1.9,.55,42,1),v=g.attributes.position;
   for(let i=0;i<v.count;i++)v.setZ(i,(1+Math.cos(Math.PI*v.getX(i)/.95))/2);
   g.computeVertexNormals();
   const m=new T.Mesh(g,new T.MeshBasicMaterial({color:0xd28c48,transparent:true,opacity:.56,side:T.DoubleSide}));
   group.add(m);return m
 });
 let registered='',shape=[],restores=[];
 function setup(spec){
   const key=JSON.stringify(spec.wheels);
   if(key===registered)return;
   registered=key;
   const a=body.geometry.attributes.position,ids=new Float32Array(a.count).fill(-1),rgb=new Float32Array(a.count*3);
   for(let i=0;i<a.count;i++){
     const idx=spec.wheels.findIndex(([x,y,z,r,w])=>Math.abs(a.getY(i)-y)<w*.52+.004&&Math.hypot(a.getX(i)-x,a.getZ(i)-z)<r+.007);
     ids[i]=idx;rgb.set(idx<0?[1,1,1]:[.17,.21,.24],i*3)
   }
   body.geometry.setAttribute('hub',new T.BufferAttribute(ids,1));
   body.geometry.setAttribute('color',new T.BufferAttribute(rgb,3));
 }
 let edge=0;
 function view(){
   if(!group.visible)return;
   const y=cam.position.y>=0?edge:-edge;
   for(const a of arrows)a.position.y=y
 }
 function pose(spec,f,scale=1){
   if(!spec){if(group.visible){group.visible=false;redraw()}return}
   setup(spec);
   group.visible=true;
   state.attitude.value.set(f.h_mm*.001*scale,f.pitch_deg*Math.PI/180*scale,f.roll_deg*Math.PI/180*scale,spec.cg_x_m);
   state.hubs.value.fromArray(f.wheel_mm.map(x=>x*.001*scale));
   const roof=spec.body_bounds_m[1][2];
   edge=Math.max(...spec.body_bounds_m.map(b=>Math.abs(b[1])))+.04;
   arrows.forEach((a,i)=>{
     const force=i?f.rear_N:f.front_N;
     a.visible=!!spec.values&&Math.abs(force)>.5;
     const len=clamp(.18+Math.abs(force)/850,.18,.67);
     const z=i?roof*.77:roof*.65;
     a.position.set(spec.wheels[2*i][0],0,z+(force>0?len:0));
     a.setDirection(new T.Vector3(0,0,force>0?-1:1));
     a.setColor(force>0?0xf37b24:0x197faf);a.setLength(len,.108,.067);
     const stripe=stripes[i];
     stripe.visible=spec.speed_kmh>0&&(spec.scenario==='bump'||(spec.scenario==='left'&&!i));
     const half=Math.max(...spec.body_bounds_m.map(v=>Math.abs(v[1])))+.16;
     stripe.position.set(f.centre_m,(i?.5:-.5)*half,.001);stripe.scale.y=half/.55;
     stripe.scale.z=spec.settings.road_mm*.001*scale;
   });
   const weight=spec.settings.mass_kg*9.81*.005;
   state.ratio.value.fromArray(f.normal_N.map((v,i)=>v/(weight*(i<2?spec.settings.front_pct:100-spec.settings.front_pct))));
   const m=f.focus;
   marker.visible=!!m;
   if(m?.point_m)marker.position.fromArray(m.point_m);
   else if(m?.wheel!=null){
     const [x,y,z,,w]=spec.wheels[m.wheel];
     marker.position.set(x,y+Math.sign(y)*(w*.53),z-f.wheel_mm[m.wheel]*.001*scale)
   }
   redraw()
 }
 function clearBeam(){
   for(const [item,old] of restores)item.visible=old;
   for(const item of shape){scene.remove(item);item.geometry.dispose();item.material.dispose()}
   restores=[];shape=[];
 }
 function beam(summary,factor=1){
   clearBeam();
   for(const [name,wing] of Object.entries(summary?.wings||{})){
     const part=pieces.get(name);if(!part||!wing.valid_small_deflection)continue;
     const g=part.geometry.clone();g.computeBoundingBox();
     const min=g.boundingBox.min.z,top=min+wing.height_mm/1000+.05;
     const v=g.attributes.position,colors=new Float32Array(v.count*3);
     const low=new T.Color(0x167f95),high=new T.Color(0xf47925);
     const amp=Math.max(...wing.support_x_mm.map(Math.abs),wing.peak_mm,.0001);
     const scale=Math.min(factor,80/amp)*.001;
     for(let i=0;i<v.count;i++){
       const y=v.getY(i),z=v.getZ(i);
       const u=clamp(y*1000/wing.span_mm+.5,0,1)*64,k=Math.min(63,Math.floor(u)),s=u-k;
       const slide=clamp(y*1000/wing.spacing_mm+.5,0,1);
       const h=clamp((z-min)/(top-min-.025),0,1);
       const dz=(wing.z_mm[k]*(1-s)+wing.z_mm[k+1]*s)*h;
       const dx=(wing.support_x_mm[0]*(1-slide)+wing.support_x_mm[1]*slide)*h*h*(3-h)/2;
       v.setXYZ(i,v.getX(i)+dx*scale,y,z-dz*scale);
       low.clone().lerp(high,clamp(Math.hypot(dx,dz)/amp,0,1)).toArray(colors,i*3)
     }
     g.setAttribute('color',new T.BufferAttribute(colors,3));g.computeVertexNormals();g.computeBoundingSphere();
     const m=new T.Mesh(g,new T.MeshLambertMaterial({side:T.DoubleSide,vertexColors:true}));
     const ghost=new T.LineSegments(new T.EdgesGeometry(part.geometry,20),new T.LineBasicMaterial({color:0x875027,transparent:true,opacity:.45}));
     restores.push([part,part.visible]);part.visible=false;
     scene.add(m,ghost);shape.push(m,ghost)
   }
   redraw();return restores.length
 }
 return {pose,beam,view,active:()=>group.visible,clearBeam}
}
