// Read-only check against the local application during an active numerical screening batch.
const {chromium}=require('../viewer/node_modules/playwright-core'),assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
   const p=await b.newPage({viewport:{width:1440,height:900}}),errors=[];
   p.on('pageerror',e=>errors.push(e.message));
   p.setDefaultTimeout(18000);
   await p.route('**/api/tool/training_*',r=>r.request().url().endsWith('training_get')?r.continue():r.abort());
   await p.goto(process.env.XA_TEST_URL||'http://127.0.0.1:18762/');
   await p.click('#computeButton');await p.click('#campaignPanel>summary');
   await p.waitForFunction(()=>document.getElementById('p6List').options.length>1);
   await p.click('#p6Logs>summary');
   await p.waitForFunction(()=>document.querySelector('#p6Log').textContent.length>0);
   console.log(await p.locator('#p6Overview').innerText(),await p.locator('#p6Now').innerText());
   await p.locator('#p6List').selectOption({index:2});
   await p.waitForFunction(()=>document.querySelector('#p6Quality').textContent.length>0);
   await p.click('#p6New>summary');await p.locator('#p6Car').scrollIntoViewIfNeeded();
   await p.waitForFunction(()=>document.getElementById('p6Car').options.length>=3);
   for(const width of [1440,390]){
     await p.setViewportSize({width,height:900});
     await p.waitForTimeout(400);
     const dims=await p.locator('#computePanel').evaluate(el=>[el.scrollWidth,el.clientWidth]);
     console.log(width,dims);
     assert.ok(dims[0]<=dims[1]+2);assert.equal(await p.locator('#p6Error').innerText(),'')
   }
   assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
