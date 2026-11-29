const {chromium}=require('../viewer/node_modules/playwright-core');
const path=require('path'), assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const page=await browser.newPage({viewport:{width:1470,height:922}});
 const errors=[];
 page.on('pageerror',e=>{errors.push(e.message);console.log('error',e.message.slice(0,200))});
 page.on('response',r=>{if(r.status()>=400)console.log(r.status(),r.url().slice(0,145))});
 const snap=async n=>page.screenshot({path:path.resolve('work/multi/'+n+'.png')});
 try{
  await page.goto(process.env.XA_TEST_URL||'http://127.0.0.1:18762/');
  await page.waitForSelector('#vehicle option[value="gr86-zn8"]',{state:'attached'});
  await page.selectOption('#vehicle','gr86-zn8');
  await page.waitForFunction(()=>active==='gr86-zn8'||active?.startsWith('flow-'));
  await page.waitForFunction(()=>windows().length===1);
  await page.waitForTimeout(1050);
  const result=await page.evaluate(()=>({active,mesh:mode,name:document.querySelector('#vehicle').selectedOptions[0].textContent,legend:document.querySelector('#metricsA').textContent}));
  console.log(result);
  await snap('gr86');
  const frame=page.frameLocator('#viewer iframe').last();
  const canvas=frame.locator('canvas').first();
  const box=await canvas.boundingBox();
  const before=await page.evaluate(()=>JSON.stringify(windows()[0].tunnel.camera()));
  await page.mouse.move(box.x+box.width*.4,box.y+box.height*.42);await page.mouse.down();
  await page.mouse.move(box.x+box.width*.56,box.y+box.height*.55,{steps:12});await page.mouse.up();
  await page.waitForTimeout(440);
  assert.notEqual(await page.evaluate(()=>JSON.stringify(windows()[0].tunnel.camera())),before);
  await page.click('[data-view=home]');await page.waitForTimeout(700);
  await page.click('#importCar');await page.click('.vehicleForm .pair button:first-child');
  assert.equal(await page.inputValue('[name=wheelbase_mm]'),'2575');
  await snap('form');await page.click('#exit');
  if(result.active.startsWith('flow-')){
   await page.click('#compareCars');await page.waitForSelector('.fleetTable td');
   console.log(await page.innerText('.fleetTable'));await snap('fleet');
   await page.selectOption('[aria-label="多车参照"]',await page.evaluate(()=>BASE));
   await page.waitForFunction(()=>document.querySelector('.fleetTable tbody button,.fleetTable tr td button')?.textContent.includes('Cayman'));
   await page.locator('.fleetTable button').filter({hasText:'GR86'}).click();
   await page.waitForFunction(()=>windows().length===2&&comparison);await page.waitForTimeout(950);
   await snap('split');await page.click('[data-mode=mesh]');await page.click('[data-tab=under]');
   console.log(await page.innerText('#sectionHelp'));await page.click('[data-dialog=details]');await snap('quality');
   await page.click('#exit');await page.click('#dual');
  }else assert.equal(result.mesh,'mesh');
  await page.selectOption('#vehicle','cayman-987-2');
  await page.waitForFunction(()=>active===BASE&&mode==='cp');
  assert.deepEqual(errors,[]);
 }catch(e){await snap('error').catch(()=>{});throw e}
 finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})
