'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
module.exports=async({p,go,click,wait,checks,visible,errs,forbidden})=>{
 const snap=name=>p.locator('.right').screenshot({path:'work/p111213/'+name+'.png'});
 const ready=async(tag='flow-15d8d05b19544c')=>{
   await go('lines',tag);
   await p.waitForFunction(tag=>windows().at(-1)?.frameElement.dataset.id===tag,tag);
   await visible('#gpuField');
 };
 const loaded=async()=>{await visible('#motionPlot');await p.waitForFunction(()=>windows().every(w=>w.tunnel.isMoving()));await wait(180)};
 const select=(id,value)=>p.selectOption('#'+id,value);
 const input=async(id,x)=>p.evaluate(([id,x])=>{const e=$(id);e.value=x;e.dispatchEvent(new Event('input',{bubbles:true}))},[id,x]);
 const cmd=async a=>{
   const result=await p.evaluate(async a=>{await announce();return tool('view_set_lab',{...a,view_id:viewId})},a);
   assert.equal(result.status,'applied',JSON.stringify(result))
 };
 const running=()=>p.waitForFunction(()=>windows().length===2&&windows().every(w=>w.tunnel.field.live()?.clock>.04));
 const stats=()=>p.evaluate(()=>windows().map(w=>w.tunnel.field.live()));
 try{
  await p.setViewportSize({width:1920,height:1080});
  await ready();await click('#roadMotion>summary');await select('rideAction','left');await select('ridePair','flow-gr86-001');await loaded();
  await input('rideSeek',51);await select('motionMetric','aero');await checks('compare');await wait(190);
  assert.match(await p.innerText('#motionBasis'),/归档/);
  await snap('same');
  for(const k of ['load_pct','use_pct','part:front_canard','wing:rear_wing','normal_N']){
    await select('motionMetric',k);await wait(100);
    assert.ok(!(await p.innerText('#rideDock')).includes('undefined'));
    if(k==='part:front_canard')assert.match(await p.innerText('#rideDock'),/轮胎包络/);
  }
  await snap('wheels');
  const [file]=await Promise.all([p.waitForEvent('download'),click('#rideDock button:has-text("导出 CSV")')]);
  const csv=fs.readFileSync(await file.path(),'utf8');
  assert.ok(csv.includes('翼梁挠度mm')&&csv.includes('flow-gr86-001')&&csv.includes('flow-15d8d05b19544c'));
  await click('[data-motion=events]');await visible('.motionJump');await click('.motionJump');
  assert.match(await p.innerText('#rideFocus'),/车轮/);await snap('events');
  await click('[data-motion=gap]');await click('.motionJump:has-text("前风刃")');
  assert.match(await p.innerText('#rideFocus'),/最小间隙/);await snap('clearance');
  await select('rideAlign','distance');await input('rideSeek',66);
  assert.match(await p.innerText('#rideTime'),/m/);
  await select('ridePair','cayman-dpnz8f04');await loaded();
  await p.waitForFunction(()=>windows()[0]?.frameElement.dataset.id==='cayman-dpnz8f04');
  await input('rideSeek',51);await wait(250);await snap('cross');
  assert.match(await p.innerText('#motionBasis'),/仅并列/);
  assert.ok(!(await p.innerText('#rideValues')).includes('Δ'));
  assert.match(await p.innerText('#rideSeekCaption'),/距离/);
  await click('#rideEnd');await p.waitForFunction(()=>windows().length===1);
  await ready('flow-aaa428fa0ea146');
  await cmd({mode:'dynamics',scenario:'bump',paused:true,at_s:1.285});
  await loaded();assert.match(await p.innerText('#rideSource'),/6400/);
  await click('[data-motion=events]');assert.equal(await p.locator('.motionJump').count(),4);
  await click('.motionJump');await snap('subframe');
  await cmd({mode:'off'});await ready('flow-fdbd36d0108349');
  await cmd({mode:'dynamics',scenario:'brake',reference:'flow-65c52107ce084c',paused:true,at_s:2.4});await loaded();
  assert.match(await p.innerText('#motionBasis'),/插值/);
  await click('[data-motion=basis]');await snap('basis');
  await p.selectOption('#gpuField','smoke');await running();await select('jetRate','2');
  await running();
  const a=await stats();const t=await p.evaluate(()=>performance.now());await wait(process.argv.includes('--perf')?10000:1300);
  const b=await stats(),end=await p.evaluate(()=>performance.now());
  const skew=Math.abs(b[0].clock-b[1].clock),drift=Math.abs((b[1].clock-a[1].clock)*10000/(end-t)-1);
  console.log('time',JSON.stringify({skew,drift,b}));
  assert.ok(skew<.00084);
  if(process.argv.includes('--perf')){
    assert.ok(drift<.01);
    fs.writeFileSync('docs/v2/gpu-p11-dual.json',JSON.stringify({viewport:[1920,1080],elapsed_ms:end-t,alignment:'time',mode:'smoke',rate:2,skew_s:skew,drift,views:b},null,2))
  }
  await click('#jetPause');
  const prior=(await stats())[0].step;
  await wait(180);assert.equal((await stats())[1].step,prior);
  await click('#flowPrev');await wait(140);assert.equal((await stats())[0].step,prior-1);
  await click('#flowNext');await wait(130);assert.equal((await stats())[1].step,prior);
  await select('flowSync','length');await click('#jetReset');await running();
  const c=await stats();
  assert.ok(Math.abs(c[0].clock*c[0].speed/c[0].length-c[1].clock*c[1].speed/c[1].length)<1.e-6);
  await click('#jetMetrics>summary');await wait(950);await snap('dual-flow');
  await cmd({mode:'off'});await ready('flow-15d8d05b19544c');
  await cmd({mode:'dynamics',scenario:'left',contact:'envelope',paused:true,at_s:1.315});await loaded();
  for(const width of [1600,1280,1024,420]){
    await p.setViewportSize({width,height:920});await wait(250);
    await checks('P13 '+width);
    assert.ok(await p.evaluate(()=>!$('rideDock').clientWidth||$('rideDock').scrollWidth<=$('rideDock').clientWidth+1));
  }
  await cmd({mode:'off'});assert.deepEqual(errs,[]);assert.deepEqual(forbidden,[]);
  console.log('PASS real event seek, CPU/GPU, dual compare, interpolation, length clock, live MCP')
 }catch(e){console.log(await p.evaluate(()=>['rideSource','rideWarnings','gpuReadout','jetStatus'].map(k=>$(k)?.textContent)));await snap('error');throw e}
}
