// Local UI regression on existing records only. Abort any attempt to enqueue.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const out='work/p789',forbidden=[],errors=[];
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
   const page=await browser.newPage({viewport:{width:1440,height:920},acceptDownloads:true});
   page.setDefaultTimeout(20000);
   page.on('pageerror',e=>{errors.push(e.message);console.log('ERROR',e.message)});
   page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
   await page.route('**/api/tool/**',r=>{
     const k=r.request().url().split('/').at(-1);
     if(/submit|vehicle_solve|vehicle_batch|configuration_apply|training_control|study_control|job_retry|assembly_preview|vehicle_import/.test(k)){
        forbidden.push(k);return r.abort()
     }
     return r.continue()
   });
   const origin=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
   await page.goto(origin,{waitUntil:'domcontentloaded'});
   const click=s=>page.locator(s).first().click();
   const tab=t=>click('[data-tab="'+t+'"]');
   const shot=async name=>page.screenshot({path:out+'/'+name+'.png'});
   await page.waitForFunction(()=>!!document.querySelector('#viewer iframe')?.contentWindow?.tunnel);
   await click('#compareCars');
   await page.waitForSelector('.flGraph circle');
   console.log(await page.locator('.flSpeeds').innerText());
   const counts=await page.evaluate(()=>({points:document.querySelectorAll('.flGraph circle').length,series:document.querySelectorAll('.flOptions section').length}));
   assert.ok(counts.points>=7&&counts.series>=2);
   await shot('fleet');
   await click('.flBar button:text-is("缺项预检")');await page.waitForSelector('#modal[open]');
   assert.match(await page.locator('#contents').innerText(),/没有提交计算/);await click('#exit');
   await click('circle[aria-label*="GR86"][aria-label*="90 km/h"]');
   await page.waitForFunction(()=>document.querySelector('#viewer iframe')?.dataset.id==='flow-f825474d4bf846'&&!!windows()[0]?.tunnel);
   assert.equal(await page.locator('#vehicle').inputValue(),'gr86-zn8');
   await click('#flDetail button');assert.match(await page.locator('#contents').innerText(),/road-speed-v1/);await click('#exit');
   await click('.flOptions button:text-is("全选")');
   await page.waitForFunction(()=>document.querySelectorAll('.flGraph circle').length>=15);
   await click('.flBar button:text-is("覆盖")');
   await shot('coverage');
   assert.ok(await page.locator('.flBody button:disabled').count()>=1);
   await click('.flBar button:text-is("数据")');
   await page.selectOption('[aria-label="数据口径"]','delta');
   await click('.flBody tr:has-text("GR86"):has-text("尾翼") button.flNumber');
   await page.waitForFunction(()=>windows().length===2&&windows().every(w=>!!w.tunnel));
   assert.ok((await page.locator('#viewer iframe').first().getAttribute('title')).startsWith('A · '));
   assert.ok((await page.locator('#viewer iframe').last().getAttribute('title')).startsWith('B · '));
   await shot('loads');
   const reference=page.locator('.flOptions section').nth(1).locator('select');
   const pick=await reference.locator('option').nth(1).getAttribute('value');
   await reference.selectOption(pick);
   await page.waitForFunction(p=>document.querySelectorAll('.flOptions section select')[1].value===p,pick);
   for(const name of ['CSV','报告']){
      const [download]=await Promise.all([page.waitForEvent('download'),click('.flBar button:text-is("'+name+'")')]);
      const text=fs.readFileSync(await download.path(),'utf8');
      assert.match(text,/flow-f825474d4bf846/);assert.match(text,/缺少算例/);
   }
   await page.setViewportSize({width:1030,height:760});await tab('fleetLab');await shot('compact');
   await page.setViewportSize({width:1440,height:920});await tab('parts');
   await click('#fitTransfer');await page.waitForSelector('.fitTransferDialog button:not([disabled])');
   await page.selectOption('[aria-label="来源装配"]','cayman-l_k0qul9');
   await page.selectOption('[aria-label="目标车型"]','gr86-zn8');
   await click('.fitTransferDialog button:text-is("检查安装位置")');
   await page.waitForFunction(()=>document.querySelector('.fitTransferDialog .black')?.disabled===false,null,{timeout:90000});
   await shot('transfer');await click('.fitTransferDialog .black');
   await page.waitForFunction(()=>active==='flow-gr86-001'&&tab==='parts'&&draft.rear_wing&&draft.front_canard&&windows().at(-1)?.liveAssembly);
   await shot('draft');
   await click('.carSpec');await shot('calibration');await click('#exit');
   await click('#importCar');await shot('wizard');await click('#exit');
   assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[]);
   console.log('PASS multi-vehicle, matrix, existing speed scene, deltas, split, exports, refit, draft. No submits.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
