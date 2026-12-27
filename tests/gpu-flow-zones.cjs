// Only pre-existing archived velocity fields. No API writes or cache construction.
const {chromium}=require('../viewer/node_modules/playwright-core');
const fs=require('node:fs'),assert=require('node:assert/strict');
const base=process.env.XA_URL||'http://127.0.0.1:18762/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-gpu','--use-angle=d3d11']});
 const quick=process.argv.includes('--quick'),out='work/full-tunnel';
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
   await p.addInitScript(()=>{window.frameReady=()=>{window.testReady=true}});
   const runs=fs.readFileSync('docs/v2/gpu-post.csv','utf8').trim().split(/\r?\n/).slice(1).map(row=>row.split(',')[0]);
   const rows=['run,mode,device,step,time_s,front_px,floor_px,wing_px,wake_px,all_px,hidden_px,motion_px,rewind_px,inlet_tiles,early_rear_px,core_cells,dry_core_cells,marked_cells,dry_marked_cells,peak_mark,grid,rewind_mark_diffs'];
   for(const run of quick?['cayman-dpnz8f04']:runs){
     await p.goto(base+'ui/scene.html?id='+encodeURIComponent(run));
     await p.waitForFunction(()=>window.testReady);
     {
       const mode='smoke';
       const data=await p.evaluate(async mode=>{
         const t=window.tunnel,f=t.field;
         await f.show({mode,external:true,fixed:true,source:'gpu',shape:'zones',radius:.075,opacity:.72});
         const plan=f.plan(),names=['nose','floor','wing','wake'];
         const c=document.createElement('canvas');c.width=400;c.height=240;
         const ctx=c.getContext('2d',{willReadFrequently:true});
         const view=name=>t.setCamera(t.framePart(plan.views[name]));
         const advance=async step=>{
           const dt=Math.min(f.live().limit,1/1200);
           for(let i=0;i<100;i++){
             const n=f.advance(performance.now(),{step,dt,seeking:true});
             if(n===step)return;
             await new Promise(requestAnimationFrame)
           }
           throw Error(f.live().error||'failed to seek')
         };
         const image=()=>{
           ctx.clearRect(0,0,400,240);ctx.drawImage(f.snapshot(),0,0,400,240);
           return ctx.getImageData(0,0,400,240).data
         };
         const pixels=(a,b)=>{let n=0;for(let k=3;k<a.length;k+=4)if(Math.abs(a[k]-(b?b[k]:0))>8)n++;return n};
         // Look straight into the inlet before the leading edge reaches the car.
         const [x,y0,y1,z0,z1]=plan.inlet,{speed,length,limit}=f.live();
         const dt=Math.min(limit,1/1200);
         const h=z1-z0,w=y1-y0;
         t.setCamera(t.framePart({target:[x,(y0+y1)/2,(z0+z1)/2],direction:[-1,0,0],width:w*1.06,height:h*1.06}));
         await advance(Math.ceil(.15*length/(speed*dt)));
         const inlet=image();
         const filled=new Set();
         // Interior 80% of projected inlet, subdivided both laterally and vertically.
         const aspect=window.innerWidth/window.innerHeight;
         const vh=Math.max(h,w/aspect)*1.06;
         const iw=400*.80*w/(aspect*vh),ih=240*.80*h/vh;
         for(let j=0;j<240;j++)for(let i=0;i<400;i++){
           const u=(i-200)/iw+.5,v=(j-120)/ih+.5;
           if(u>=0&&u<1&&v>=0&&v<1&&inlet[(j*400+i)*4+3]>4)filled.add(Math.floor(v*6)*8+Math.floor(u*8))
         }
         view('wake');f.filter([0,0,1,1]);
         const earlyRear=pixels(image());
         f.filter([1,1,1,1]);view('all');
         const full=Math.ceil(2.6*length/speed/dt);
         await advance(full);
         const raw=await f.wakeSnapshot(true);
         const dye=new Float16Array(raw.dye.buffer),core=new Float16Array(raw.core.buffer);
         const ink=new Float16Array(raw.ink.buffer);
         let cells=0,dry=0,rotating=0,drySwirl=0;
         for(let k=0;k<core.length;k+=4){
           const q=.52*core[k+3]+.48*Math.hypot(core[k],core[k+1],core[k+2]);
           if(!Number.isFinite(q))throw Error('invalid core field');
           if(q>=.49)cells++;
           if(dye[k]<.00199&&q>0)dry++;
         }
         const [low,high]=f.bounds(),[nx,ny,nz]=raw.coarseDims,[mx,my,mz]=raw.dims;
         const map=raw.dims.map((n,i)=>Array.from({length:n},(_,j)=>Math.floor(
            (raw.origin[i]+(j+.5)*raw.extent[i]/n-low[i])/(high[i]-low[i])*raw.coarseDims[i]-.5)));
         let peak=0;
         for(let k=0;k<ink.length;k+=4){
           if(ink[k]===0)continue;
           if(!(ink[k]>0&&ink[k]<=1.001&&Number.isFinite(ink[k+1]+ink[k+2]+ink[k+3])))throw Error('invalid transported dye');
           peak=Math.max(peak,ink[k]);rotating++;
           const x=map[0][(k/4)%mx],y=map[1][Math.floor(k/(4*mx))%my],z=map[2][Math.floor(k/(4*mx*my))];
           // A marked cell must have actual inlet smoke in its interpolation stencil.
           let wet=false;
           for(let j=0;j<8&&!wet;j++){
             const a=Math.max(0,Math.min(nx-1,x+(j&1))),b=Math.max(0,Math.min(ny-1,y+((j>>1)&1))),c=Math.max(0,Math.min(nz-1,z+(j>>2)));
             wet=dye[4*(a+nx*(b+ny*c))]>.0019
           }
           if(!wet)drySwirl++
         }
         const a=image(),step=f.live().step;
         const isolated=names.map((name,i)=>{
           view(name);f.filter(names.map((_,j)=>Number(i===j)));
           return pixels(image())
         });
         view('all');f.filter([0,0,0,0]);
         const blank=pixels(image());
         f.filter([1,1,1,1]);
         if(step!==f.live().step)throw Error('filter advanced time');
         await advance(full+30);const motion=pixels(a,image());
         await advance(full);const rewind=pixels(a,image());
         const restored=(await f.wakeSnapshot(true)).ink;
         let mismatches=0;
         for(let j=0;j<restored.length;j++)if(restored[j]!==raw.ink[j])mismatches++;
         const r=f.live();
         if(r.error)throw Error(r.error);
         return [r.device,r.step,r.clock,...isolated,pixels(a),blank,motion,rewind,filled.size,earlyRear,cells,dry,rotating,drySwirl,peak,raw.dims.join('x'),mismatches]
       },mode);
       console.log(run,mode,data.join(','));
       assert.ok(data.slice(3,8).every(n=>n>60),'empty region');
       assert.equal(data[8],0);assert.ok(data[9]>40);assert.ok(data[10]<10);
       assert.equal(data[11],48,'inlet coverage');assert.equal(data[12],0,'unexpected downstream source');
       assert.ok(data[13]>0,'no resolved rotation');assert.equal(data[14],0,'detached from dye');
       assert.ok(data[15]>0,'no rotating smoke');assert.equal(data[16],0,'rotation appeared before smoke');
       assert.equal(data[19],0,'rewind changed material state');
       rows.push([run,mode,...data].join(','));
       assert.deepEqual(errors,[])
     }
   }
   assert.equal(new Set(seen).size,quick?1:runs.length);
   if(!quick)fs.writeFileSync('docs/v2/transport-check.csv',rows.join('\n')+'\n')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
