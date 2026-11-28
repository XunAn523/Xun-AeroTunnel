// Read-only by default. --staged serves a scratch version to this one browser.
// No study_submit or other solver launch is allowed in this test.
const {chromium}=require('../viewer/node_modules/playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const staged=process.argv.includes('--staged');
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
  const page=await b.newPage({viewport:{width:1440,height:920}});
  const errors=[],plans=[],blocked=[];
  page.setDefaultTimeout(20000);page.on('pageerror',e=>{console.log(e.message);errors.push(e.message)});
  const local=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
  await page.route('**/*',async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname;
   if(/\/api\/tool\/(study_submit|run_submit|vehicle_solve|configuration_apply|job_cancel|study_control)$/.test(p)){
      blocked.push(p);return route.abort()
   }
   if(p==='/api/tool/study_plan'){
     const data=req.postDataJSON();plans.push(data);
     if(staged)return route.fulfill({json:{speeds_kmh:data.speeds_kmh,series:[{name:'原车'}],counts:{new:1,cached:0,shared:0},total:1}})
   }
   if(staged){
      if(p==='/api/compute')return route.fulfill({json:{sampled_at:Date.now()/1000,gpu:{name:'RTX 4090',percent:32,used:6400,total:24564,temp:36,power:95},cpu:42,ram:{used:38,total:64},options:['cpu','ogl','petsc'],task:{name:'Toyota GR86 · 90 km/h',stage:'solving',step:382,rate:1.24,backend:'cpu',mpi_ranks:12}}});
      if(p==='/'||/^\/ui\/(compute\.(css|js)|vehicles\.js|speed\.js)$/.test(p)){
       const f=p==='/'?'workbench.html':path.basename(p);
       const file=f.startsWith('compute')?'viewer/'+f:'work/multi/gpu-stage/viewer/'+f;
       if(p==='/'){
          const res=await route.fetch();return route.fulfill({response:res,body:fs.readFileSync(file,'utf8')})
       }
       return route.fulfill({path:file})
      }
   }
   return route.continue()
  });
  await page.goto(local+'?run=flow-gr86-001');
  await page.waitForFunction(()=>document.getElementById('computeState')?.textContent!=='读取中'&&typeof speedUI!=='undefined'&&speedUI.enabled());
  await page.click('#computeButton');
  await page.waitForFunction(()=>document.getElementById('cpuNow').textContent.includes('%'));
  assert.match(await page.innerText('#deviceName'),/4090/);
  const menu=page.locator('#computeChoice');
  const choices=await menu.locator('option:enabled').evaluateAll(opts=>opts.map(o=>o.value));
  assert.ok(choices.includes('cpu'));
  const backend=choices.includes('ogl')?'ogl':choices.find(k=>k==='petsc');
  if(backend){
    await menu.selectOption(backend);assert.match(await page.innerText('#computeTag'),/GPU/);
    if(staged)assert.match(await page.innerText('#runningEngine'),/CPU/);
  }
  console.log('backends',choices,await page.innerText('#computeState'));
  if(await page.isVisible('#computeBench summary'))await page.click('#computeBench summary');
  if(!staged&&choices.includes('petsc')&&choices.includes('ogl')) {
    assert.match(await page.innerText('#computeTable'),/PETSc4FOAM/);
    assert.equal(await page.locator('#computeTable .quickest').count(),2)
  }
  await page.waitForTimeout(process.argv.includes('--chart')?52000:6500);
  await page.locator('#computePanel').screenshot({path:'work/multi/gpu-'+(staged?'staged':'live')+'.png'});
  await page.click('#computeClose');
  if(backend){
    await page.click('[data-tab=parts]');
    await page.waitForSelector('#fitRun');
    await page.click('#fitRun');
    await page.waitForSelector('#modal[open]');
    assert.match(await page.innerText('#modalTitle'),/GPU/);
    assert.equal(plans.at(-1).backend,backend);
    assert.deepEqual(plans.at(-1).speeds_kmh,[108]);
    await page.click('#exit')
  }
  await page.click('[data-tab=speeds]');
  await page.waitForSelector('#studyHistory');
  if(await page.isVisible('#newStudy'))await page.click('#newStudy');
  await page.waitForSelector('#sweepSpeeds');
  const mode=page.locator('.speedForm [data-compute-pick]');
  assert.equal(await mode.inputValue(),backend||'cpu');
  await page.waitForFunction(()=>!document.getElementById('submitSweep').disabled);
  assert.equal(plans.at(-1).backend,backend||'cpu');
  if(backend==='ogl'&&choices.includes('petsc')){
    await mode.selectOption('petsc');
    await page.waitForFunction(()=>!document.getElementById('submitSweep').disabled);
    assert.equal(plans.at(-1).backend,'petsc');
    assert.equal(await menu.inputValue(),'petsc')
  }
  await mode.selectOption('cpu');
  await page.waitForFunction(()=>!document.getElementById('submitSweep').disabled);
  assert.equal(plans.at(-1).backend,'cpu');
  await page.setViewportSize({width:1090,height:840});
  await page.click('#computeButton');
  for(const w of [1090,760,390]){
    await page.setViewportSize({width:w,height:780});
    await page.waitForTimeout(230);
    const rect=await page.locator('#computePanel').boundingBox();
    assert.ok(rect&&rect.x>=0&&rect.x+rect.width<=w+1,'panel fits '+w);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'no page overflow '+w)
  }
  assert.deepEqual(errors,[]);assert.deepEqual(blocked,[]);console.log('PASS')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});