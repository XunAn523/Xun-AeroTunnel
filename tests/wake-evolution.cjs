// Only pre-existing archived velocity fields. No API writes or cache construction.
const {chromium}=require('../viewer/node_modules/playwright-core');
const fs=require('node:fs'),assert=require('node:assert/strict');
const base=process.env.XA_URL||'http://127.0.0.1:18762/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-gpu','--use-angle=d3d11']});
 const quick=process.argv.includes('--quick'),out='work/temporal';
 fs.mkdirSync(out,{recursive:true});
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
        if(r.url.includes('/gpu/replay/'))window.payload=r.clone().arrayBuffer();
        return r
      }
   });
   const rows=[];
   for(const id of ['flow-gr86-001','flow-15d8d05b19544c','cayman-qv8oi07i','cayman-dpnz8f04']){
     await p.goto(base+'ui/scene.html?id='+id);await p.waitForFunction(()=>window.testReady);
     const r=await p.evaluate(async()=>{
       const f=window.tunnel.field;
       await f.show({source:'gpu',mode:'smoke',external:true,shape:'zones',fixed:true});
       const {dims:[nx,ny,nz],body:[lo,hi],speed,bounds:[l,h],length_m:L}=window.meta;
       const dx=(h[0]-l[0])/nx,dy=(h[1]-l[1])/ny,dz=(h[2]-l[2])/nz;
       const tail=Math.floor((hi[0]-l[0])/dx),plane=nx*ny;
       const dt=Math.min(f.live().limit,1/1200),slots=nx*ny*nz;
       const mask=new Uint8Array(slots),directions=[1,-1,nx,-nx,plane,-plane];
       const indices=new Int32Array(slots);
       const metrics=[];
       let prior;
       // Track thresholded, 6-connected positive-Q volumes in the central wake.
       // Split = two regions with >=3 voxels of overlap with one prior region.
       for(let t=16;t<=960;t+=8){
          const now=f.advance(performance.now(),{step:t,dt,seeking:true});
          if(now!==t||f.live().error)throw Error('frame '+now+' '+f.live().error);
          if(t<240)continue;
          const u=new Float16Array((await f.velocitySnapshot()).buffer);
          let cross=0,n=0;
          for(let z=2;z<nz-4;z++)for(let y=3;y<ny-3;y++)for(let x=tail+2;x<nx-3;x++){
            const k=x+nx*y+plane*z,i=4*k;
            if(u[i+3]<.997)continue;
            if(x>=tail+7&&x<=tail+11&&Math.abs(y-ny/2)<5&&Math.abs(z-nz*.29)<5){cross+=u[i+1];n++}
            const d=(s,h,j)=>(u[i+4*s+j]-u[i-4*s+j])/(2*h);
            const ux=d(1,dx,0),uy=d(nx,dy,0),uz=d(plane,dz,0);
            const vx=d(1,dx,1),vy=d(nx,dy,1),vz=d(plane,dz,1);
            const wx=d(1,dx,2),wy=d(nx,dy,2),wz=d(plane,dz,2);
            const q=(ux*(vy+wz)+vy*wz-uy*vx-uz*wx-vz*wy)*L*L/(speed*speed);
            if(!Number.isFinite(q))throw Error('nonfinite Q');
            if(q>20)mask[k]=1
          }
          let count=0,volume=0;
          const labels=new Int32Array(slots),branches=new Map();
          for(let k=0;k<slots;k++)if(mask[k]){
            mask[k]=0;indices[0]=k;let size=1;
            for(let i=0;i<size;i++)for(const d of directions){
               const j=indices[i]+d;
               if(mask[j]){indices[size++]=j;mask[j]=0}
            }
            if(size<12)continue;
            count++;volume+=size;
            const overlaps=new Map();
            for(let j=0;j<size;j++){
              const i=indices[j];labels[i]=count;
              if(prior?.[i])overlaps.set(prior[i],(overlaps.get(prior[i])||0)+1)
            }
            for(const [prev,amount] of overlaps)if(amount>=3)branches.set(prev,1+(branches.get(prev)||0))
          }
          const split=[...branches.values()].filter(v=>v>1).length;
          metrics.push([t,+(dt*t).toFixed(8),+(cross/n).toFixed(6),count,volume,split]);prior=labels
       }
       return metrics
     });
     const vals=r.map(m=>m[2]),flips=vals.filter((v,i)=>i>1&&(v-vals[i-1])*(vals[i-1]-vals[i-2])<0).length;
     const splits=r.reduce((s,m)=>s+m[5],0);
     console.log(id,Math.min(...vals),Math.max(...vals),flips,splits);
     assert(flips>0&&splits>0);
     rows.push(...r.map(m=>[id,...m].join(',')))
   }
   assert.deepEqual(errors,[]);
   fs.writeFileSync(out+'/evolution.csv',['run,step,time_s,lateral_mps,components,q20_cells,split_candidates',...rows].join('\n')+'\n')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
