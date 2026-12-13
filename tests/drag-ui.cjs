// Inspect published data and exports only. Never allow submission.
const {chromium}=require('../viewer/node_modules/playwright-core'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-webgl']});
 const out='work/drag-ui/';fs.mkdirSync(out,{recursive:true});
 const p=await browser.newPage({viewport:{width:1440,height:953},colorScheme:'dark'}),errors=[];
 p.setDefaultTimeout(18000);p.on('pageerror',e=>errors.push(e.message));
 p.on('response',async r=>{if(r.status()>=400)console.log(r.status(),r.url(),(await r.text()).slice(0,180))});
 await p.route('**/api/tool/**',r=>{
    const name=r.request().url().split('/').at(-1);
    if(/submit|vehicle_solve|configuration_apply|control|job_retry|kit_save/.test(name)){errors.push(name);return r.abort()}
    return r.continue()
 });
 const goto=(tag,t)=>p.goto('http://127.0.0.1:18762/?run='+tag+'&tab='+t);
 const shot=async name=>{await p.waitForTimeout(300);await p.screenshot({path:out+name+'.png'})};
 const wait=s=>p.waitForSelector(s),click=s=>p.locator(s).first().click(),text=s=>p.innerText(s);
 const download=async id=>{const d=p.waitForEvent('download');await click(id);return fs.readFileSync(await (await d).path(),'utf8')};
 try{
    await goto('flow-15d8d05b19544c','drag');await wait('#cdCSV');
    assert.match(await text('.cdHero'),/0\.40173/);assert.match(await text('.cdHero'),/0\.06319/);
    assert.match(await text('.cdBands'),/396\.38/);assert.match(await text('.cdGrid'),/2\.090945/);
    await shot('comparison');const csv=await download('#cdCSV');assert.match(csv,/Cd_viscous/);assert.match(csv,/B-A/);
    await click('#exit');await shot('loads');
    await click('#cdOpen');await wait('#cdCSV');
    for(const width of [740,390,320]){
      await p.setViewportSize({width,height:800});await p.waitForTimeout(180);
      assert.ok(await p.evaluate(()=>['#modal','.cdPanel','.cdHero','.cdFooter'].every(s=>{const e=document.querySelector(s);return e.scrollWidth<=e.clientWidth+3})));
      if(width===390)await shot('mobile')
    }
    await p.setViewportSize({width:1440,height:953});await p.emulateMedia({colorScheme:'light'});
    await goto('cayman-qv8oi07i','performance');await wait('#pfDrag');await click('#pfExpand');
    assert.match(await text('.pfRead'),/0\.28155/);
    await shot('curves');await click('#pfDrag');await wait('#cdCSV');
    assert.match(await text('.cdBands'),/25\.50/);await shot('cayman');await click('#exit');
    const pf=await download('#pfCSV');assert.match(pf,/ref_area_m2/);assert.match(pf,/CdA_wind/);
    const sizes=new Set(pf.trim().split(/\r?\n/).map(x=>x.split('","').length));assert.equal(sizes.size,1);
    for(const v of ['100','0','150']){
      await p.fill('#pfAt',v);await p.locator('#pfAt').press('Tab');
      if(v==='100'){assert.equal(await p.locator('#pfDrag').count(),0);assert.match(await text('.pfSummary'),/插值/)}
      if(v==='0'){assert.match(await text('.pfHint'),/无定义/);assert.doesNotMatch(await text('.pfRead'),/NaN|Infinity/)}
      if(v==='150'){await click('#pfDrag');await wait('#cdCSV');assert.match(await text('.cdHero'),/0\.28101/)}
    }
    assert.deepEqual(errors,[]);console.log('PASS drag audit, A/B, speed point, static, estimates, CSV, mobile, no submissions')
 }catch(e){console.log((await text('body')).slice(-530));await shot('failure');throw e}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
