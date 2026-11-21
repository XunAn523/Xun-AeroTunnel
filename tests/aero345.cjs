// Live verification never launches a job. Use --staged to exercise only the draft WebGL bundle.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(path.join(process.cwd(),'viewer/node_modules/playwright-core'));
const host=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
const staged=process.argv.includes('--staged'),software=process.argv.includes('--software');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:software?['--disable-webgl']:process.argv.includes('--hardware')?['--use-angle=d3d11','--enable-gpu']:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
 const page=await browser.newPage({viewport:{width:1500,height:960},reducedMotion:'no-preference'});
 const errors=[];page.setDefaultTimeout(27000);
 page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(/shader error|VALIDATE_STATUS|WebGL: INVALID|THREE.WebGLProgram/i.test(m.text()))errors.push(m.text().slice(0,700))});
 await page.route('**/*',async r=>{
   const name=new URL(r.request().url()).pathname;
   if(/^\/api\/tool\/(study_submit|vehicle_solve|configuration_apply|run_submit|study_control|job_cancel|job_retry)$/.test(name)){errors.push(name);return r.abort()}
   if(staged&&(name==='/'||name.startsWith('/ui/'))){
     const f=path.join(__dirname,'../viewer',name==='/'?'workbench.html':name==='/ui/app.js'?'build/app.js':path.basename(name));
     if(fs.existsSync(f)){
        if(name==='/'){const response=await r.fetch();return r.fulfill({response,body:fs.readFileSync(f)})}
        return r.fulfill({path:f})
     }
   }
   return r.continue()
 });
 for(const id of software?['flow-gr86-001']:['flow-gr86-001','cayman-qv8oi07i']){
  await page.goto(host+'?run='+id);
  await page.waitForFunction(id=>Array.from(document.querySelectorAll('#viewer iframe')).some(f=>f.dataset.id===id&&f.contentWindow.tunnel?.airflow?.()?.frames>2),id);
  await page.click('[data-tab=lines]');
  const status=()=>page.evaluate(()=>windows().at(-1).tunnel.airflow());
  const a=await status();console.log(id,a);assert.equal(a.renderer,software?'Canvas':'WebGL2');assert.ok(a.active);
  if(!software){
    assert.ok(a.above>0&&a.below>0);
    const driver=await page.evaluate(()=>{
      const gl=windows().at(-1).document.querySelector('#stage canvas').getContext('webgl2');
      const ext=gl.getExtension('WEBGL_debug_renderer_info');
      return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)
    });
    console.log('renderer',driver);
    if(process.argv.includes('--hardware'))assert.match(driver,/NVIDIA|4090/i)
  }
  await page.fill('#playback','1.5');
  await page.waitForFunction(()=>document.getElementById('playRate').textContent==='1.5×');
  await page.waitForTimeout(410);
  assert.ok((await status()).seconds>a.seconds);
  if(!software)await page.locator('#viewer').screenshot({path:'work/multi/air-'+id+'.png'});
  await page.uncheck('#motion');
  await page.waitForTimeout(220);const freeze=await status();
  assert.equal(freeze.active,false);
  await page.waitForTimeout(250);assert.equal((await status()).frames,freeze.frames);
  await page.check('#motion');await page.click('[data-view=base]');
  await page.waitForFunction(()=>!document.getElementById('flow').checked);
  if(!software){
    assert.equal((await status()).above,0);assert.ok((await status()).below>0);
    await page.locator('#viewer').screenshot({path:'work/multi/floor-'+id+'.png'});
  }
  if(!staged&&!software){
    await page.click('#computeButton');await page.click('#datasetPanel summary');
    await page.waitForSelector('#reviewZip');
    assert.equal(await page.inputValue('#computeChoice'),'auto');
    assert.match(await page.innerText('#computeNote'),/CPU/);
    assert.match(await page.innerText('#dsCars'),/GR86/);
    await page.locator('#computePanel').screenshot({path:'work/multi/compute345.png'});
    async function download(id){
      const pending=page.waitForEvent('download');
      await page.click(id);
      const f=await pending;assert.equal(await f.failure(),null);
      return fs.readFileSync(await f.path())
    }
    const samples=await download('#reviewZip'),meta=JSON.parse(await download('#dsManifest'));
    assert.equal(meta.mode,'research');assert.equal(meta.sha256,require('node:crypto').createHash('sha256').update(samples).digest('hex'));
    assert.ok(meta.count>=15);assert.equal(samples.toString('utf8').trim().split('\n').length,meta.count+1);
    await page.click('#computeClose');
    await page.click('[data-tab=speeds]');
    await page.waitForSelector('#studyHistory');
    if(await page.isVisible('#newStudy'))await page.click('#newStudy');
    await page.waitForSelector('#sweepSpeeds');
    await page.waitForFunction(()=>document.getElementById('sweepEstimate').textContent.includes('智能选用 CPU'));
  }
 }
 assert.deepEqual(errors,[]);console.log('PASS')
 }catch(e){console.error(e);process.exitCode=1}finally{await browser.close()}
})()