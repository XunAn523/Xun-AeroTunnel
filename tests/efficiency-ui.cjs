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
  let reads=0;
  p.on('request',r=>{if(r.url().includes('/api/region-field/'))reads++});
  await goto('flow-15d8d05b19544c','efficiency');await ready();await wait('.efPoint');
  await shot('efficiency');
  assert.match(await text('.efRead'),/2\.99/);assert.match(await text('.rgSummary'),/202\.58/);
  assert.equal(await p.locator('.efPoint').count(),await p.locator('.efTable tbody tr').count());
  await click('.efPoint[aria-label^="尾翼"]');await shot('wing-cost');
  assert.match(await text('.efRead'),/137\.17/);assert.match(await text('.efRead'),/44\.49/);
  await mode('balance');await shot('axle-wing');
  assert.match(await text('.efAxles'),/-48\.80/);assert.match(await text('.efAxles'),/185\.97/);
  assert.match(await text('.efRead'),/2\.83%/);await click('.rgLegend button');
  await shot('balance');assert.equal(reads,0);await mode('loads3d');await ready();await shot('down');
  assert.equal(await p.locator('.rgCar:visible').count(),2);
  const canv=p.locator('.rgCar').last(), frame=()=>canv.evaluate(c=>c.toDataURL().length);
  const n=await frame();assert.ok(n>10000);
  await p.selectOption('#efLocal','density');await shot('local-down');assert.notEqual(n,await frame());
  await p.selectOption('#efMetric','viscous_down_N');await shot('viscous');
  await p.selectOption('#efMetric','front_down_N');await p.selectOption('#rgCamera','base');await shot('front');
  await canv.click();await wait('tr.isPicked');await click('.rgLegend button');
  await p.selectOption('#rgA','flow-36db9e0dc36e4e');await ready();await mode('balance');await shot('balance-pp');
  assert.match(await text('.efRead'),/8\.68 pp/);assert.match(await text('.rgInsight'),/方向相反/);
  await p.selectOption('#efOrder','balance_effect_pp');await click('[data-zone=front_canard] button');
  await mode('efficiency');await click('[data-zone=floor] button');
  const down=p.waitForEvent('download');await click('#rgCSV');const raw=fs.readFileSync(await (await down).path(),'utf8');
  assert.equal(new Set(raw.trim().split(/\r?\n/).map(l=>l.split('","').length)).size,1);
  for(const k of ['incremental_efficiency','balance_effect_pp','front_down_N','rear_down_N','height_transfer_N','vehicle'])assert(raw.includes(k));
  for(const width of [820,390,320]){
    await p.setViewportSize({width,height:800});
    for(const k of ['loads3d','balance','efficiency']){
      await mode(k);await p.waitForTimeout(220);
      const bad=await p.evaluate(()=>['#regDialog','.rgDeck','.rgTop','.rgBar','.rgLegend','.efChart'].filter(sel=>{const el=document.querySelector(sel);return el.scrollWidth>el.clientWidth+3}));
      assert.deepEqual(bad,[]);if(width===390)await shot('small-'+k)
    }
  }
  await p.setViewportSize({width:1440,height:960});await p.selectOption('#rgB','cayman-l_k0qul9');await ready();
  assert.match(await text('.rgSummary'),/191\.10/);await shot('cayman-cost');
  await p.selectOption('#rgA','cayman-dpnz8f04');await ready();
  assert.match(await text('.efRead'),/增载减阻/);assert.match(await text('.rgInsight'),/方向相反/);
  await mode('balance');await shot('cayman-axles');
  await p.selectOption('#rgA','');await ready();assert.equal(await p.locator('.rgCar').count(),1);
  await mode('efficiency');await shot('single-cost');await mode('loads3d');await ready();await shot('single-load');
  await mode('wake');await wait('.rgCut');await mode('region');await wait('.rgCar');await click('#rgClose');
  if(!cpu){
     const match='**/api/region-field/**';
     await p.route(match,r=>r.fulfill({status:503,body:'mock storage outage'}));
     await goto('flow-gr86-001','loads3d');await wait('.rgStatus button');
     await mode('efficiency');await wait('.efPoint');await ready();
     await mode('balance');await wait('.efBars');
     await p.unroute(match);await mode('loads3d');await click('.rgStatus button');await wait('.rgCar:visible');await ready();
     await click('#rgClose');console.log('PASS simulated outage and field retry')
  }
  assert.deepEqual(errors,[]);console.log('PASS',cpu?'CPU':'WebGL','efficiency, balance, linked surfaces, selection, single, CSV, responsive, no submissions')
 }catch(e){console.log((await text('#regDialog')).slice(0,400));await shot('failure');throw e}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
