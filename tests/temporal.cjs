const assert=require('node:assert/strict'),fs=require('node:fs');
module.exports=async({p,go,click,wait,checks,errs,forbidden})=>{
 const out='work/temporal';fs.mkdirSync(out,{recursive:true});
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
 const started=async(n,source,step=1)=>p.waitForFunction(([n,source,step])=>windows().length===n&&windows().every(w=>{
     const f=w.tunnel?.field,r=f?.live();return r?.running&&r.source===source&&r.step>=step&&!r.error
 }),[n,source,step],{timeout:30000});
 const select=source=>p.selectOption('#flowSource',source);
 const seek=async step=>{
   await p.locator('#replayScrub').evaluate((el,step)=>{el.value=step;el.dispatchEvent(new Event('input',{bubbles:true}))},step);
   await p.waitForFunction(n=>windows().every(w=>w.tunnel.field.live().step===n),step)
 };
 try{
   await go('loads',modified);await p.waitForFunction(()=>windows()[0]?.tunnel.field);
   if(process.argv.includes('--matrix')){
     const lines=['reference,variant,source,mode,step_a,step_b,skew_ms,camera_delta'];
     const rows=await p.evaluate(async()=>(await tool('engineering_cases')).items);
     const pairs=rows.filter(r=>r.flow_baseline_id);
     assert.equal(pairs.length,8);
     for(const src of new Set(pairs.map(r=>r.flow_baseline_id))){
       await go('loads',src);await p.waitForFunction(()=>windows()[0]?.tunnel.field);
       const initial=await p.evaluate(()=>[active,ref,JSON.stringify(draft)]);
       await toggle('smoke');await started(1,'gpu');
       for(const pair of pairs.filter(q=>q.flow_baseline_id===src)){
         await p.selectOption('#flowPair',pair.run_id);
         await p.waitForFunction(id=>windows().length===2&&windows()[1].frameElement.dataset.id===id&&windows().every(w=>w.tunnel.field.live()?.step>0),pair.run_id,{timeout:35000});
         for(const source of ['gpu','replay']){
            await select(source);
            {
               const mode='smoke';
               if(await p.inputValue('#gpuField')!==mode)await toggle(mode);
               await started(2,source,source==='gpu'?46:18);
               if(source==='replay')await seek(30);
               else await click('#renderPause');
               await wait(140);await checkSync(source+' '+mode);
               const [a,b]=await states();
               assert.deepEqual([a.id,b.id],[src,pair.run_id]);
               const err=Math.max(...['position','target'].flatMap(k=>a.camera[k].map((v,i)=>Math.abs(v-b.camera[k][i]))));
               lines.push([a.id,b.id,source,mode,a.step,b.step,Math.abs(a.clock-b.clock)*1000,err].join(','));
               fs.writeFileSync(out+'/pairs.csv',lines.join('\n')+'\n')
            }
         }
         assert.deepEqual(initial,await p.evaluate(()=>[active,ref,JSON.stringify(draft)]))
       }
     }
     assert.equal(lines.length,17);assert.deepEqual(forbidden,[]);assert.deepEqual(errs,[]);console.log('pairs OK');return
   }
   const saved=await p.evaluate(()=>[active,ref,JSON.stringify(draft)]);
   await toggle('smoke');await started(1,'gpu');
   await select('replay');await started(1,'replay',10);
   await p.selectOption('#flowPair',modified);await started(2,'replay',10);
   await focus('wake');await seek(42);await checkSync('replay');
   assert.deepEqual((await states()).map(r=>r.id),[stock,modified]);
   await capture('dual-replay');
   assert.equal(await p.locator('#coreToggle,#coreDetail').count(),0);
   assert.equal((await states())[0].step,42);
   await seek(0);await checkSync('initial');
   await seek(16);await checkSync('seek');await click('#renderPause');
   await started(2,'replay',72);await wait(150);await checkSync('paused');
   assert.equal(await p.innerText('#renderPause'),'重播');
   await click('#renderPause');await p.waitForFunction(()=>windows().every(w=>w.tunnel.field.live().step<50));
   await select('gpu');await started(2,'gpu',350);await click('#renderPause');
   await checkSync('gpu');await capture('dual-gpu');
   await mask('0011');await checkSync('zones');await capture('dual-detail');
   await focus('all');await click('#wholeFlow');await capture('dual-full');
   await click('#renderReset');await started(2,'gpu',70);await checkSync('restart');
   await select('replay');await started(2,'replay',24);await seek(32);await checkSync('restart-replay');
   assert.deepEqual(saved,await p.evaluate(()=>[active,ref,JSON.stringify(draft)]));
   for(const [width,height] of [[1920,1080],[1366,768],[1024,768],[820,860],[420,880],[360,780],[568,320],[1600,960]]){
      await p.setViewportSize({width,height});await wait(440);
      await checks('temporal '+width);
      const spans=await p.evaluate(()=>['renderStrip','flowZones','viewer'].map(id=>{const el=$(id);return [id,el.clientWidth,el.scrollWidth,el.clientHeight]}));
      console.log('layout',width,JSON.stringify(spans));
      if(width===360||width===568||width===1366)await capture('temporal-'+width);
      assert.ok(spans.every(([,w,s,h])=>w>0&&h>0&&s-w<=1));await checkSync('width '+width)
   }
   await select('steady');await started(2,'steady');
   await p.selectOption('#flowPair','');await started(1,'steady');
   await toggle('off');await checks('done');
   // Fresh iframes. Missing replay for B must stop both and leave GPU available.
   await go('loads',stock);await p.waitForFunction(()=>windows()[0]?.tunnel.field);
   await p.route('**/api/gpu/replay/'+modified,r=>r.fulfill({status:422,json:{detail:'模拟缓存缺失'}}));
   await toggle('smoke');await started(1,'gpu');await p.selectOption('#flowPair',modified);await started(2,'gpu');
   await select('replay');await p.waitForFunction(()=>$('gpuReadout').textContent.includes('模拟缓存缺失'));
   assert(await p.evaluate(()=>windows().every(w=>!w.tunnel.field.live()?.running)));
   await select('gpu');await started(2,'gpu',14);await checkSync('recovery');
   await toggle('off');
   assert.deepEqual(errs,[]);assert.deepEqual(forbidden,[]);
   console.log('temporal OK')
 }catch(e){
   console.error(await p.evaluate(()=>['gpuReadout','jetStatus','renderLive','sourceNotes'].map(k=>$(k)?.textContent)),errs);
   await capture('fail');throw e
 }
};
