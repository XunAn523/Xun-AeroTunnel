const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const page=await browser.newPage({viewport:{width:1512,height:982}});
 const errors=[];
 page.on('pageerror',e=>{errors.push(e.message);console.error(e.message.slice(0,220))});
 page.on('response',r=>{if(r.status()>=400)console.log(r.status(),r.url().slice(0,145))});
 const snap=async n=>page.screenshot({path:'work/multi/'+n+'.png'});
 const ready=async()=>{await page.waitForFunction(()=>!saving&&windows().length===1);await page.waitForTimeout(700)};
 const preview=async()=>{await page.click('#fitPreview');await page.waitForFunction(()=>active.startsWith('asm-')&&!saving);await ready()};
 const stock=async()=>{await page.click('#originalView');await page.waitForFunction(()=>active==='flow-gr86-001'&&mode==='cp');await ready()};
 try{
  await page.goto(process.env.XA_TEST_URL||'http://127.0.0.1:18762/');
  await page.waitForSelector('#vehicle option[value="gr86-zn8"]',{state:'attached'});
  await page.selectOption('#vehicle','gr86-zn8');await page.waitForFunction(()=>active==='flow-gr86-001');await ready();
  await page.click('[data-tab=parts]');
  assert.equal(await page.inputValue('#fitRef'),'flow-gr86-001');
  for(const p of ['rear_wing','rear_diffuser','front_canard'])await page.click('[data-add='+p+']');
  await preview();await snap('fit-ui');
  const combo=await page.evaluate(()=>[active,mode,Object.keys(current.active).length]);
  console.log('combo',combo);assert.equal(combo[1],'mesh');assert.equal(combo[2],3);
  await stock();await page.click('#fittedView');await page.waitForFunction(()=>active.startsWith('asm-')&&!saving);await ready();
  assert.equal(await page.evaluate(()=>active),combo[0]);
  for(const p of ['rear_diffuser','front_canard'])await page.locator('[data-part='+p+'] button').first().click();
  await preview();await page.waitForFunction(()=>Object.keys(current.active).length===1);
  console.log('wing',await page.evaluate(()=>[active,mode,current.disabled]));
  assert.deepEqual(await page.evaluate(()=>Object.keys(current.active)),['rear_wing']);
  await snap('wing-preview');
  if(process.argv[2]==='cached'){
   assert.ok(await page.evaluate(()=>runs.some(r=>r.assembly_id===active)));
   await page.click('#fitRun');
   await page.waitForFunction(()=>active.startsWith('flow-')&&comparison&&mode==='cp'&&!saving);
   await ready();
   console.log('solved',await page.evaluate(()=>[active,ref,comparison.delta]));
   assert.equal(await page.evaluate(()=>ref),'flow-gr86-001');
   await page.click('#dual');await page.waitForFunction(()=>windows().length===2);await page.waitForTimeout(1400);
   await snap('wing-results');
   await page.click('#conclusion');await page.waitForSelector('dialog[open]');await snap('wing-conclusion');
   await page.click('#exit');await page.click('#dual');
   await page.click('[data-tab=parts]');assert.equal(await page.locator('.partRow.inactive').count(),2);
   const solved=await page.evaluate(()=>active);
   await stock();await page.click('#fittedView');
   await page.waitForFunction(id=>active===id&&mode==='cp'&&comparison,solved);
   await ready();
   const forward=await page.evaluate(()=>comparison.delta);
   await stock();await page.click('[data-tab=parts]');
   await page.selectOption('#fitRef',solved);
   assert.equal(await page.evaluate(()=>ref),'flow-gr86-001');
   assert.equal(await page.locator('#fitRef option[value^=cayman-]').count(),0);
   await page.click('#fitRun');
   await page.waitForFunction(id=>active==='flow-gr86-001'&&ref===id&&comparison&&!saving,solved);
   const reverse=await page.evaluate(()=>comparison.delta);
   for(const k of Object.keys(forward))assert.ok(Math.abs(forward[k]+reverse[k])<1e-6);
   console.log('reverse',reverse.down_N,reverse.drag_N);
   await page.goto(new URL('/?run='+solved+'&split=1',page.url()).href);
   await page.waitForFunction(id=>active===id&&ref==='flow-gr86-001'&&windows().length===2&&comparison,solved);
   await page.waitForTimeout(1400);await snap('wing-direct');
   assert.ok((await page.innerText('#chat')).includes('对比结论'));
  }
  await page.selectOption('#vehicle','cayman-987-2');await page.waitForFunction(()=>active===BASE&&mode==='cp');await ready();
  await page.click('[data-tab=parts]');assert.equal(await page.locator('.partRow').count(),0);
  await page.click('[data-add=rear_wing]');await preview();
  console.log('Cayman',await page.evaluate(()=>[active,stockTag(),current.vehicle_id]));
  assert.equal(await page.evaluate(()=>stockTag()===BASE),true);
  assert.deepEqual(errors,[]);
 }catch(e){await snap('fit-error').catch(()=>{});throw e}
 finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
