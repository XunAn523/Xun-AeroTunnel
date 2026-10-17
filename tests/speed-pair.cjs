// Only 108 km/h archived results. No study is persisted.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict');
const host=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await browser.newPage({viewport:{width:1440,height:900}});
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 p.setDefaultTimeout(18000);
 try{
   await p.goto(host);await p.waitForSelector('#vehicle');
   const entry=(name,data)=>p.evaluate(([n,d])=>tool(n,d),[name,data]);
   const s=await entry('study_plan',{vehicle_id:'gr86-zn8',speeds_kmh:[108],parts:{rear_wing:{}}});
   assert.equal(s.counts.cached,2);
   for(const x of s.points){
     x.values=(await entry('result_get',{run_id:x.run_id})).values;
     x.stage='completed';x.warning=true
   }
   const [a,b]=s.points.map(x=>x.values);
   s.pairs=[{speed_kmh:108,delta:Object.fromEntries(Object.keys(a).map(k=>[k,b[k]-a[k]]))}];
   await p.route('**/api/tool/study_list',r=>r.fulfill({json:{items:[s]}}));
   await p.route('**/api/tool/study_get',r=>r.fulfill({json:s}));
   await p.goto(host+'?run=flow-gr86-001&tab=speeds&study='+s.study_id);
   await p.waitForSelector('#deltaPlots');
   await p.waitForFunction(()=>windows().length===1);
   const click=sel=>p.locator(sel).first().click();
   await click('#dual');await p.waitForFunction(()=>windows().length===2);
   await p.waitForTimeout(650);
   assert.deepEqual(await p.locator('#viewer iframe').evaluateAll(els=>els.map(e=>e.dataset.id)),s.points.map(x=>x.run_id));
   assert.equal(await p.locator('.speedGraph circle').count(),6);
   await p.screenshot({path:'work/multi/curve-split.png'});
   await click('#deltaPlots');assert.equal(await p.locator('.speedGraph circle').count(),3);
   assert.match(await p.locator('#pointReadout').innerText(),/187.99/);
   await click('[data-tab=loads]');
   await p.waitForFunction(()=>windows().length===1);
   assert.equal(await p.locator('#viewer iframe').getAttribute('data-id'),'flow-gr86-001');
   assert.deepEqual(errors,[]);console.log('PASS • actual A/B wall data, delta mode and restored scene')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})