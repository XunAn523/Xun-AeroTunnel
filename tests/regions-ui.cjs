// Browser checks on published archives only. No solver or training operations.
const {chromium}=require('../viewer/node_modules/playwright-core'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const cpu=process.argv.includes('--cpu');
 const b=await chromium.launch({channel:'msedge',headless:true,args:cpu?['--disable-webgl']:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const out='work/regions-ui/';fs.mkdirSync(out,{recursive:true});
 const p=await b.newPage({viewport:{width:1440,height:960},colorScheme:cpu?'light':'dark'}),errors=[];
 p.setDefaultTimeout(19000);p.on('pageerror',e=>{console.log(e.message);errors.push(e.message)});
 p.on('response',async r=>{if(r.status()>=400)console.log(r.status(),r.url(),(await r.text()).slice(0,180))});
 await p.route('**/api/tool/**',r=>{
    const name=r.request().url().split('/').at(-1);
    if(/submit|vehicle_solve|configuration_apply|control|job_retry|kit_save/.test(name)){errors.push(name);return r.abort()}
    return r.continue()
 });
 const goto=(tag,t)=>p.goto('http://127.0.0.1:18762/?run='+tag+'&tab='+t);
 const shot=async name=>{await p.waitForTimeout(480);await p.screenshot({path:out+(cpu?'soft-':'')+name+'.png'})};
 const wait=s=>p.waitForSelector(s),click=s=>p.locator(s).first().click(),text=s=>p.innerText(s);
 const mode=k=>click('[data-region-mode='+k+']');
 const ready=()=>wait('#rgCSV:enabled');
 try{
  await goto('flow-15d8d05b19544c','regions');await ready();
  await shot('pair');
  assert.match(await text('.rgTable'),/44\.49/);assert.match(await text('.rgSummary'),/67\.65/);
  assert.equal(await p.locator('.rgCar').count(),2);
  const slot=p.locator('.rgCar').last(),rect=await slot.boundingBox();
  console.log('renderer',await slot.getAttribute('data-backend'));
  if(cpu)assert.equal(await slot.getAttribute('data-backend'),'cpu');
  await slot.click();await wait('.rgTable .isPicked');await click('.rgLegend button');
  await p.mouse.move(rect.x+100,rect.y+100);await p.mouse.down();await p.mouse.move(rect.x+200,rect.y+95,{steps:3});await p.mouse.up();
  await click('.rgTable tbody button');await shot('focus');
  await mode('density');await p.selectOption('#rgCamera','front');await shot('local');
  await mode('separation');await p.selectOption('#rgCamera','home');await shot('separation');
  await mode('wake');await wait('.rgCut');await shot('longitudinal');
  await p.selectOption('#rgPlane','0.05');await shot('cross');
  await p.locator('.rgCut').last().hover();await wait('.rgProbe:not([hidden])');
  await click('.rgActions button:has-text("速度差")');await shot('diff');
  assert.equal(await p.locator('.rgTable tbody tr').count(),6);
  const down=p.waitForEvent('download');await click('#rgCSV');const raw=fs.readFileSync(await (await down).path(),'utf8');
  assert.equal(new Set(raw.trim().split(/\r?\n/).map(l=>l.split('","').length)).size,1);
  assert.match(raw,/reverse_m2/);assert.match(raw,/B-A/);assert.match(raw,/尾翼/);
  for(const width of [820,390,320]){
    await p.setViewportSize({width,height:800});await p.waitForTimeout(180);
    const bad=await p.evaluate(()=>['#regDialog','.rgDeck','.rgTop','.rgBar','.rgLegend'].filter(sel=>{const el=document.querySelector(sel);return el.scrollWidth>el.clientWidth+3}));
    assert.deepEqual(bad,[]);if(width===390)await shot('mobile')
  }
  await p.setViewportSize({width:1440,height:960});await p.selectOption('#rgB','cayman-l_k0qul9');await ready();
  await shot('cayman');assert.match(await text('.rgTable'),/35\.04/);
  await p.selectOption('#rgB','flow-59c27db0ffc641');await ready();assert.match(await text('.rgSummary'),/120 km/);
  assert.equal(await p.locator('.rgCar').count(),1);await click('#rgClose');
  await goto('flow-gr86-001','loads');await click('#rgOpen');await ready();
  assert.equal(await p.locator('.rgCar').count(),1);await click('#rgClose');
  assert.deepEqual(errors,[]);console.log('PASS paired and single runs, 3D, picking, wake, comparison, CSV, mobile, no submissions')
 }catch(e){console.log((await text('#regDialog')).slice(0,400));await shot('failure');throw e}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
