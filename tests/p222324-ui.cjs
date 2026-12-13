// Browser regression with a hard barrier at the HTTP submit route.
const {chromium}=require('../viewer/node_modules/playwright-core'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-webgl']});
 const out='work/ride-ui/';fs.mkdirSync(out,{recursive:true});
 const page=await browser.newPage({viewport:{width:1440,height:930},colorScheme:'dark'});
 const errors=[],posts=[];
 page.setDefaultTimeout(14000);
 page.on('pageerror',e=>{errors.push(e.message);console.log(e.message)});
 page.on('response',async r=>{if(r.status()>=400)console.log(r.status(),r.url(),(await r.text()).slice(0,180))});
 await page.route('**/api/tool/**',r=>{
   const name=r.request().url().split('/').at(-1);
   if(name==='performance_submit'){posts.push(r.request().postDataJSON());return r.fulfill({status:422,json:{error:'mock stop'}})}
   if(/submit|vehicle_solve|configuration_apply|control|job_retry|kit_save/.test(name)){errors.push(name);return r.abort()}
   return r.continue()
 });
 const wait=s=>page.waitForSelector(s),click=s=>page.locator(s).first().click(),shot=async name=>{await page.waitForTimeout(280);await page.screenshot({path:out+name+'.png'})};
 const ready=async()=>{await page.waitForTimeout(310);await wait('#pfCSV:not(:disabled)')};
 const seek=async v=>{await page.fill('#pfAt',String(v));await page.locator('#pfAt').press('Tab');await ready()};
 try{
    await page.goto('http://127.0.0.1:18762/?run=flow-gr86-001&tab=ride');await ready();
    await wait('.rideStats b');
    await page.fill('#ride-height_mm','-6');await page.fill('#ride-pitch_deg','0.3');
    await page.fill('#ride-front_mm','4');await page.fill('#ride-rear_mm','7');
    await page.fill('#ride-wind','6');await page.selectOption('#rideReference','calm');await ready();
    assert.match(await page.innerText('.rideStats'),/546\.0 Pa/);await shot('fixed');
    await page.selectOption('#rideWind','crosswind_ms');await page.fill('#ride-wind','3');
    await page.selectOption('#rideMode','table');await page.fill('#rideTable','60, 0, 2\n150, 8, 12');
    await ready();await seek(108);
    assert.match(await page.innerText('.rideStats'),/5.71/);assert.match(await page.innerText('.pfHint'),/姿态预览/);
    await shot('table');
    await seek(30);assert.match(await page.innerText('.pfHint'),/范围|超过/);await seek(108);
    await click('#pfShow');await page.fill('#pfSpeeds','60,108,150');await click('#pfPlan');await wait('#pfCommit');
    assert.equal(await page.locator('.rideBudget tbody tr').count(),6);await shot('budget');
    await click('#pfCommit');await page.waitForFunction(()=>document.querySelector('#contents').textContent.includes('mock stop'));await click('#exit');
    assert.equal(posts.length,1);assert.equal(posts[0].backend,'cpu');assert.equal(posts[0].conditions.candidate.table[1].rear_mm,12);
    await page.selectOption('#rideMode','elastic');await page.fill('#ride-front_rate','60');await page.fill('#ride-rear_rate','65');
    await ready();await click('#rideReplay');await page.waitForFunction(()=>document.querySelector('#contents').textContent.includes('2.36'));
    await shot('replay');await click('#exit');
    await page.selectOption('#pfMode','active');await page.selectOption('#pfAgainst','off');await page.selectOption('#rideReference','same');await ready();
    await page.fill('#pfSpeeds','90,108');await click('#pfPlan');await wait('#pfCommit');assert.match(await page.innerText('.rideBudget'),/最多 16 轮/);await click('#exit');
    const download=page.waitForEvent('download');await click('#pfCSV');const dl=await download;
    assert.match(fs.readFileSync(await dl.path(),'utf8'),/crosswind_ms/);
    for(const width of [1024,840,620,390,320]){
      await page.setViewportSize({width,height:810});await page.waitForTimeout(125);
      const over=await page.evaluate(()=>['#speeds','.pfPage','.ridePanel','.rideFields','.rideLive'].filter(s=>[...document.querySelectorAll(s)].some(e=>e.scrollWidth>e.clientWidth+3)));
      assert.deepEqual(over,[]);if(width===390)await shot('mobile')
    }
    await page.setViewportSize({width:1440,height:930});
    await click('#rideToggle');await page.selectOption('#pfMode','road');await ready();assert.match(await page.innerText('.pfRead'),/121.01/);
    await page.goto('http://127.0.0.1:18762/?run=cayman-qv8oi07i&tab=ride');await ready();
    assert.equal(await page.inputValue('#rideMode'),'fixed');
    await page.fill('#ride-wind','-6');await ready();await shot('cayman');
    assert.deepEqual(errors,[]);console.log('PASS ride preview, sweep, roll-back boundary, replay, mobile, CSV, both cars, no submissions')
 }catch(e){console.log((await page.innerText('body')).slice(-740));await shot('failure');throw e}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
