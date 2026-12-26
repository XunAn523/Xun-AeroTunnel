// GPU check with the stock browser adapter. Only /, immutable scene assets
// and read-only archive endpoints are loaded. No conversation or tool writes.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const base=process.env.XA_URL||'http://127.0.0.1:18762/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-gpu','--use-angle=d3d11']});
 try{
 const p=await b.newPage({viewport:{width:1000,height:630}});
 const errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 p.on('console',msg=>{if(msg.type()==='error'||/GL_INVALID|Shader Error/.test(msg.text()))errors.push(msg.text().slice(0,700))});
 const rows=fs.readFileSync('docs/v2/gpu-post.csv','utf8').trim().split(/\r?\n/).slice(1);
 const out=['run,triangles,draws,first_slice_ms,particles_ready_ms,fps,p95_ms,renderer'];
 await p.request.get(base);
 await p.route('**/*',r=>r.request().method()==='GET'?r.continue():r.abort());
 await p.addInitScript(()=>{window.frameReady=()=>{window.testReady=true}});
 for(const row of rows){
   const run=row.split(',')[0];
   await p.goto(base+'ui/scene.html?id='+encodeURIComponent(run));
   await p.waitForFunction(()=>window.testReady);
   const result=await p.evaluate(async()=>{
     const t=window.tunnel;
     const frame=()=>new Promise(requestAnimationFrame);
     const gl=document.querySelector('#stage canvas').getContext('webgl2');
     applyAction('layers',{flow:false,lowFlow:false,measure:false,motion:false,floor:false});
     await frame();
     const hash=()=>{
        const a=document.querySelector('#stage canvas'),c=document.createElement('canvas');c.width=120;c.height=72;
        const ctx=c.getContext('2d');ctx.drawImage(a,0,0,120,72);
        return ctx.getImageData(0,0,120,72).data.reduce((n,x)=>n+x,0)
     };
     const before=hash(),start=performance.now();
     await t.field.show({mode:'slice',axis:1,position:.5});await frame();
     const slice=hash(),first=performance.now()-start;
     const next=performance.now();
     await t.field.show({mode:'particles'});await frame();
     const particles=hash(),init=performance.now()-next;
     const begin=performance.now();
     while(performance.now()-begin<1550)await frame();
     return {before,slice,first,particles,init,error:gl.getError(),...t.stats()}
   });
   assert.deepEqual(errors,[]);
   assert.ok(!result.software&&result.triangles>0&&result.before>0&&result.fps>0);
   assert.notEqual(result.before,result.slice);assert.notEqual(result.before,result.particles);
   assert.equal(result.error,0);
   const line=[run,result.triangles,result.draws,...[result.first,result.init,result.fps,result.p95].map(x=>x.toFixed(2)),'"'+result.name+'"'].join(',');
   console.log(line);out.push(line);
 }
 fs.writeFileSync('docs/v2/gpu-render.csv',out.join('\n')+'\n');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
