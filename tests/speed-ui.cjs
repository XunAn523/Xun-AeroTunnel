// Read-only test against the live workbench. Never enqueue solver work.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict');
const host=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await b.newPage({viewport:{width:1440,height:900}});
 p.setDefaultTimeout(20000);
 const errors=[];
 p.on('pageerror',e=>{console.log('PAGE',e);errors.push(e.message)});
 p.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
 p.on('console',m=>{if(m.type()==='error')console.log('console',m.text())});
 const shot=async name=>p.screenshot({path:'work/multi/curve-'+name+'.png'});
 const click=sel=>p.locator(sel).first().click();
 try{
   await p.route('**/api/tool/study_submit',r=>{errors.push('unintended submit');return r.abort()});
   await p.goto(host+'?run=flow-gr86-001&tab=speeds');
   await p.waitForSelector('#studyHistory');
   if(await p.locator('#studyHistory option').count()>1){
     if(!await p.locator('#studyHistory').inputValue())await p.selectOption('#studyHistory',{index:1});
     await p.waitForSelector('#sweepPlots .dot');
     await p.waitForFunction(()=>windows().length>0);
     await p.waitForTimeout(550);await shot('study');
     console.log('study',await p.locator('#studyCount').innerText(),await p.locator('#pointReadout').innerText());
     await click('#sweepPlots .dot');await p.waitForFunction(()=>windows().length>0);
     await p.waitForTimeout(450);await shot('selected');
     console.log('preview',await p.evaluate(()=>[...document.querySelectorAll('#viewer iframe')].map(f=>[f.dataset.id,f.contentDocument?.querySelector('#caption')?.textContent])));
     const down=p.waitForEvent('download');await click('#studyCSV');const file=await down;
     const raw=require('fs').readFileSync(await file.path(),'utf8');assert.ok(raw.includes('front_down_N'));assert.ok(raw.includes('flow-gr86-001'));
     const report=p.waitForEvent('download');await click('#sweepActions button:has-text("报告")');
     const doc=require('fs').readFileSync(await (await report).path(),'utf8');
     assert.ok(doc.includes('flow-gr86-001')&&doc.includes('<svg')&&!doc.includes('<script'));
     await click('#sweepActions button:has-text("工况表")');await p.waitForSelector('#sweepTable table');
   }
   await p.selectOption('#studyHistory','');
   await p.fill('#sweepSpeeds','10,108');await p.waitForFunction(()=>document.querySelector('#sweepEstimate').textContent.includes('20–240'));
   assert.ok(await p.locator('#submitSweep').isDisabled());
   await p.fill('#sweepSpeeds','120.5，90,108 90');
   await p.waitForSelector('#submitSweep:enabled');
   assert.ok((await p.locator('#sweepEstimate').innerText()).includes('3 个车速'));
   await shot('form');
   await click('[data-tab=jobs]');await click('#jobs .jobPhase');
   await p.waitForSelector('.jobFacts');
   await shot('logs');
   console.log('log',await p.locator('.jobFacts').innerText());
   if(await p.locator('#logSelect option[value="log.snappyHexMesh"]').count()){
     await p.selectOption('#logSelect','log.snappyHexMesh');await p.waitForFunction(()=>document.querySelector('.jobFacts code')?.innerText==='log.snappyHexMesh');
     await click('.jobHead button:nth-last-child(3)');
     await p.waitForFunction(()=>document.querySelector('#logBody').textContent.includes('OpenFOAM'));
   }
   await click('[data-tab=parts]');await p.waitForSelector('#fitSweep');
   await shot('parts');
   await click('#fitSweep');await p.waitForSelector('#submitSweep:enabled');
   await p.setViewportSize({width:390,height:844});await p.waitForTimeout(900);await shot('mobile');
   await p.setViewportSize({width:1440,height:900});
   await p.goto(host+'?run=cayman-dpnz8f04&tab=parts');await p.waitForSelector('#fitSweep');
   await click('#fitSweep');await p.waitForSelector('#submitSweep:enabled');
   console.log('Cayman',await p.locator('.speedForm').innerText());assert.match(await p.locator('.speedForm').innerText(),/尾翼/);
   assert.deepEqual(errors,[]);
   console.log('PASS')
 }catch(e){await shot('error');console.error(e,await p.evaluate(()=>document.querySelector('dialog[open]')?.innerText));process.exitCode=1}
 finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
