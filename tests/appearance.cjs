// Local UI-only checks. Never enqueue jobs, change projects or create training data.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const out='work/appearance',origin=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
const cpu=process.argv.includes('--cpu'),errors=[],issues=[],forbidden=[];
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:cpu?['--disable-webgl']:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
  const p=await browser.newPage({viewport:{width:1440,height:900},colorScheme:'light'});
  p.setDefaultTimeout(18000);
  p.on('pageerror',e=>{console.log(e.message);errors.push(e.message)});
  p.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
  await p.route('**/api/tool/**',r=>{
   const k=r.request().url().split('/').at(-1);
   if(/submit|vehicle_solve|vehicle_batch|configuration_apply|training_control|study_control|job_retry|assembly_preview|vehicle_import|snapshot_save|archive|kit_save|job_control|project_report/.test(k)){
     forbidden.push(k);return r.abort()
   }
   return r.continue()
  });
  const shot=async name=>{await p.waitForTimeout(160);await p.screenshot({path:out+'/'+(cpu?'cpu-':'')+name+'.png'})};
  const click=s=>p.locator(s).first().click();
  const ready=()=>p.waitForFunction(()=>windows().length===1&&!!windows()[0].tunnel);
  const resize=async(w,h)=>{await p.setViewportSize({width:w,height:h});await p.waitForTimeout(100)};
  const tab=async k=>{await p.evaluate(k=>selectTab(k),k);await p.waitForTimeout(100)};
  const probe=async name=>{
    const info=await p.evaluate(()=>{
      const issues=[];
      const check=(s,vertical=false)=>{
        const el=document.querySelector(s);
        if(!el?.clientWidth)return;
        if(el.scrollWidth>el.clientWidth+3)issues.push(s+' x+'+(el.scrollWidth-el.clientWidth));
        if(vertical&&el.scrollHeight>el.clientHeight+3)issues.push(s+' y+'+(el.scrollHeight-el.clientHeight))
      };
      for(const s of ['body','.right','main','.right .top','.right .modes','.right .tools','.right .tabs','#viewer','#left','#prompt','#chatSurface','#chat .welcome'])check(s,true);
      for(const s of ['#fleetControls','.send','.kitFooter','.kitBody','.fitEditor','.flMain','.revRow','.sweepHead','.tcBar','#tcList','.engBar','.engBody','#loads .numbers','#history','#lines','#under'])check(s);
      const h=document.querySelector('#viewer').clientHeight;
      if(h<100)issues.push('stage '+h);
      return issues
    });
    if(info.length){console.log(name,info.join(', '));issues.push([name,info])}
  };
  await p.goto(origin,{waitUntil:'domcontentloaded'});await ready();
  await p.waitForSelector('#themeToggle svg');
  assert.equal(await p.getAttribute('html','data-theme'),'light');
  assert.equal(await p.locator('#left').evaluate(e=>getComputedStyle(e).borderTopLeftRadius),'0px');
  for(const s of ['#chatSurface','.composer','#newChat'])assert.ok(await p.locator(s).evaluate(e=>parseFloat(getComputedStyle(e).borderTopLeftRadius)>0));
  await shot('desktop-light');
  // Follow system changes up to the point where a manual preference is saved.
  for(const colorScheme of ['dark','light']){
    await p.emulateMedia({colorScheme});
    await p.waitForFunction(color=>document.documentElement.dataset.theme===color&&windows()[0].document.documentElement.dataset.theme===color,colorScheme)
  }
  const grip=p.locator('#dockGrip'),panelHeight=()=>p.locator('#loads').evaluate(e=>e.offsetHeight);
  await grip.press('ArrowUp');
  const height=await panelHeight();
  await resize(1440,700);assert.ok(await panelHeight()<height);
  await resize(1440,900);assert.equal(await panelHeight(),height);
  await grip.press('Enter');
  await p.fill('#sentence','保留草稿');const frame=await p.locator('#viewer iframe').elementHandle();
  await click('#themeToggle');
  await p.waitForFunction(()=>windows()[0].document.documentElement.dataset.theme==='dark');
  assert.equal(await p.inputValue('#sentence'),'保留草稿');assert.ok(await frame.evaluate(f=>f.isConnected));
  await p.reload();await ready();assert.equal(await p.getAttribute('html','data-theme'),'dark');
  await shot('desktop-dark');await click('#historyToggle');await shot('history-dark');await click('#historyToggle');
  await click('#computeButton');await shot('compute-dark');await p.keyboard.press('Escape');
  await click('#openMcp');await shot('mcp-dark');await p.keyboard.press('Escape');
  for(const [w,h] of [[3840,2160],[2560,1440],[1920,1080],[1440,900],[1366,768],[1280,720],[1024,640],[980,520],[910,600],[844,390],[720,390],[667,375],[568,320],[768,1024],[540,760],[390,844],[360,740],[320,568]]){
    await resize(w,h);await probe(w+'-loads');
    if([390,1366,844,320,2560,568,667].includes(w))await shot(w+'-loads');
  }
  for(const s of ['#save','#full','#themeToggle'])assert.ok(await p.isVisible(s),s+' at 320 px');
  await resize(390,844);await click('#toggleChat');await click('#chatThemeToggle');
  assert.equal(await p.getAttribute('html','data-theme'),'light');
  await shot('phone-chat');await click('#chatThemeToggle');await click('#mobileBack');
  for(const name of ['parts','speeds','under','lines','history','jobs','fleetLab','engineering']){
   await resize(1440,900);await tab(name);
   if(name==='engineering')await p.waitForFunction(()=>windows().length===2&&windows().every(w=>!!w.tunnel));
   if(name==='jobs')await p.waitForSelector('#tcList .tcMore');
   if(name==='parts')await click('[data-add=rear_wing]');
   for(const [w,h] of [[1440,900],[1100,633],[844,390],[720,390],[667,375],[568,320],[768,1024],[390,844],[320,568]]){
     await resize(w,h);await probe(w+'-'+name);
     if([1440,390].includes(w))await shot(w+'-'+name);
   }
  }
  await resize(1440,900);await click('#themeToggle');
  await p.waitForFunction(()=>windows().length===2&&windows().every(w=>w.document.documentElement.dataset.theme==='light'));
  await click('#themeToggle');await p.waitForFunction(()=>windows().every(w=>w.document.documentElement.dataset.theme==='dark'));
  await tab('fleetLab');await p.evaluate(()=>reviewUI.launch());await shot('project-dark');
  await resize(390,844);await probe('review-mobile');await shot('project-mobile');await click('.revLink');await shot('project-detail');
  assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[]);
  console.log('theme, history, mobile, all panels, A/B, no submissions',issues.length,'overflow checks to review');
  assert.deepEqual(issues,[])
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
