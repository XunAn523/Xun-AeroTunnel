// Local UI regression on existing records only. Abort any attempt to enqueue.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const out='work/p101112',forbidden=[],errors=[];
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:process.argv.includes('--cpu')?['--disable-webgl']:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
   const page=await browser.newPage({viewport:{width:1440,height:920},acceptDownloads:true});
   page.setDefaultTimeout(45000);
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
   await page.goto(origin+'?tab=jobs',{waitUntil:'domcontentloaded'});
   const click=s=>page.locator(s).first().click();
   const tab=t=>click('[data-tab="'+t+'"]');
   const shot=async name=>page.screenshot({path:out+'/'+name+'.png'});
   await page.waitForFunction(()=>!!document.querySelector('#viewer iframe')?.contentWindow?.tunnel);
   await page.waitForSelector('#tcList .tcMore');
   const taskCount=await page.locator('#tcList [data-job]').count();assert.ok(taskCount>=1&&taskCount<=12);
   await page.selectOption('#tcCar','gr86-zn8');await page.fill('#tcText','尾翼');
   await click('#tcList .tcMore');await page.waitForSelector('.tcDetail button');
   await shot('center');await click('.tcDetail button:has-text("流场求解")');
   await page.waitForFunction(()=>document.getElementById('logBody')?.textContent.length>0);
   assert.ok(await page.locator('#logSelect').inputValue());
   await click('.jobHead button');await page.waitForSelector('#tcText');
   assert.equal(await page.locator('#tcText').inputValue(),'尾翼');
   console.log('Queue, filters, history, drill-down OK');
   const ack=await page.evaluate(async()=>{
     await announce();
     return tool('view_compare_pressure',{view_id:viewId,reference:'flow-gr86-001',candidate:'flow-36db9e0dc36e4e',difference:true})
   });
   assert.equal(ack.status,'applied',JSON.stringify(ack));await page.waitForSelector('#engA');
   await page.waitForFunction(()=>windows().length===2&&windows()[1].document.getElementById('scale').textContent.includes('ΔCp'));
   assert.equal(await page.evaluate(()=>vehicleOf(active).vehicle_id),'cayman-987-2');
   const pair=async (a,b)=>{
      await page.evaluate(([a,b])=>{document.querySelector('#engA').value=a;const sel=document.querySelector('#engB');sel.value=b;sel.dispatchEvent(new Event('change'))},[a,b]);
      await page.waitForFunction(()=>windows().length===2&&!document.querySelector('#engReport').disabled);
   };
   await pair('flow-gr86-001','flow-36db9e0dc36e4e');
   assert.equal(await page.locator('#vehicle').inputValue(),'gr86-zn8');
   await click('#engDiff');await page.selectOption('#engSpan','0.05');
   await page.waitForFunction(()=>windows()[1].document.getElementById('scale').textContent.includes('ΔCp'));
   const state=await page.evaluate(()=>windows().map(w=>w.tunnel.airflow().renderer));
   console.log('Render',state);
   await page.waitForTimeout(500);await shot(process.argv.includes('--cpu')?'software':'pressure');
   await click('[data-mode=mesh]');await click('[data-mode=cp]');
   await click('#engineering button:text-is("联动视角")');
   assert.equal(await page.evaluate(()=>engineeringUI.linked()),false);
   await click('#engineering button:text-is("联动视角")');
   await page.waitForTimeout(500);
   for(const label of ['导出工程报告','JSON']){
      const [d]=await Promise.all([page.waitForEvent('download'),click('#engineering button:text-is("'+label+'")')]);
      const file=fs.readFileSync(await d.path(),'utf8');assert.ok(file.includes('flow-36db9e0dc36e4e'));
      if(label==='JSON'){const r=JSON.parse(file);assert.ok(r.pressure.regions['整车'].coverage>.9&&!r.pressure.field)}
      else{assert.equal(file.split('data:image/png').length,3);assert.ok(file.includes('质量警告'));await d.saveAs(out+'/GR86.html')}
   }
   await pair('cayman-qv8oi07i','cayman-dpnz8f04');
   assert.match(await page.locator('.engBody').innerText(),/173.51/);await click('#engDiff');await shot('cayman');
   await page.waitForTimeout(500);const [d]=await Promise.all([page.waitForEvent('download'),click('#engReport')]);await d.saveAs(out+'/Cayman.html');
   await pair('cayman-qv8oi07i','flow-gr86-001');assert.ok(await page.isDisabled('#engDiff'));
   assert.match(await page.locator('.engBody').innerText(),/不同车型/);
   console.log('Cp, difference, switch, provenance, exports OK');
   await tab('parts');await page.waitForSelector('[data-edit=custom_stl]');
   await click('[data-edit=custom_stl]');await click('#stlOpen');
   await shot('library');
   // Local fixtures from tests.test_stl_library. No writes to the user's object or part libraries.
   const raw=fs.readFileSync('local-data/assemblies/asm-1113a079becd7725/rear_wing.stl');
   await page.route('**/api/part-upload?*',r=>r.fulfill({json:{name:'rear_wing.stl',triangles:112,extents:[.3,1.4,.46],artifact_id:'file-'+'a'.repeat(32),sha256:require('node:crypto').createHash('sha256').update(raw).digest('hex')}}));
   await page.route('**/api/part-preview?*',r=>{
     const vid=new URL(r.request().url()).searchParams.get('vehicle_id');
     assert.equal(r.request().postDataJSON().custom_stl.units,'m');
     return r.fulfill({json:JSON.parse(fs.readFileSync(out+'/'+vid+'-uploaded.json','utf8'))})
   });
   await page.setInputFiles('#stlFile',{name:'rear_wing.stl',mimeType:'model/stl',buffer:raw});
   await click('#stlUpload');await page.selectOption('#contents [aria-label=源单位]','m');
   await click('#stlAccept');
   await page.waitForFunction(()=>windows().at(-1)?.liveAssembly?.parts.includes('custom_stl'));
   await shot('stl');assert.ok(await page.isEnabled('#fitRun'));
   await click('[data-add=custom_stl]');await page.waitForFunction(()=>!windows().at(-1)?.liveAssembly?.parts.includes('custom_stl'));
   assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[]);
   console.log('PASS custom part preview/toggle. No submissions.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
