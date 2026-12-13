// Browser regression against the local V2 workbench. No job, design or conversation is written.
// The configuration endpoint is intercepted to verify the outgoing payload before submission.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const output='work/multi/assembly-ui';
fs.mkdirSync(output,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await browser.newPage({viewport:{width:1440,height:904}});
 const errors=[],payloads=[];
 p.on('pageerror',e=>{errors.push(e.message);console.error(e.stack)});
 p.setDefaultTimeout(8000);
 await p.route('**/api/tool/configuration_apply',async route=>{
    payloads.push(route.request().postDataJSON());
    await route.fulfill({status:422,json:{error:'Test stopped before submission'}})
 });
 const click=s=>p.locator(s).first().click();
 const wait=s=>p.waitForSelector(s);
 const tab=name=>click('[data-tab="'+name+'"]');
 const h=s=>p.locator(s).evaluate(el=>el.offsetHeight);
 const control=k=>'[data-add="'+k+'"]';
 const pick=k=>click('[data-edit="'+k+'"]');
 const snap=async name=>{await p.mouse.move(90,350);await p.waitForTimeout(200);await p.screenshot({path:output+'/'+name+'.png'})};
 const ready=async()=>{await p.waitForFunction(()=>windows().length===1&&!!result);await p.waitForTimeout(400)};
 async function drag(delta){
   const box=await p.locator('#dockGrip').boundingBox();
   const x=box.x+box.width/2,y=box.y+box.height/2;
   await p.mouse.move(x,y);await p.mouse.down();await p.mouse.move(x,y-delta,{steps:9});await p.mouse.up();
   await p.waitForTimeout(150)
 }
 async function submit(id){
   // Multi-part geometry checks can outlast the normal UI timeout, especially on a cold cache.
   await p.locator(id).click({timeout:60000});await wait('#modal[open]');assert.match(await p.innerText('#contents'),/Test stopped/);
   await click('#exit');return payloads.at(-1)
 }
 try{
   const origin=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
   const GR=new URL('/?run=flow-15d8d05b19544c&reference=flow-36db9e0dc36e4e',origin).href;
   await p.goto(GR);await ready();
   const scene=await p.locator('#viewer iframe').elementHandle();
   const loads=await h('#loads');
   await drag(56);assert.equal(await h('#loads'),loads+56);
   await tab('parts');await wait('#fit-span_mm');
   const first=await h('#parts'),view=await h('#viewer');
   assert.equal(await p.locator('.partSwitch[aria-checked="true"]').count(),2);
   await snap('gr86');await drag(88);
   assert.equal(await h('#parts'),first+88);assert.equal(await h('#viewer'),view-88);
   assert.ok(await scene.evaluate(e=>e.isConnected));
   await click('#toggleResults');assert.equal(await h('#parts'),0);
   await click('#toggleResults');assert.equal(await h('#parts'),first+88);
   await tab('loads');assert.equal(await h('#loads'),loads+56);
   await p.reload();await ready();assert.equal(await h('#loads'),loads+56);
   await tab('parts');assert.equal(await h('#parts'),first+88);
   await p.locator('#dockGrip').press('ArrowDown');assert.equal(await h('#parts'),first+72);
   await p.locator('#dockGrip').dblclick();assert.equal(await h('#parts'),first);
   console.log('Saved panel heights, fold, keyboard and reset passed',loads,first);
   const shape=()=>p.locator('.partSketch svg').innerHTML();
   const old=await shape();
   await p.fill('#fit-geometric_angle_deg','8.5');
   assert.equal(await p.inputValue('[data-slider=geometric_angle_deg]'),'8.5');
   assert.notEqual(old,await shape());
   await p.locator('[data-slider=geometric_angle_deg]').press('ArrowRight');
   assert.equal(await p.inputValue('#fit-geometric_angle_deg'),'8.6');
   await click('[data-field=endplates] button:last-child');await p.fill('#fit-span_mm','1900');
   assert.ok(await p.isDisabled('#fitPreview'));assert.ok(await p.isDisabled('#fitRun'));
   await p.fill('#fit-span_mm','1450');
   await click(control('rear_diffuser'));await wait('#fit-fins');await p.fill('#fit-fins','3');
   await snap('diffuser');
   await pick('front_canard');assert.equal(await p.inputValue('#fit-position_x_mm'),'0');
   await p.fill('#fit-position_x_mm','15');await click('[data-field=side] button:nth-child(2)');
   await p.fill('#fit-count','2');await snap('canard');
   await click(control('front_canard'));assert.ok(await p.isDisabled('#fit-count'));
   await click(control('front_canard'));assert.equal(await p.inputValue('#fit-count'),'2');
   await click(control('rear_diffuser'));await pick('rear_wing');
   assert.equal(await p.inputValue('#fit-span_mm'),'1450');
   const d=await submit('#fitPreview');
   assert.equal(d.vehicle_id,'gr86-zn8');assert.ok(d.preview);
   assert.equal(d.parts.rear_wing.geometric_angle_deg,8.6);
   assert.equal(d.parts.rear_wing.endplates,true);assert.equal(d.parts.front_canard.position_x_mm,-1876);
   assert.equal(d.parts.front_canard.side,'left');assert.equal(d.parts.rear_diffuser.fins,3);
   assert.deepEqual(d.disabled,['rear_diffuser']);
   await click('.resetPart');assert.equal(await p.inputValue('#fit-span_mm'),'1400');
   await pick('rear_diffuser');await click('.removePart');assert.equal(await p.locator('[data-part=rear_diffuser]').count(),0);
   await p.selectOption('#fitRef','flow-gr86-001');const final=await submit('#fitRun');
   assert.equal(final.preview,false);assert.equal(final.reference,'flow-gr86-001');
   assert.equal(Object.keys(final.parts).length,2);
   console.log('GR86 parameter editing, enable/disable, validation and preview/solve payload passed');
   await p.goto(new URL('/?tab=parts',origin).href);await ready();await wait('#parts.assemblyEditor');
   await snap('stock');await click(control('front_canard'));
   assert.equal(await p.inputValue('#fit-position_x_mm'),'-1891');
   await click(control('rear_wing'));await click(control('rear_diffuser'));
   const c=await submit('#fitPreview');assert.equal(c.vehicle_id,'cayman-987-2');
   assert.equal(c.parts.front_canard.position_x_mm,-1891);
   assert.equal(c.parts.rear_wing.geometric_angle_deg,6);
   await pick('front_canard');
   for(const w of [1920,1440,1366,1280,1024,980,780,390,360]){
     await p.setViewportSize({width:w,height:w>1100?900:820});await p.waitForTimeout(130);
     const overflow=await p.evaluate(()=>['#parts','.kitList','.kitBody','.fitEditor','.fitGrid','.kitFooter','.fitTitle','.kitActions','.fieldTop'].filter(s=>{
       return [...document.querySelectorAll(s)].some(el=>el.scrollWidth>el.clientWidth+1)
     }));
     assert.deepEqual(overflow,[],'horizontal overflow '+w+' '+overflow.join(','));
     if(w===390||w===1440)await snap('cayman-'+w);
   }
   assert.deepEqual(errors,[]);
   console.log('PASS Cayman coordinates, combinations and responsive controls')
 }catch(err){await snap('failed');throw err}finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
