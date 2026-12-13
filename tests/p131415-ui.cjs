// Local UI regression on existing records only. Abort any attempt to enqueue.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const out='work/p131415',forbidden=[],errors=[];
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
     if(/submit|project_snapshot_save|project_snapshot_archive|assembly_kit_save|project_report|job_control|vehicle_solve|vehicle_batch|configuration_apply|training_control|study_control|job_retry|assembly_preview|vehicle_import/.test(k)){
        forbidden.push(k);return r.abort()
     }
     return r.continue()
   });
   const origin=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
   let shots=0,snapshot=null,cached;
   const pid='engineering-aaaaaaaaaaaaaa';
   await page.route('**/api/review-capture',r=>{
      const raw=r.request().postDataJSON().image;assert.match(raw,/^data:image\/png;base64,/);
      ++shots;return r.fulfill({json:{artifact_id:'file-'+String(shots).repeat(32)}})
   });
   await page.route('**/api/tool/study_review',async r=>{
      const res=await r.fetch();cached=await res.json();
      return r.fulfill({response:res})
   });
   await page.route('**/api/tool/project_snapshot_save',r=>{
      const args=r.request().postDataJSON();
      assert.ok(Object.values(args.selection.view.pairs)[0].images.length===2);
      snapshot={...cached,...args,project_id:pid,version:1,latest:1};
      return r.fulfill({json:{project_id:pid}})
   });
   await page.route('**/api/tool/project_snapshot_list',r=>r.fulfill({json:{items:snapshot?[snapshot]:[]}}));
   await page.route('**/api/tool/project_snapshot_get',r=>r.fulfill({json:snapshot}));
   await page.goto(origin+'?tab=projects',{waitUntil:'domcontentloaded'});
   const click=s=>page.locator(s).first().click();
   const tab=t=>click('[data-tab="'+t+'"]');
   const shot=async name=>page.screenshot({path:out+'/'+name+'.png'});
   await page.waitForFunction(()=>!!document.querySelector('#viewer iframe')?.contentWindow?.tunnel);
   const wait=s=>page.waitForSelector(s,{timeout:15000});
   const close=()=>page.evaluate(()=>document.getElementById('modal').close());
   const suffix=process.argv.includes('--cpu')?'-cpu':'';
   await wait('#revScroll');await shot('review'+suffix);
   assert.equal(await page.locator('#revScroll tbody tr').count(),30);
   assert.match(await page.locator('#revScroll').innerText(),/18.85/);
   const row=page.locator('#revScroll tbody tr').filter({hasText:'18.85'}).first();
   await row.locator('.revLink').click();await wait('#modal .qaDetail');await shot('evidence'+suffix);
   assert.match(await page.locator('#modal').innerText(),/方向不稳定/);await close();
   await click('button:text-is("保存 / 管理")');await wait('#revName');await close();
   await row.locator('button:text-is("A/B ↗")').click();
   await wait('#engReport');await wait('#engineering .qaWhy');
   await page.waitForFunction(()=>windows().length===2&&windows().every(w=>!!w.tunnel));
   await click('#engDiff');await page.selectOption('#engSpan','0.05');await page.waitForTimeout(400);
   await click('#pinReview');await wait('#revScroll button:text-is("已固定 ↗")');
   assert.equal(shots,2);
   await click('button:text-is("保存 / 管理")');await page.fill('#revName','双车前风刃复盘');
   await click('#contents button:text-is("保存项目")');await page.waitForURL('**/*project=engineering-*');
   await page.reload();await wait('#revScroll button:text-is("已固定 ↗")');
   assert.equal(await page.locator('#revPick').inputValue(),pid);
   await click('#revScroll button:text-is("已固定 ↗")');
   await page.waitForFunction(()=>document.getElementById('engDiff')?.textContent.includes('ΔCp'));
   assert.equal(await page.locator('#engSpan').inputValue(),'0.05');
   await tab('fleetLab');
   await wait('#revScroll');
   await page.selectOption('[aria-label=复盘参照]','stock');
   await page.waitForFunction(()=>document.getElementById('revScroll')?.innerText.includes('173.51'));
   await click('button:text-is("‹ 方案")');await wait('#reviewProjects');
   await tab('parts');await wait('[data-add=front_canard]');
   await click('[data-add=front_canard]');await click('#instanceManage');
   await click('#contents button:text-is("镜像复制")');
   await wait('[data-edit^=front_canard__]');
   await page.waitForFunction(()=>document.querySelector('#parts .draftState')?.textContent.includes('检查通过'),null,{timeout:20000});
   await page.waitForFunction(()=>windows().at(-1)?.liveAssembly?.parts.length===2);
   assert.ok(await page.isEnabled('#fitRun'));await shot('assembled'+suffix);
   await click('#instanceManage');await click('#contents button:text-is("锁定")');
   assert.ok(await page.isDisabled('#parts .fitGrid input'));
   await click('#parts .kitToolbar button:text-is("撤销")');await click('#parts .kitToolbar button:text-is("撤销")');
   assert.equal(await page.locator('[data-edit^=front_canard__]').count(),0);
   await click('#parts .kitToolbar button:text-is("重做")');
   await wait('[data-edit^=front_canard__]');
   await click('#kitLibrary');await wait('#kitName');await click('button:text-is("所有车型试装")');
   await page.waitForFunction(()=>document.querySelectorAll('#contents .qaDetail .revRow button').length===2,null,{timeout:40000});
   await shot('kit'+suffix);await close();await click('#parts .carSpec');await click('#contents summary');
   assert.match(await page.locator('#contents').innerText(),/候选安装区/);
   assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[]);
   console.log('PASS projects, pressure, diagnostics, repeated part, lock, undo/redo, both vehicles, no submissions');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
