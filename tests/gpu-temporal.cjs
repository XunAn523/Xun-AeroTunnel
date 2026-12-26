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
   const runs=fs.readFileSync('docs/v2/gpu-post.csv','utf8').trim().split(/\r?\n/).slice(1).map(row=>row.split(',')[0]);
   const rows=[];
   const subset=process.argv.find(x=>x.startsWith('--runs='))?.slice(7).split(',');
   for(const run of subset||(quick?['cayman-dpnz8f04']:runs)){
     await p.goto(base+'ui/scene.html?id='+encodeURIComponent(run));
     await p.waitForFunction(()=>window.testReady);
     for(const source of ['gpu','replay']){
       const data=await p.evaluate(async source=>{
         const f=window.tunnel.field;
         await f.show({mode:'smoke',source,external:true,fixed:true,shape:'zones',radius:.075,opacity:.72});
         const dt=source==='replay'?f.live().duration/72:Math.min(f.live().limit,1/1200);
         const advance=async step=>{
           for(let i=0;i<100;i++){
             const n=f.advance(performance.now(),{step,dt,seeking:true});
             if(f.live().error)throw Error(f.live().error);
             if(n===step)return;
             await new Promise(requestAnimationFrame)
           }
           throw Error('未到达 '+step+' '+JSON.stringify(f.live()))
         };
         await advance(0);
         const get=async()=>new Float16Array((await f.velocitySnapshot()).buffer);
         const base=await get();
         const {dims:[nx,ny,nz],body:[lo,hi],speed,bounds:[l,h],length_m:L}=window.meta;
         const dx=(h[0]-l[0])/nx,dy=(h[1]-l[1])/ny,dz=(h[2]-l[2])/nz;
         const tail=Math.floor((hi[0]-l[0])/dx),plane=nx*ny;
         // Changes of velocity, curl and the positive-Q set in a fixed wake volume.
         function changes(a,b){
           let count=0,du=0,curl=0,born=0,lost=0,core=0,peak=0;
           const grad=(arr,i)=>{
             const diff=(s,h,j)=>(arr[i+4*s+j]-arr[i-4*s+j])/(2*h);
             const ux=diff(1,dx,0),uy=diff(nx,dy,0),uz=diff(plane,dz,0);
             const vx=diff(1,dx,1),vy=diff(nx,dy,1),vz=diff(plane,dz,1);
             const wx=diff(1,dx,2),wy=diff(nx,dy,2),wz=diff(plane,dz,2);
             return [wy-vz,uz-wx,vx-uy,(ux*(vy+wz)+vy*wz-uy*vx-uz*wx-vz*wy)*L*L/(speed*speed)>20]
           };
           for(let z=2;z<nz-3;z++)for(let y=3;y<ny-3;y++)for(let x=tail+2;x<nx-2;x++){
             const i=4*(x+nx*y+plane*z);
             if(a[i+3]<.997)continue;
             const g=grad(a,i),k=grad(b,i);
             let diff=0;
             for(let j=0;j<3;j++){
               diff+=(b[i+j]-a[i+j])**2;
               curl+=(g[j]-k[j])**2
             }
             du+=diff;peak=Math.max(peak,diff);
             core+=k[3];born+=!g[3]&&k[3];lost+=g[3]&&!k[3];count++
           }
           return {wake_rms_mps:Math.sqrt(du/count),max_diff_mps:Math.sqrt(peak),curl_rms_per_s:Math.sqrt(curl/count),q20:core,entered:born,exited:lost}
         }
         let checked=0,worst=0,sqError=0,maxUlp=0,errors=0,maskErrors=0,frames=0,rewind=0,restore=0;
         const inspect=v=>{
           for(let i=0;i<base.length;i++){
             if(!Number.isFinite(v[i]))errors++;
             if(((i&3)===3||base[i|3]<.997)&&base[i]!==v[i])maskErrors++
           }
           frames++
         };
         let start,end,prior,target,targetField;
         const begin=performance.now();
         if(source==='replay'){
            const bytes=await window.payload,n=new DataView(bytes).getUint32(0,true);
            const values=new Float16Array(bytes.slice(n+4)),half=new Float16Array(1),bits=new Uint16Array(half.buffer);
            for(let frame=1;frame<=12;frame++){
              await advance(frame*6);
              end=await get();inspect(end);const actual=new Uint16Array(end.buffer);
              if(frame===6){prior=end;targetField=end;target=36}
              let j=(frame-1)*nx*ny*nz*3;
              for(let i=0;i<end.length;i+=4)for(let k=0;k<3;k++){
                half[0]=base[i+k]+values[j++];
                const diff=Math.abs(end[i+k]-half[0]);
                if(diff!==0){
                  worst=Math.max(worst,diff);sqError+=diff*diff;
                  maxUlp=Math.max(maxUlp,Math.abs(actual[i+k]-bits[0]))
                }
                checked++
              }
            }
         }else{
            // Compare after the inlet has reached the same downstream distance at every speed.
            const travel=lengths=>Math.ceil(lengths*L/speed/dt);
            target=travel(.85);await advance(target);targetField=await get();inspect(targetField);
            await advance(travel(2.35));prior=await get();inspect(prior);
            await advance(travel(2.56));end=await get();inspect(end)
         }
         const elapsed=performance.now()-begin;
         const live=f.live(),final=live.step;
         const stats=changes(prior,end),offset=changes(base,end);
         await advance(target);
         const replayed=await get();
         for(let i=0;i<base.length;i++)rewind+=Number(replayed[i]!==targetField[i]);
         await f.show({mode:'smoke',source:'steady',external:true,shape:'zones'});
         await advance(0);
         const restored=await get();
         for(let i=0;i<base.length;i++)restore+=Number(restored[i]!==base[i]);
         return {source,speed_kmh:speed*3.6,device:live.device,step:final,t_ms:1000*live.clock,maxCo:live.maxCo||'',checked,worst,maxUlp,rmse:Math.sqrt(sqError/(checked||1)),frames,
           errors,maskErrors,rewind,restore,base_rms_mps:offset.wake_rms_mps,...stats,wall_ms:elapsed,MiB:live.bytes/1048576}
       },source);
       const row={run,...data};
       rows.push(row);
       console.log(JSON.stringify(row));
       const path=out+'/velocity'+(quick?'-quick':subset?'-part':'')+'.csv';
       fs.writeFileSync(path,[Object.keys(row).join(','),...rows.map(r=>Object.values(r).map(v=>typeof v==='number'?+v.toFixed(8):v).join(','))].join('\n')+'\n');
       assert(data.wake_rms_mps>0&&data.curl_rms_per_s>0&&data.entered>0&&data.exited>0);
       assert.equal(data.errors+data.maskErrors+data.rewind+data.restore,0);
       assert(data.worst<.0001);
     }
   }
   assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
