const {chromium}=require('../viewer/node_modules/playwright-core'),assert=require('node:assert/strict');
const port=process.env.AERO_PORT||'18764',url='http://127.0.0.1:'+port+'/',sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await b.newPage({viewport:{width:1480,height:940}});
 const errors=[];p.on("pageerror",e=>{errors.push(e.message);console.log(e.message)});p.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
 const snap=name=>p.screenshot({path:'work/'+name+'.png'});
 try{
  await p.goto(url);await sleep(2000);await snap('home-new');console.log("home",await p.locator('#modal').textContent());console.log(await p.locator('#choice').textContent());
  const canvas=()=>p.frameLocator('#viewer iframe').last().locator('canvas');
  await canvas().waitFor({timeout:7500});const initial=await canvas().screenshot();await p.mouse.move(880,450);await p.mouse.down();await p.mouse.move(1080,550,{steps:8});await p.mouse.up();await sleep(500);assert(!initial.equals(await canvas().screenshot()));
  await p.locator('[data-view=home]').click();
  await p.locator('[data-tab=under]').click();await p.locator('#stations button').last().click();await sleep(200);assert.match(await p.locator('#position').textContent(),/1.8/);
  await p.locator('[data-view=home]').click();await p.locator('#sentence').fill('只预览，翼展 1400 mm、攻角 6° 的尾翼');await p.locator('#submit').click();await p.locator('#chat .turn').last().waitFor({timeout:65000});console.log(await p.locator('#chat').innerText());
  await sleep(1400);await snap('wing-preview');assert(await p.locator('[data-mode=cp]').isDisabled());
  await p.locator('#dual').click();await sleep(2100);assert.equal(await p.locator('iframe').count(),2);await snap('wing-dual');
  await p.setViewportSize({width:390,height:805});await sleep(600);await p.screenshot({path:'work/narrow.png',fullPage:true});assert(await p.evaluate(()=>innerWidth>=document.documentElement.scrollWidth));
  assert.deepEqual(errors,[]);console.log('OK')
 }catch(e){await snap('test-fail');throw e}finally{await b.close()}
})()