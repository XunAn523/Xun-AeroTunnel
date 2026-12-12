// UI-only test, forbid queue writes. Run against the local V2 service.
const {chromium}=require('../viewer/node_modules/playwright-core'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-webgl']});
 const out='work/active-ui/';fs.mkdirSync(out,{recursive:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:920},colorScheme:'dark'});
  const errors=[],posts=[];
  page.setDefaultTimeout(16000);
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  page.on('response',r=>{if(r.status()>=400)console.log(r.status(),r.url())});
  await page.route('**/api/tool/**',r=>{
    let name=r.request().url().split('/').at(-1);
    if(name==='device_submit'){posts.push(r.request().postDataJSON());return r.fulfill({status:422,json:{error:'test stop'}})}
    if(/submit|vehicle_solve|configuration_apply|study_control|training_control|study_submit|job_retry|kit_save/.test(name)){errors.push(name);return r.abort()}
    return r.continue()
  });
  const wait=s=>page.waitForSelector(s),click=s=>page.locator(s).first().click(),shot=async n=>{await page.waitForTimeout(320);await page.screenshot({path:out+n+'.png'})};
  for(const [vehicle,id] of [['cayman-987-2','cayman-qv8oi07i'],['gr86-zn8','flow-gr86-001']]){
    await page.goto('http://127.0.0.1:18762/?run='+id);
    await page.waitForFunction(()=>!!windows()[0]?.tunnel);
    await click('[data-tab=parts]');await click('#deviceOpen');
    await wait('#deviceSubmit:not(:disabled)');
    await page.waitForFunction(()=>liveEdit?.parts.custom_stl?.geometry?.length>100);
    await click('.devHead button:text-is("车底视角")');
    await shot(vehicle);
    await click('.devEvidence button:has-text("净空")');await wait('#contents canvas');
    assert.match(await page.innerText('#contents'),/2009 个探点/);
    await shot('clearance');await click('#exit');
    if(vehicle==='gr86-zn8'&&await page.locator('.devEvidence button:has-text("联动验证")').count()){
       await click('.devEvidence button:has-text("联动验证")');await wait('#contents canvas');
       assert.match(await page.innerText('#contents'),/59.258/);
       await shot('validated-pair');
       await click('#contents button:has-text("B 停机")');
       await page.waitForFunction(()=>document.querySelector('#modalTitle').textContent.includes('B 停机'));
       await click('#exit')
    }
    await page.fill('#dev-gap_mm','135');await page.waitForFunction(()=>document.querySelector('.devFooter').textContent.includes('不足'));
    assert.ok(await page.isDisabled('#deviceSubmit'));
    await page.fill('#dev-gap_mm','48');await page.selectOption('#deviceState','extract');
    await wait('#deviceSubmit:not(:disabled)');
    await click('#deviceSubmit');await wait('#modal[open]');await click('#exit');
    assert.equal(posts.at(-1).vehicle_id,vehicle);assert.equal(posts.at(-1).params.state,'extract');assert.equal(posts.at(-1).params.gap_mm,48);
    for(const width of [1160,844,390,320]){
       await page.setViewportSize({width,height:width>850?800:760});
       await page.waitForTimeout(140);
       const over=await page.evaluate(()=>['.devBody','.devFields','.devPane','.devFooter','#parts'].filter(s=>{const e=document.querySelector(s);return e.scrollWidth>e.clientWidth+3}));
       assert.deepEqual(over,[]);if(width===390)await shot('mobile');
    }
    await page.setViewportSize({width:1440,height:920});
    await click('.devHead button');await wait('#deviceOpen');
    await click('[data-tab=jobs]');await click('.tcStability');
    await wait('#contents canvas');await shot('stability');await click('#exit')
  }
  await page.evaluate(async()=>{const t=await tool('comparison_diagnostics',{reference:'cayman-dpnz8f04',candidate:'cayman-l_k0qul9'});modal('质量诊断',reviewUI.diagnosis(t.diagnostic,true))});
  assert.match(await page.innerText('#contents'),/方向不稳定/);await shot('delta');
  await page.goto('http://127.0.0.1:18762/?run=flow-gr86-001&tab=parts&device=1&proof=proof-bbca08ee16fa52');
  await wait('#contents canvas');assert.match(await page.innerText('#contents'),/59.258/);await click('#exit');
  await wait('#deviceSubmit:not(:disabled)');await page.selectOption('#deviceState','stock');
  await wait('#deviceSubmit:not(:disabled)');await page.waitForFunction(()=>liveEdit&&!Object.keys(liveEdit.parts).length);
  await click('[data-tab=jobs]');await wait('.tcStability');assert.ok(!await page.isVisible('#parts'));
  assert.equal(posts.length,2);assert.deepEqual(errors,[]);console.log('PASS preflight, geometry, changes, mobile, mock submit, diagnostic replay and delta')
 }catch(e){for(const p of browser.contexts()[0].pages()){console.log((await p.innerText('body')).slice(-360));await p.screenshot({path:out+'failure.png'})}throw e}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
