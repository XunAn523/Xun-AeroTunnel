// Read-only check. Count rendered WebGPU pixels, avoid inference from frame callbacks alone.
const {chromium}=require('../viewer/node_modules/playwright-core');
const fs=require('node:fs'),assert=require('node:assert/strict');
const base=process.env.XA_URL||'http://127.0.0.1:18762/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-gpu','--use-angle=d3d11']});
 try{
 const p=await b.newPage({viewport:{width:1000,height:630}});
 const errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 p.on('console',m=>{if(m.type()==='error'||/validation|Shader Error|WGSL/i.test(m.text()))errors.push(m.text().slice(0,700))});
 await p.request.get(base);
 await p.route('**/*',r=>r.request().method()==='GET'?r.continue():r.abort());
 await p.addInitScript(()=>{window.frameReady=()=>{window.testReady=true}});
 const runs=fs.readFileSync('docs/v2/gpu-post.csv','utf8').trim().split(/\r?\n/).slice(1).map(row=>row.split(',')[0]);
 const rows=['run,mode,device,frames,transport_s,fps,p95_ms,scale,coverage_px,changes_px,steps,step_ms,p99_ms,depth_passes,heap_MiB,gpu_advection_ms,gpu_drawing_ms,rewind_diff_px,progress_error_ms'];
 const quick=process.argv.includes('--quick');
 for(const run of quick?runs.slice(1,2):runs){
   await p.goto(base+'ui/scene.html?id='+encodeURIComponent(run));
   await p.waitForFunction(()=>window.testReady);
   {
     const mode='smoke';
     const result=await p.evaluate(async mode=>{
        const t=window.tunnel;
        const options={mode,fixed:true,origin:[.064,.45,.368],shape:'rake',radius:.075,opacity:.58};
        applyAction('layers',{flow:false,lowFlow:false,measure:false,motion:false,floor:true,playback:2});
        await t.field.show(options);
        const frame=()=>new Promise(requestAnimationFrame);
        const watch=async n=>{for(let j=0;j<n;j++){await frame();const v=t.field.live();if(v.error)throw Error(v.error)}};
        const until=async n=>{const start=performance.now();while(t.field.live().rendered<n){await watch(1);if(performance.now()-start>22000)throw Error('timeout')}};
        await until(108);
        const pixels=()=>{
          const a=t.field.snapshot(),c=document.createElement('canvas');
          c.width=160;c.height=100;
          const ctx=c.getContext('2d');ctx.drawImage(a,0,0,160,100);
          return ctx.getImageData(0,0,160,100).data
        };
        const before=pixels();
        await until(130);
        const after=pixels();
        let size=0,changed=0;
        for(let i=3;i<after.length;i+=4){if(after[i]>4)size++;if(Math.abs(before[i]-after[i])>1)changed++}
        const current=t.field.live(),stat=t.stats();
        await t.field.show({...options,paused:true});await watch(2);
        const paused=t.field.live().step;
        await watch(3);
        if(t.field.live().step!==paused)throw Error('Pause failed');
        const dt=current.dt;
        const forward=n=>{
          for(let j=0;j<50;j++){
            if(t.field.advance(performance.now(),{step:n,dt,seeking:true})===n)return;
          }
          throw Error('seek')
        };
        forward(184);const a=pixels();forward(50);forward(184);const b=pixels();
        let diff=0;for(let i=3;i<b.length;i+=4)if(Math.abs(a[i]-b[i])>1)diff++;
        const progress=Math.abs(current.clock-((current.rendered-1)/current.fps+1/60)/10)*1000;
        return {...current,size,changed,diff,progress}
     },mode);
     if(rows.length<=2||quick)await p.screenshot({path:'work/p111213/'+mode+'.png'});
     const r=result;
     const line=[run,mode,r.device,r.rendered,r.clock.toFixed(5),r.fps?.toFixed(2),r.p95?.toFixed(2),r.quality,r.size,r.changed,r.step,(1000*r.dt).toFixed(4),r.p99.toFixed(2),r.redraws,(r.bytes/1048576).toFixed(2),r.gpuMs?.update.toFixed(4),r.gpuMs?.draw.toFixed(4),r.diff,r.progress.toFixed(4)].join(',');
     console.log(line);rows.push(line);
     assert.ok(r.running&&r.step>=30&&r.size>10&&r.changed>1&&r.diff===0&&r.progress<=2.17&&r.redraws<10,line);
     assert.deepEqual(errors,[]);
   }
   await p.evaluate(()=>window.tunnel.field.hide())
 }
 if(!quick)fs.writeFileSync('docs/v2/gpu-p11-render.csv',rows.join('\n')+'\n');
 }catch(e){console.error(e);process.exitCode=1}finally{await b.close()}
})();
