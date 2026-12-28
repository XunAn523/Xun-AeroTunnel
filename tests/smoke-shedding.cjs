// Only pre-existing archived velocity fields. No API writes or cache construction.
const {chromium}=require('../viewer/node_modules/playwright-core');
const fs=require('node:fs'),assert=require('node:assert/strict');
const base=process.env.XA_URL||'http://127.0.0.1:18762/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-gpu','--use-angle=d3d11']});

 try{
   const p=await b.newPage({viewport:{width:900,height:520}});
   const errors=[],seen=[];
   p.on('pageerror',e=>errors.push(e.message));
   p.on('console',m=>{if(/validation|Shader Error|WGSL/i.test(m.text()))errors.push(m.text().slice(0,350))});
   await p.request.get(base);
   await p.route('**/*',r=>{
     const req=r.request(),url=new URL(req.url());
     if(req.method()!=='GET')return r.abort();
     if(url.pathname.includes('/gpu/volume/')){
       if(url.searchParams.get('cached')!=='true'){errors.push(url.href);return r.abort()}
       seen.push(url.pathname.split('/').pop())
     }
     return r.continue()
   });
   await p.addInitScript(()=>{
      window.frameReady=()=>{window.testReady=true};
      const original=window.fetch;
      window.fetch=async(...args)=>{
        const r=await original(...args);
        if(r.url.includes('/gpu/volume/'))window.meta=JSON.parse(r.headers.get('X-Field'));
        return r
      }
   });
   // Use the wing's aft edge, span and height to place identical probes on the two cars.
   const rows=[],images=[],transport=[];
   let probe;
   for(const id of ['cayman-dpnz8f04','cayman-qv8oi07i']){
     await p.goto(base+'ui/scene.html?id='+id);await p.waitForFunction(()=>window.testReady);
     const result=await p.evaluate(async wing=>{
       const f=window.tunnel.field;
       await f.show({source:'gpu',mode:'smoke',external:true,shape:'zones',fixed:true});
       const {dims:[nx,ny,nz],bounds:[lo,hi],length_m:L}=window.meta;
       wing=wing||window.meta.wing_bounds;
       const dx=(hi[0]-lo[0])/nx,dy=(hi[1]-lo[1])/ny,dz=(hi[2]-lo[2])/nz;
       const dt=Math.min(1/1200,f.live().limit),series=[];
       // An independent side camera looks across both tip regions. Track
       // visible colour as well as the unfiltered field, which can remain
       // rotational even after the dye contrast has faded.
       const rendered=[],sections=[];
       const camera=window.tunnel.framePart({target:[window.meta.body[1][0]+.44*L,0,wing[1][2]-.03*L],
         direction:[0,-1,0],width:1.12*L,height:.45*L});
       window.tunnel.setCamera(camera);
       const canvas=document.createElement('canvas');canvas.width=720;canvas.height=416;
       const ctx=canvas.getContext('2d',{willReadFrequently:true});
       function exposure(left){
         const pixels=ctx.getImageData(left,148,146,116).data;
         let purple=0,translucent=0,smoke=0;
         for(let k=0;k<pixels.length;k+=4){
           const a=pixels[k+3];if(a<=32)continue;
           smoke++;
           if(pixels[k]>pixels[k+1]+4&&pixels[k+2]>pixels[k]+25){
              purple++;if(a<242)translucent++
           }
         }
         return {purple,translucent,smoke}
       }
       for(let tick=0;tick<=720;tick+=12){
         if(f.advance(performance.now(),{step:tick,dt,seeking:true})!==tick)throw Error('clock');
         ctx.clearRect(0,0,720,416);ctx.drawImage(f.snapshot(),0,0,720,416);
         const a=exposure(139),b=exposure(562);
         rendered.push({tick,ms:+(tick*dt*1000).toFixed(3),near_smoke:a.smoke,near_purple:a.purple,
            near_translucent:a.translucent,far_smoke:b.smoke,far_purple:b.purple});
         const raw=await f.wakeSnapshot(tick>=204);
         if(raw.ink){
           const [mx,my,mz]=raw.dims,delta=raw.extent.map((v,i)=>v/raw.dims[i]);
           const ink=new Float16Array(raw.ink.buffer);
           // Compare material, not image pixels, in an identical upper wake
           // observation box at both tip locations on both variants.
           for(const side of [0,1])for(const aft of [.018,.18,.38,.68]){
             const ix=Math.floor((wing[1][0]+aft*L-raw.origin[0])/delta[0]);
             let mass=0,cy=0,cz=0,sq=0,peak=0;
             for(let iz=0;iz<mz;iz++){
               const z=raw.origin[2]+(iz+.5)*delta[2]-wing[1][2];
               if(z<-.086*L||z>.046*L)continue;
               for(let iy=0;iy<my;iy++){
                 const y=raw.origin[1]+(iy+.5)*delta[1]-wing[side][1];
                 if(Math.abs(y)>.080*L)continue;
                 const weight=ink[4*(ix+mx*(iy+my*iz))];
                 peak=Math.max(peak,weight);mass+=weight;cy+=y*weight;cz+=z*weight;
                 sq+=(y*y+z*z)*weight
               }
             }
             const norm=1/Math.max(mass,1.e-10);
             cy*=norm;cz*=norm;
             const rms=Math.sqrt(Math.max(0,sq*norm-cy*cy-cz*cz));
             const mm=v=>mass>1.e-5?+(1000*v).toFixed(2):'';
             sections.push({tick,ms:+(tick*dt*1000).toFixed(3),side,aft_L:aft,
                peak:+peak.toFixed(6),mass_cells:+mass.toFixed(5),dy_mm:mm(cy),dz_mm:mm(cz),rms_radius_mm:mm(rms)})
           }
         }
         const core=new Float16Array(raw.core.buffer),dye=new Float16Array(raw.dye.buffer);
         for(let side=0;side<2;side++){
           // Count consecutive x sections with a strong positive-Q signal. Gaps are
           // visual separation candidates only, never a physical shedding frequency.
           let wet=0,filled=0,segments=0,axial=0,span=0,extent=0;
           for(let x=0;x<nx;x++){
             const aft=lo[0]+(x+.5)*dx-wing[1][0];
             if(aft<0||aft>.68*L)continue;
             let here=0;
             for(let y=0;y<ny;y++){
               if(Math.abs(lo[1]+(y+.5)*dy-wing[side][1])>.083*L)continue;
               for(let z=0;z<nz;z++){
                 const above=lo[2]+(z+.5)*dz-wing[1][2];
                 if(above<-.079*L||above>.05*L)continue;
                 const k=4*(x+nx*(y+ny*z));
                 if(dye[k]>.002)wet++;
                 const q=.52*core[k+3]+.48*Math.hypot(core[k],core[k+1],core[k+2]);
                 if(q<.49)continue;
                 if(dye[k]<.00199)throw Error('core in dry volume');
                 here++;axial+=core[k]
               }
             }
             if(here){extent=aft;filled+=here;span++}
             else {if(span>=2)segments++;span=0}
           }
           if(span>=2)segments++;
           series.push({side,tick,ms:+(tick*dt*1000).toFixed(3),wet,filled,segments,
             extent_m:+extent.toFixed(4),axial_mean:filled?+(axial/filled).toFixed(4):0})
         }
       }
       if(f.live().error)throw Error(f.live().error);
       return {series,wing,rendered,sections}
     },probe);
     probe=result.wing;
     transport.push(...result.sections.map(r=>({id,...r})));
     images.push(...result.rendered.map(row=>({id,...row})));
     rows.push(...result.series.map(row=>({id,...row})));
     for(const s of [0,1]){
       const a=result.series.filter(r=>r.side===s),first=k=>a.find(r=>r[k]>0)?.ms;
       console.log(id,s,first('wet'),first('filled'),a.find(r=>r.segments>=2)?.ms,Math.max(...a.map(r=>r.extent_m)));
       assert.ok(first('wet')>0);
       if(id==='cayman-dpnz8f04'){
         const tip=a.find(r=>r.filled>0),split=a.find(r=>r.segments>=2);
         assert.ok(tip.ms>first('wet')&&split.ms>tip.ms);
         assert.ok(split.extent_m>tip.extent_m+.5);
         assert.ok(a.find(r=>r.ms===200).axial_mean*(s?-1:1)>.3);
       }else assert.equal(first('filled'),undefined)
     }
   }
   // Inlet-connected tip ribbons should persist after the front passes.
   // Compare the marked scalar itself, independent of tint or camera.
   for(const side of [0,1]){
     const plane=(x,id='cayman-dpnz8f04')=>transport.filter(r=>r.id===id&&r.ms>=400&&r.side===side&&r.aft_L===x);
     const near=plane(.018),mid=plane(.38),far=plane(.68),stock=plane(.018,'cayman-qv8oi07i');
     const mean=(a,key)=>a.reduce((s,v)=>s+v[key],0)/a.length;
     assert.equal(near.length,21);
     assert.ok(near.every(r=>r.peak>.05),'disconnected tip');
     assert.ok(mean(near,'peak')>3*mean(stock,'peak'));
     assert.ok(mean(mid,'peak')>mean(far,'peak')&&mean(mid,'peak')<mean(near,'peak'));
     assert.ok(mean(mid,'rms_radius_mm')>mean(near,'rms_radius_mm'),'no spreading');
     const range=mid.map(r=>r.dy_mm);
     assert.ok(Math.max(...range)-Math.min(...range)>10,'stationary centroid');
   }
   fs.writeFileSync('docs/v2/transport-sections.csv',[Object.keys(transport[0]).join(','),...transport.map(r=>Object.values(r).join(','))].join('\n')+'\n');
   fs.writeFileSync('docs/v2/transport-tips.csv',[Object.keys(rows[0]).join(','),...rows.map(r=>Object.values(r).join(','))].join('\n')+'\n');
   fs.writeFileSync('docs/v2/transport-fade.csv',[Object.keys(images[0]).join(','),...images.map(r=>Object.values(r).join(','))].join('\n')+'\n');
   const wingShots=images.filter(r=>r.id==='cayman-dpnz8f04');
   const totals=(a,k)=>a.reduce((s,r)=>s+r[k],0);
   const full=wingShots.filter(r=>r.ms>=400);
   const peak=totals(full,'near_purple');
   console.log('near, translucent, far, far smoke',peak,totals(full,'near_translucent'),totals(full,'far_purple'),totals(full,'far_smoke'));
   assert.ok(peak>500&&totals(full,'near_translucent')>.9*peak);
   assert.ok(totals(full,'far_smoke')>10000&&totals(full,'far_purple')<.15*peak);
   assert.equal(totals(wingShots.filter(r=>r.ms<100),'near_purple'),0);
   assert.deepEqual(errors,[]);
   assert.equal(new Set(seen).size,2);
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
