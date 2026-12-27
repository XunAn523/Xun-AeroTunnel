const assert=require('node:assert/strict'),fs=require('node:fs');
module.exports=async({p,go,click,wait,checks,errs,forbidden})=>{
 const out='work/full-tunnel';fs.mkdirSync(out,{recursive:true});
 const capture=async name=>{await wait(160);await p.screenshot({path:out+'/'+name+'.png'})};
 p.on('console',m=>{if(/validation|Shader Error|WGSL/i.test(m.text()))errs.push(m.text().slice(0,240))});
 await p.route('**/api/gpu/volume/**',r=>{
   if(!r.request().url().includes('cached=true')){forbidden.push(r.request().url());return r.abort()}
   return r.continue()
 });
 const ready=async(count,mode)=>p.waitForFunction(([n,m])=>windows().length===n&&windows().every(w=>{
    const f=w.tunnel.field;
    return f?.state()===m&&f.live()?.clock>=.19
 }),[count,mode]);
 const states=()=>p.evaluate(()=>windows().map(w=>{
    const t=w.tunnel,r=t.field.live();
    return {id:w.frameElement.dataset.id,step:r?.step,clock:r?.clock,mask:r?.zones,camera:t.camera(),error:r?.error}
 }));
 const checkSync=async(label)=>{
   const [a,b]=await states();
   assert.ok(await p.evaluate(()=>{const [a,b]=windows().map(w=>w.tunnel.field.live());return a.inlet.length===5&&a.inlet.every((v,i)=>v===b.inlet[i])&&a.cuts.every((v,i)=>v===b.cuts[i])}));
   assert.equal(a.error+b.error,'');
   assert.equal(a.step,b.step);assert.equal(a.clock,b.clock);
   assert.deepEqual(a.mask,b.mask);assert.ok(a.camera.position.every((v,i)=>Math.abs(v-b.camera.position[i])<1e-4),label+' '+JSON.stringify([a,b]));
   // Orbit controls convert to spherical coordinates on resize. Sub-nanometre roundoff is immaterial.
   assert.ok(a.camera.target.every((v,i)=>Math.abs(v-b.camera.target[i])<1e-9),label+' target');
   console.log(label,a.id,b.id,a.step,b.step,a.mask.join(''))
 };
 const mask=async values=>{
   for(let i=0;i<4;i++)await p.locator('[data-zone="'+i+'"]').setChecked(!!+values[i])
 };
 const focus=async view=>{await p.selectOption('#flowFocus',view);await wait(240)};
 const toggle=mode=>click('[data-render="'+mode+'"]');
 const modified='cayman-dpnz8f04',stock='cayman-qv8oi07i';
 try{
   await go('loads',modified);await p.waitForFunction(()=>windows()[0]?.tunnel.field);
   const filled=async()=>p.waitForFunction(()=>windows().length&&windows().every(w=>{
      const r=w.tunnel.field.live();return r&&r.clock*r.speed/r.length>2.6
   }),null,{timeout:20000});
   await toggle('smoke');await ready(1,'smoke');await filled();await capture('single');
   await click('#renderPause');const initial=await states();
   await mask('0000');await wait(180);assert.equal((await states())[0].step,initial[0].step);
   await click('#wholeFlow');assert.deepEqual((await states())[0].mask,[1,1,1,1]);
   await p.selectOption('#flowPair',modified);await ready(2,'smoke');
   await filled();await wait(300);await checkSync('pair');assert.deepEqual((await states()).map(r=>r.id),[stock,modified]);
   await capture('dual');await mask('0100');await focus('floor');await checkSync('floor');await capture('under');
   await click('#renderReset');await ready(2,'smoke');await filled();await click('#renderPause');
   await mask('0011');await focus('wing');await checkSync('wing');await capture('wing');
   await focus('wake');await capture('wake');
   await focus('all');await mask('1111');await capture('smoke');
   if(process.argv.includes('--sizes')){
     const previous=(await states())[0].camera;
     const r=await p.locator('#viewer iframe').first().boundingBox();
     await p.mouse.move(r.x+r.width*.45,r.y+r.height*.46);await p.mouse.down();
     await p.mouse.move(r.x+r.width*.57,r.y+r.height*.59,{steps:9});await p.mouse.up();
     await wait(930);await checkSync('drag');
     assert.notDeepEqual((await states())[0].camera,previous);
     await focus('all');
     for(const [width,height] of [[1920,1080],[1366,768],[1024,768],[820,860],[420,880],[360,780],[568,320],[1600,960]]){
       await p.setViewportSize({width,height});await wait(420);
       await checks('zones '+width);
       const spans=await p.evaluate(()=>['renderStrip','flowZones','viewer'].map(id=>{const el=$(id);return [id,el.clientWidth,el.scrollWidth,el.clientHeight]}));
       console.log('layout',width,JSON.stringify(spans));
       if(width===360||width===568||width===1366)await capture('zones-'+width);
       assert.ok(spans.every(([,w,s,h])=>w>0&&h>0&&s-w<=1));await checkSync('width '+width)
     }
   }
   await p.selectOption('#flowPair','');await ready(1,'smoke');await filled();await capture('solo-smoke');
   await toggle('off');await checks('single');
   if(process.argv.includes('--matrix')){
     const log=['reference,modified,mode,step_a,step_b,skew_ms,inlet_diff_m,camera_error,quality'];
     const rows=await p.evaluate(async()=>(await tool('engineering_cases')).items);
     const pairs=rows.filter(r=>r.flow_baseline_id);
     assert.equal(rows.length,15);assert.equal(pairs.length,8);
     assert.equal(rows.filter(r=>!r.flow_baseline_id&&!pairs.some(b=>b.flow_baseline_id===r.run_id)).length,5);
     for(const src of new Set(pairs.map(r=>r.flow_baseline_id))){
       await go('loads',src);
       await p.waitForFunction(()=>windows()[0]?.tunnel.field);
       await toggle('smoke');
       await ready(1,'smoke');
       await click('#renderPause');
       const base=await p.evaluate(()=>[active,ref,JSON.stringify(draft)]);
       for(const pair of pairs.filter(r=>r.flow_baseline_id===src)){
         await p.selectOption('#flowPair',pair.run_id);
         await p.waitForFunction(id=>windows().length===2&&windows()[1].frameElement.dataset.id===id&&windows().every(w=>w.tunnel.field.live()?.step>0),pair.run_id);
         {
           const mode='smoke';
           if(await p.inputValue('#gpuField')!==mode)await toggle(mode);
           await p.waitForFunction(m=>windows().length===2&&windows().every(w=>w.tunnel.field.state()===m&&w.tunnel.field.live()?.clock>=.135),mode);
           if(await p.textContent('#renderPause')==='继续')await click('#renderPause');
           await wait(350);await checkSync('playing '+mode);await click('#renderPause');
           const [a,b]=await states();
           assert.deepEqual([a.id,b.id],[src,pair.run_id]);
           const err=Math.max(...['position','target'].flatMap(k=>a.camera[k].map((v,i)=>Math.abs(v-b.camera[k][i]))));
           log.push([a.id,b.id,mode,a.step,b.step,Math.abs(a.clock-b.clock)*1000,0,err,pair.warning?'warning':''].join(','));
           await mask('1000');await focus('nose');await checkSync('nose');
           if(pair===pairs[0]&&mode==='smoke')await capture('nose');
           await mask('1111');await focus('all');
           assert.equal((await states())[0].step,a.step)
         }
       }
       assert.deepEqual(await p.evaluate(()=>[active,ref,JSON.stringify(draft)]),base);
       await toggle('off');await p.waitForFunction(id=>windows().length===1&&windows()[0].frameElement.dataset.id===id,src)
     }
     assert.equal(log.length,9);
     fs.writeFileSync('docs/v2/smoke-pairs.csv',log.join('\n')+'\n')
   }
   assert.deepEqual(forbidden,[]);assert.deepEqual(errs,[])
 }catch(e){
   await capture('error');
   console.log(await p.evaluate(()=>[document.querySelector('#gpuReadout')?.textContent,document.querySelector('#flowPair')?.innerHTML,document.querySelector('#renderLive')?.textContent]));
   console.log(await states(),errs,forbidden);throw e
 }
};
