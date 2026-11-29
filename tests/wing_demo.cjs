const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict');
const port=process.env.AERO_PORT||'18764',url='http://127.0.0.1:'+port+'/';
const capture=process.env.AERO_CAPTURE==='1'?'results/agent-plan/':'work/';
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await b.newPage({viewport:{width:1440,height:980}});
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 const wait=()=>p.waitForFunction(()=>[...document.querySelectorAll('#viewer iframe')].every(x=>x.contentWindow.tunnel)&&document.querySelectorAll('#viewer iframe').length,undefined,{timeout:20000});
 const say=async text=>{
    const count=await p.locator('#chat .turn').count();
    await p.fill('#sentence',text);await p.click('#submit');
    await p.waitForFunction(n=>document.querySelectorAll('#chat .turn').length>n&&document.getElementById('submit').disabled===false,count,{timeout:90000});
    const turn=p.locator('#chat .turn').last();console.log((await turn.innerText()).slice(0,235));
    assert.equal(await turn.locator('p.warn').count(),0);
    await wait();await p.waitForTimeout(900)
 };
 try{
    await p.goto(url);await wait();
    await say('给原车加一片尾翼，翼展 1400 mm、弦长 300 mm、攻角 6°，比较前后轴下压力和阻力。');
    assert.match(await p.locator('#metricsA').innerText(),/173\.51/);
    assert.equal(await p.locator('#choice').inputValue(),'cayman-dpnz8f04');
    assert.equal(await p.locator('[data-mode=cp]').isDisabled(),false);
    await p.screenshot({path:capture+'wing-mvp.png'});
    await p.click('#dual');await wait();await p.waitForTimeout(1250);
    assert.equal(await p.locator('iframe').count(),2);
    await p.screenshot({path:capture+'wing-comparison.png'});
    await p.reload();await wait();await p.locator('#chat .turn').last().waitFor({timeout:18000});
    assert.match(await p.locator('#metricsA').innerText(),/173\.51/);
    await p.click('#files');
    const href=await p.locator('#contents a').first().getAttribute('href');
    const rep=await p.request.get(new URL(href,url).href);assert.ok(rep.ok());assert((await rep.text()).includes('173.51'));
    await p.click('#exit');
    for(let width of [1440,1024,390]){
       await p.setViewportSize({width,height:width===390?844:900});await p.waitForTimeout(600);
       const box=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth,getComputedStyle(document.getElementById('submit')).borderRadius]);
       assert(box[0]<=box[1]);assert.equal(box[2],'0px');
       await p.screenshot({path:'work/wing-'+width+'.png',fullPage:true})
    }
    if(port==='18764'){
       await p.setViewportSize({width:1440,height:980});await p.click('[data-tab=parts]');
       assert.equal(await p.locator('[data-field=span_mm]').inputValue(),'1400');
       await p.locator('#parts button').filter({hasText:'预览装配'}).click();
       await p.waitForFunction(()=>document.getElementById('choice').value.startsWith('asm-'),undefined,{timeout:27000});
       assert.equal(await p.locator('#choice').inputValue(),'asm-15d867aedce35d2a');
       assert(await p.locator('[data-mode=cp]').isDisabled());await wait();await p.waitForTimeout(800);
       await say('把攻角改为 8 度，只预览，不求解');
       assert.equal(await p.locator('#choice').inputValue(),'asm-42ead6f71398dc05');
       await p.screenshot({path:'work/wing-8-preview.png'});
       await say('撤销');assert.match(await p.locator('#metricsA').innerText(),/173\.51/);
       await say('看看车底，定位到后轴附近');assert.match(await p.locator('#position').innerText(),/1\.2/);
       await say('三件分别装在原车上，只预览');
       assert.equal(await p.locator('#choice').inputValue(),'asm-1d65e7d75e7ea6e3')
    }
    assert.deepEqual(errors,[]);console.log('PASS dialogue, comparison, export, reconnect, 1440/1024/390')
 }catch(e){await p.screenshot({path:'work/wing-demo-fail.png'});console.log(errors,await p.locator('#modal').textContent());throw e}
 finally{await b.close()}
})()
