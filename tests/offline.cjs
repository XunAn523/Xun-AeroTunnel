const {chromium}=require('../viewer/node_modules/playwright-core');
const path=require('node:path'),{pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
 const p=await b.newPage({viewport:{width:1470,height:970}});
 const err=[];p.on('pageerror',e=>err.push(e.message));
 try{
    await p.goto(pathToFileURL(path.resolve('results/agent-plan/summary.html')).href);
    assert.equal(await p.locator('tbody tr').count(),10);
    assert.match(await p.locator('body').innerText(),/173\.51/);
    await p.screenshot({path:'work/summary-top.png'});
    await p.locator('a[href="wing.html"]').first().click();
    assert.match(await p.locator('body').innerText(),/173\.51/);
    await p.goto('http://127.0.0.1:18762/?run=cayman-zt4ns2ji');
    const wait=()=>p.waitForFunction(()=>[...document.querySelectorAll('#viewer iframe')].every(f=>f.contentWindow.tunnel)&&document.querySelector('#viewer iframe')!==null);
    await wait();
    await p.selectOption('#reference','cayman-dpnz8f04');
    await p.waitForFunction(()=>document.querySelector('#metricsA tr td:nth-child(2)')?.innerText.includes('170.61'));
    await wait();await p.click('#dual');await wait();await p.waitForTimeout(850);
    assert.equal(await p.locator('#viewer iframe').count(),2);
    await p.screenshot({path:'results/agent-plan/kit-vs-wing.png'});
    await p.click('[data-view=base]');await p.click('[data-tab=under]');await p.locator('#stations button').nth(3).click();
    await p.waitForTimeout(1000);await p.screenshot({path:'results/agent-plan/underbody-comparison.png'});
    assert.match(await p.locator('#sectionHelp').innerText(),/相对参照/);
    await p.click('[data-tab=jobs]');
    await p.locator('#jobs button').filter({hasText:'查看网格'}).first().click();
    await p.waitForFunction(()=>document.querySelector('#choice').value.startsWith('job-'));
    await wait();assert(await p.locator('[data-mode=cp]').isDisabled());
    await p.waitForTimeout(850);await p.screenshot({path:'results/agent-plan/wing-mesh.png'});
    assert.deepEqual(err,[]);console.log('PASS offline comparison, package vs wing, underbody, mesh only')
 }catch(e){await p.screenshot({path:'work/offline-fail.png'});console.error(err);throw e}
 finally{await b.close()}
})()