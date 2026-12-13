const {chromium}=require('../viewer/node_modules/playwright-core'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-webgl']});
 const out='work/performance-ui/';fs.mkdirSync(out,{recursive:true});
 const page=await browser.newPage({viewport:{width:1440,height:930},colorScheme:'dark'});
 const errors=[],posts=[];
 page.setDefaultTimeout(22000);
 page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
 page.on('response',async r=>{if(r.status()>=400)console.log(r.status(),r.url(),(await r.text()).slice(0,220))});
 await page.route('**/api/tool/**',r=>{
   const name=r.request().url().split('/').at(-1);
   if(name==='performance_submit'){posts.push(r.request().postDataJSON());return r.fulfill({status:422,json:{error:'mock stop'}})}
   if(/submit|vehicle_solve|configuration_apply|control|job_retry|kit_save/.test(name)){errors.push(name);return r.abort()}
   return r.continue()
 });
 const wait=s=>page.waitForSelector(s),click=s=>page.locator(s).first().click(),shot=async name=>{await page.waitForTimeout(400);await page.screenshot({path:out+name+'.png'})};
 const url='http://127.0.0.1:18762/?tab=performance&run=';
 const ready=()=>wait('#pfCSV:not(:disabled)');
 const seek=async v=>{await page.fill('#pfAt',String(v));await page.locator('#pfAt').press('Tab');await ready()};
 try{
    await page.goto(url+'cayman-qv8oi07i');await ready();
    await seek(100);assert.match(await page.innerText('.pfRead'),/292.25/);
    assert.match(await page.innerText('.pfSummary'),/系数插值/);await shot('passive');
    await page.selectOption('#pfFusion','no');await ready();assert.match(await page.innerText('.pfSummary'),/缺少/);
    await seek(120);await click('#pfInspect');await page.waitForFunction(()=>speedUI.scene()?.ids.at(-1)==='flow-59c27db0ffc641');
    await click('#pfShow');await click('#pfPlan');await wait('#modal[open]');assert.match(await page.innerText('#contents'),/复用 5/);await click('#exit');
    await page.goto(url+'flow-gr86-001');await ready();await page.selectOption('#pfKit','flow-36db9e0dc36e4e');await ready();
    assert.match(await page.innerText('.pfRead'),/272.09/);await shot('comparison');await click('#pfExpand');await shot('expanded');
    assert.ok(await page.locator('#speeds').evaluate(e=>e.clientHeight>500));await click('#pfExpand');
    const download=page.waitForEvent('download');await click('#pfCSV');const dl=await download;
    assert.match(fs.readFileSync(await dl.path(),'utf8'),/平方估算/);
    await page.selectOption('#pfMode','active');await page.selectOption('#pfAgainst','off');await ready();
    await click('#pfShow');await page.fill('#pfSpeeds','0,72');await click('#pfPlan');await wait('#pfCommit');
    assert.match(await page.innerText('#contents'),/合计 4/);await shot('plan');await click('#pfCommit');
    await page.waitForFunction(()=>document.querySelector('#contents').textContent.includes('mock stop'));await click('#exit');
    assert.equal(posts[0].parts.rear_wing.span_mm,1400);assert.equal(posts[0].ref_state,'off');
    await page.selectOption('#pfMode','proof-bbca08ee16fa52');await ready();assert.match(await page.innerText('.pfRead'),/59.26/);
    assert.ok(!await page.isVisible('#pfPlan'));await shot('evidence');
    await click('#pfInspect');await wait('#contents canvas');await click('#exit');
    await page.selectOption('#pfMode','road');await ready();
    for(const width of [1120,840,520,390,320]){
      await page.setViewportSize({width,height:width>800?820:800});await page.waitForTimeout(200);
      const over=await page.evaluate(()=>['#speeds','.pfPage','.pfRead','.pfCharts','.pfBar'].filter(s=>[...document.querySelectorAll(s)].some(e=>e.scrollWidth>e.clientWidth+3)));
      assert.deepEqual(over,[]);if(width===390)await shot('mobile')
    }
    await page.setViewportSize({width:1440,height:930});
    await click('[data-tab=parts]');await click('#deviceOpen');await click('#deviceMulti:not(:disabled)');await ready();
    assert.equal(await page.inputValue('#pfMode'),'active');await click('.pfBar button');await wait('.perfOpen');await click('.perfOpen');await ready();
    assert.equal(posts.length,1);assert.deepEqual(errors,[]);console.log('PASS passive, joint preflight, mock submission, evidence, pressure, responsive, CSV')
 }catch(e){console.log((await page.innerText('body')).slice(-600));await shot('failure');throw e}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
