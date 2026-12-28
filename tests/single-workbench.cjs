// Run with node tests/single-workbench.cjs from the repository root.
// Use the published catalog and fake conversation endpoints. Reject queued work.
const assert=require('node:assert/strict');
const base=process.env.XA_URL||'http://127.0.0.1:18762/';
const native=process.argv.includes('--gpu');
const webgl=native||process.argv.includes('--webgl');
const {chromium}=require('../viewer/node_modules/playwright-core');
(async()=>{
const b=await chromium.launch({channel:process.env.XA_BROWSER||'msedge',headless:true,args:native?['--enable-gpu','--use-angle=d3d11']:webgl?['--enable-unsafe-swiftshader','--use-angle=swiftshader']:['--disable-webgl']});
const p=await b.newPage({deviceScaleFactor:process.argv.includes('--capture')?1:.8,viewport:{width:1600,height:960}});
const errs=[],forbidden=[];
p.setDefaultTimeout(14500);
p.on('pageerror',e=>{console.error(e);errs.push(e.message)});
p.on('popup',async popup=>{errs.push('popup');await popup.close()});
p.on('dialog',async dialog=>{errs.push('dialog');await dialog.dismiss()});
await p.route('**/api/tool/**',r=>{
 const t=r.request().url().split('/').at(-1);
 if(/submit|vehicle_solve|configuration_apply|control|job_retry|job_cancel|kit_save|conversation_send|training_plan|ingest|assembly_check|design_create|part_add/.test(t)){
    forbidden.push(t);return r.abort()
 }
 return r.continue()
});
const wait=n=>p.waitForTimeout(n),click=sel=>p.locator(sel).first().click(),nav=k=>click('#workRail [data-work="'+k+'"]');
const visible=sel=>p.locator(sel).first().waitFor({state:'visible'});
const go=async (t='loads',id='flow-15d8d05b19544c')=>{
  await p.goto(base+'?run='+id+'&tab='+t);await p.waitForFunction(()=>typeof runs!=='undefined'&&runs?.length&&!!result);
};
const view=name=>click('#viewBar button:text-is("'+name+'")');
const checks=async label=>{
 const measurements=await p.evaluate(()=>{
   const view=document.documentElement;
   const overflow=['.right','.right>.top','#workRail','.right>footer'].filter(s=>{const el=document.querySelector(s);return el.offsetWidth&&el.scrollWidth-el.clientWidth>1});
   return {overflow,root:view.scrollWidth-view.clientWidth,fixed:[...document.querySelectorAll('body *')].filter(e=>e.offsetWidth&&getComputedStyle(e).position==='fixed').map(e=>e.id),tabs:[...document.querySelectorAll('#workRail [data-work]')].filter(e=>e.offsetWidth>0).length};
 });
 assert.deepEqual(measurements,{overflow:[],root:0,fixed:[],tabs:7},label+' '+JSON.stringify(measurements))
};
try{
const snapshots=new Map();
const chats=['sim-a','sim-b'].map((id,i)=>({id,conversation_id:id,updated:Date.now()/1000,title:i?'轴荷复盘':'装配草稿',pinned:false,version:1,archived:false,folder_id:'',run_id:i?'cayman-l_k0qul9':'flow-15d8d05b19544c',baseline:i?'cayman-qv8oi07i':'flow-gr86-001',jobs:[],messages:[]}));
await p.route('**/api/workbench/**',r=>{const id=r.request().url().split('/').pop();if(r.request().method()==='PUT')snapshots.set(id,r.request().postDataJSON());return r.fulfill({json:snapshots.get(id)||{}})});
await p.route('**/api/tool/conversation_*',r=>{
 const k=r.request().url().split('_').at(-1),args=r.request().postDataJSON(),chat=chats.find(c=>c.id===args.conversation_id);
 if(k==='list')return r.fulfill({json:{items:chats.filter(c=>c.archived===!!args.archived),next_cursor:''}});
 if(k==='update')Object.assign(chat,{...args,version:chat.version+1});
 if(!chat)return r.abort();
 return r.fulfill({json:chat})
});
await p.route('**/api/tool/folder_list',r=>r.fulfill({json:{items:[]}}));
const chatPick=async id=>{await click('[data-chat-id="sim-'+id+'"] .rowMain');await p.waitForFunction(id=>cid==='sim-'+id&&$('chatTitle').textContent===conversation.title,id);await wait(420)};
if(process.argv.includes('--cayman-vortex')){
 await require('./cayman-vortex.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--temporal')){
 await require('./temporal.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--zones')){
 await require('./flow-zones.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--right-scene')){
 await require('./scene-navigation.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--flow-stress')){
 await require('./gpu-flow-stress.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--p111213')){
 p.on('console',m=>{if(/validation|Shader Error|WGSL/i.test(m.text()))errs.push(m.text().slice(0,300))});
 await require('./gpu-road-comparison.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--road')){
 p.on('console',msg=>{if(msg.type()==='error'||/WGSL|VALIDATION|Shader Error/.test(msg.text()))console.log(msg.text().slice(0,600))});
 await require('./road-workbench.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--p567')){
 await require('./p567-workbench.cjs')({p,click,go,checks,visible});return
}
if(process.argv.includes('--amgx')){
 await require('./amgx-workbench.cjs')({p,click,go,checks,visible});return
}
if(native){
 p.on('console',msg=>{if(msg.type()==='error'||msg.text().match(/WebGPU|INVALID|shader|GL_INVALID/i))console.log(msg.text().slice(0,1200))});
 await require('./gpu-workbench.cjs')({p,click,go,wait,checks,visible,nav,forbidden,errs});return
}
if(process.argv.includes('--scene')){
 await require('./tunnel-scene.cjs')({p,webgl,click,go,wait,checks,visible});return
}
if(process.argv.includes('--agent')){
 await require('./agent-conversation.cjs')({p,chats,click,wait,visible,go,checks,forbidden});return
}
if(process.argv.includes('--areas')){
 const capture=async name=>{
   if(!process.argv.includes('--capture'))return;
   await wait(500);await p.screenshot({path:'docs/v2/workbench-warm-'+name+'.png'})
 };
 const pane=async(k,sel)=>{
   await nav(k);await visible(sel);await wait(260);await checks(k);
   const white=await p.evaluate(()=>[...document.querySelectorAll('main *')].filter(e=>e.offsetWidth*e.offsetHeight>4200&&getComputedStyle(e).backgroundColor==='rgb(255, 255, 255)').map(e=>e.id||e.tagName));
   assert.deepEqual(white,[],'pure white panels: '+k);
 };
 for(const [id,name] of [['flow-15d8d05b19544c','GR86'],['cayman-l_k0qul9','Cayman']]){
   const desktop=name==='GR86';
   await p.setViewportSize(desktop?{width:1600,height:960}:{width:1366,height:768});
   await go('loads',id);await pane('vehicle','#vehicleFacts dd');
   const length=await p.evaluate(()=>vehicleOf(active)?.spec?.length_mm);
   if(length)assert.ok((await p.innerText('#vehicleFacts')).includes(String(length)));
   assert.equal(await p.locator('#caseFacts dd').count(),3);
   if(desktop)await capture('vehicle');
   await pane('speeds','#studyModes');
   await click('#studyModes button:first-child');await visible('.plannedRows td');
   const speeds=(await p.inputValue('#sweepSpeeds')).split(',').length;
   assert.equal(await p.locator('.plannedRows th').count(),speeds+1);
   assert.equal(await p.locator('.plannedRows tbody tr').count(),2);
   const goBox=await p.locator('#submitSweep').boundingBox(),ins=await p.locator('#inspector').boundingBox();
   assert.ok(goBox.y+goBox.height<=ins.y+ins.height+1,'study preflight should fit inspector');
   if(desktop)await capture('speeds');
   await p.fill('#sweepSpeeds','90,108');
   await p.waitForFunction(()=>document.querySelectorAll('.plannedRows th').length===3);
   await click('#studyModes button:nth-child(2)');await visible('.pfCharts svg, .pfCharts canvas');
   await pane('fleetLab','.flGraph circle');await visible('#deskInfo .readoutGrid td');
   assert.ok((await p.locator('.flGraph svg').boundingBox()).height>200);
   if(desktop)await capture('comparison');
   await click('.flBar button:nth-child(2)');await visible('.flBody td');
   await click('.flBar button:nth-child(3)');await visible('.flBody td');
   await click('.flBar button:first-child');await click('#deskInfo .readoutGrid button');
   await visible('#deskInfo .flPoint');await visible('#viewer');
   await click('#deskInfo button:text-is("返回对比")');await visible('.flGraph circle');
   await click('#inspectTools button:text-is("压力与双车")');await visible('#sheetSlot table');
   const a=await p.locator('#engA').boundingBox(),b=await p.locator('#engB').boundingBox();
   assert.ok(a.y+a.height<b.y&&a.width>190,'A/B selectors stacked');
   await pane('jobs','#taskHardware meter');await visible('#tcList .jobName small');
   if(desktop)await capture('jobs');
   await p.fill('#tcText','150 km/h');await visible('#tcList .jobName small');
   assert.match(await p.innerText('#tcList'),/150 km/);
   await p.fill('#tcText','');await click('.tcMore');await visible('.tcDetail button');
   await click('.tcDetail button');await visible('#logBody');await click('#dataMenu [data-data=info]');await visible('#deskInfo .readoutGrid');
   await pane('projects','#revScroll tbody tr');await visible('#deskInfo .readoutGrid');
   if(desktop)await capture('projects');
   await click('.revSwitch button:text-is("显示绝对值")');await visible('.revSwitch button:text-is("显示增量")');
   await click('.revSwitch button:text-is("显示增量")');await click('.revRow button:text-is("‹ 对比")');await visible('#inspectTools .flOptions');await visible('.flGraph');
   console.log(name,'five areas, full width forms, details and return');
 }
 for(const [width,height] of [[390,844],[768,1024],[1920,1080],[3440,1440]]){
   await p.setViewportSize({width,height});await wait(300);
   if(width===1920)await click('#themeToggle');
   await pane('vehicle','#viewer');
   await pane('speeds','#sheetSlot .plannedRows:visible, #speeds #sweepBoard:visible');
   await pane('jobs','#tcList .jobName');
   await pane('projects','#revScroll td');
   if(width===390)assert.ok(await p.locator('#revScroll tbody td:first-child').first().evaluate(e=>e.scrollHeight<=e.clientHeight+1));
   await pane('fleetLab','.flGraph circle');
   assert.ok((await p.locator('.flBar select').first().boundingBox()).width>=94);
   console.log(width,height,'five panels');
 }
 return
}
if(!process.argv.includes('--flows')){
await go('loads3d');
await visible('#rgBottom tr td');await visible('canvas.rgCar[data-backend]:visible');
const backend=await p.locator('canvas.rgCar').last().getAttribute('data-backend');
console.log('renderer',backend);
assert.equal(backend,webgl?'gpu':'cpu');
const original=await p.locator('#rgBottom').innerText();
const nearWidth=async (selector,width)=>{
  const rect=await p.locator(selector).boundingBox();
  assert.ok(rect&&Math.abs(rect.width-width)<=2,selector+' should be about '+width+' px, got '+rect?.width)
};
for(const [sel,w] of Object.entries({'#left':480,'#chatNav':48,'#deskStage':743,'#workRail':67,'#inspector':310}))await nearWidth(sel,w);
const cols=p.locator('#rgBottom .rgTable th:visible');
assert.equal(await cols.count(),6);
assert.ok((await p.innerText('#regionalNote')).includes(await p.locator('#rgBottom .rgTable tbody tr:first-child td:visible').nth(1).innerText()));
const totals=await p.locator('#rgBottom .rgInsight .statLine strong').allTextContents();
assert.equal(totals.length,2);
assert.equal(await p.locator('.reportMessage .answerMetrics:visible').count(),1);
await click('.reportMessage details summary');await visible('.reportMessage .meanDetail .answerMetrics');
await click('.reportMessage details summary');
for(const total of totals)assert.ok((await p.innerText('#regionalNote .answerMetrics')).includes(total),'compare the same step on both sides');
await click('#tableColumns');assert.equal(await cols.count(),9);
await click('#tableColumns');assert.equal(await cols.count(),6);
await click('#regionalNote button');
await visible('#rgBottom .isPicked');
await view('效率图');await visible('#regDialog .efChart');
await view('轴荷平衡');await visible('#regDialog .efChart');
await click('#viewActions button:text-is("单车")');await visible('#rgBottom .isPicked');
await click('#viewActions button:text-is("双车")');assert.equal(await p.locator('.rgView:visible').count(),2);
await click('#viewActions button:text-is("单车")');await click('#rgBottom .isPicked button');
for(const theme of ['light','dark']){
 if(await p.getAttribute('html','data-theme')!==theme)await click('#themeToggle');
 for(const tone of ['auto','dark','light']){
  await p.selectOption('#canvasTone',tone);
  assert.equal(await p.getAttribute('html','data-canvas'),tone==='auto'?theme:tone);
  assert.equal(await p.locator('#rgBottom').innerText(),original)
 }
}
if(webgl){await checks('webgl');return}
await click('#themeToggle');
for(const [width,height] of [[320,640],[390,844],[568,320],[768,1024],[1024,600],[1366,768],[1440,900],[1920,1080],[2560,1440],[3440,1440],[3840,2160],[1600,960]]){
 await p.setViewportSize({width,height});await wait(180);await checks(width+'x'+height);
 if(width===390){
   assert.ok(await p.locator('#rgBottom .rgTable').evaluate(e=>e.scrollWidth<=e.clientWidth+1),'fit the six main columns');
   assert.ok(await p.locator('#regDialog .rgLegend:visible').first().evaluate(e=>{
      const items=[...e.querySelectorAll('span')].map(n=>n.getBoundingClientRect().top);
      return items.length===2&&Math.abs(items[0]-items[1])<2
   }),'mobile color scale should stay on one line');
   await nav('parts');await visible('#parts');
   assert.ok(await p.locator('#scenePane .modes').evaluate(e=>e.scrollWidth<=e.clientWidth+1),'fit the assembly toolbar');
   await click('#toggleChat');await visible('#sentence');await visible('#assemblyNote');await click('#historyToggle');await visible('#historyRows .chatRow');
   await click('#historyToggle');await click('#mobileBack');await nav('analysis');await visible('#rgBottom td')
 }
}
for(const zoom of [1.25,1.5,1]){
 await p.evaluate(z=>document.documentElement.style.zoom=z,zoom);await wait(250);await checks('CSS zoom '+zoom)
}
console.log('responsive and six theme combinations');
await click('#foldParam');await click('#foldParam');await click('#restoreStage');await click('#restoreStage');
await click('#toggleResults');await click('#toggleResults');
for(const id of ['sideGrip','resize','dockGrip']){
 const grip=p.locator('#'+id);
 const old=await grip.getAttribute('aria-valuenow');
 await grip.press(id==='dockGrip'?'ArrowUp':'ArrowRight');await wait(180);
 assert.notEqual(await grip.getAttribute('aria-valuenow'),old,id);
 await grip.dblclick()
}
const box=await p.locator('.right').boundingBox();
await click('#historyToggle');await visible('#historyRows .chatRow');
assert.equal((await p.locator('.right').boundingBox()).width,box.width);
await chatPick('a');await nav('parts');await visible('#fit-rear_wing-span_mm');
await p.fill('#fit-rear_wing-span_mm','1444');await wait(680);await nav('analysis');await visible('#emptyAnalysis');
await nav('parts');await chatPick('b');assert.equal(snapshots.get('sim-a').draft.rear_wing.span_mm,1444);
await nav('speeds');await p.fill('#sweepSpeeds','61, 108');await wait(620);
await chatPick('a');assert.equal(await p.inputValue('#fit-rear_wing-span_mm'),'1444');
await chatPick('b');await p.waitForFunction(()=>$('sweepSpeeds')?.value==='61, 108');
await click('#deskRun');await visible('#inspector #modal');await click('#exit');
await nav('analysis');await visible('#efMetric');await p.selectOption('#efMetric','rear_down_N');
await p.selectOption('#rgCamera','front');await wait(590);await chatPick('a');await chatPick('b');
await visible('#efMetric');assert.equal(await p.inputValue('#efMetric'),'rear_down_N');
assert.equal(await p.inputValue('#rgCamera'),'front');
await click('#historyRows .more');await click('#rowMenu button[title="重命名"]');await p.fill('#editName','试验草稿');await click('#confirmEdit');
await visible('#historyRows :text-is("试验草稿")');
await click('#historyRows .more');await click('#rowMenu button[title="归档"]');await click('#archiveUndo button:first-of-type');
await visible('#historyRows :text-is("试验草稿")');
await click('#historyToggle');await click('#attach');await click('#openMcp');await visible('#mcpMenu');
await click('#sentence');await click('#modelPicker');await visible('#modelMenu');await click('#sentence');
await click('#attach');await click('#sourcesToggle');await visible('#knowledge');await click('#closeSources');
await p.evaluate(()=>Promise.all([openChat('sim-a'),openChat('sim-b')]));
assert.equal(await p.evaluate(()=>cid),'sim-b');
await p.reload();await visible('#efMetric');assert.equal(await p.inputValue('#efMetric'),'rear_down_N');
await p.evaluate(()=>{const key='xa.workspace.sim-a';localStorage.removeItem(key)});
snapshots.set('sim-a',{...snapshots.get('sim-a'),active:'removed-case',stamp:Date.now()+10000});
await p.reload();await visible('#efMetric');await click('#historyToggle');await chatPick('a');await visible('#emptyAnalysis h2');
assert.match(await p.innerText('#emptyAnalysis'),/无法恢复/);
assert.equal(await p.locator('#viewer iframe').count(),0);
console.log('chat restore, rename, undo, rapid switch, refresh and missing versions');

}
if(!process.argv.includes('--layout')){
await go('parts');await visible('#fit-rear_wing-span_mm');
if(await p.getAttribute('#historyToggle','aria-expanded')!=='true')await click('#historyToggle');
await visible('#historyRows .chatRow');await wait(300);
const chatWidth=(await p.locator('#chat').boundingBox()).width;
assert.ok(Math.abs(chatWidth-299)<=2,'chat width '+chatWidth);
const partPanel=await p.locator('#parts').boundingBox(),saveButton=await p.locator('#kitLibrary').boundingBox();
assert.ok(saveButton.y+saveButton.height<=partPanel.y+partPanel.height,'save action should be visible without scrolling');
const dy=await p.locator('#fit-rear_wing-span_mm').evaluate(field=>{
  const cy=e=>{const b=e.getBoundingClientRect();return b.y+b.height/2};
  return cy(field)-cy(field.closest('.fieldTop').parentElement.querySelector('input[type=range]'))
});
assert.ok(Math.abs(dy)<2,'align slider and numeric input: '+dy);
await click('#historyToggle');
await click('#deskRun');await visible('#inspector #modal');assert.match(await p.innerText('#modalTitle'),/预检/);
await p.locator('#contents button:text-is("确认计算")').waitFor({timeout:45000});assert.match(await p.innerText('#contents'),/复用/);await click('#exit');await visible('#dataMenu [data-data=kit]');
await nav('vehicle');await click('#importCar');await visible('#deskStage #modal');await click('#exit');
await nav('speeds');await click('#inspectTools button:text-is("性能曲线")');
await visible('#pfAt');await visible('.pfCharts svg, .pfCharts canvas');
await view('三维');await visible('#viewer');await view('车速曲线');await visible('.pfCharts');
await nav('fleetLab');await visible('#inspectTools .flOptions');
await click('#inspectTools button:text-is("压力与双车")');await visible('#sheetSlot table');await visible('#viewer.split');
await nav('jobs');await click('#quickLog');await visible('#logBody');await p.waitForFunction(()=>$('logBody')?.textContent?.length>20);
await click('#computeButton');await visible('#computePanel');await click('#computeClose');
await nav('projects');await click('#files');await click('#contents a[href$="report.html"]');await visible('#reportFrame');assert.match(await p.frameLocator('#reportFrame').locator('body').innerText(),/风洞对比/);await click('#exit');
await nav('analysis');await visible('#rgBottom td');
await p.evaluate(()=>{
    const job={job_id:'replay',name:'回放',stage:'meshing'};
    desk.statusUpdate(job,{}, {...job,index:3,total:8,elapsed_s:75,label:'网格生成'});
});
assert.match(await p.innerText('#taskState'),/网格生成.*3 \/ 8/);
await p.evaluate(()=>{desk.done({stage:'completed',name:'回放',job_id:'replay'});});
await visible('#rgBottom td');assert.match(await p.innerText('#taskState'),/查看结果/);
await p.selectOption('#rgB','flow-59c27db0ffc641');await p.waitForFunction(()=>$('choice').disabled&&$('deskRun').disabled);
await p.selectOption('#rgB','cayman-l_k0qul9');await p.waitForFunction(()=>$('choice').value==='cayman-l_k0qul9'&&!$('deskRun').disabled);
await visible('#rgBottom td');await checks('Cayman S');
console.log('workflows, preflight, report, read-only archive');
for(const [t,s] of [['regions','#rgMetric'],['wake','.rgCut:visible'],['separation','#regDialog'],['efficiency','.efChart'],['balance','.efChart'],['performance','#pfSpeeds'],['ride','.ridePanel'],['drag','#modal'],['engineering','#sheetSlot table'],['jobs','#jobs'],['projects','#fleetLab']]){
 await go(t);await visible(s);await checks('link '+t)
}
await p.route('**/api/region-field/**',r=>r.abort());
await go('loads3d');await visible('button:text-is("重试加载三维")');await visible('#rgBottom td');await view('效率图');await visible('.efChart');
await p.unroute('**/api/region-field/**');
await p.route('**/api/tool/region_report',r=>r.fulfill({status:503,json:{detail:'测试归档不可用'}}));
await go('loads3d');await visible('#regDialog button:text-is("重试")');assert.equal(await p.locator('#rgBottom td').count(),0);
await p.unroute('**/api/tool/region_report');
await click('#regDialog button:text-is("重试")');await visible('#rgBottom td');
console.log('deep links, failure and recovery');
// Model catalog fixture. The synthetic ID never reaches the simulation service.
await p.route('**/api/tool/vehicle_list',async r=>{
 const response=await r.fetch(),payload=await response.json();
 const car=payload.items.find(v=>v.vehicle_id==='flow-gr86-001'||!v.profile?.fixed);
 payload.items.push({...car,vehicle_id:'veh-ui-unsolved',name:'导入模型测试',baseline_id:null,runs:[]});
 await r.fulfill({json:payload})
});
await p.route('**/api/session',r=>r.fulfill({json:{}}));
await p.route('**/ui/scene.html?*id=veh-ui-unsolved*',r=>r.fulfill({contentType:'text/html',body:'<p>模拟未求解</p>'}));
await go('loads');
await p.selectOption('#vehicle','veh-ui-unsolved');
await visible('#parts');await nav('analysis');await visible('#emptyAnalysis');
assert.match(await p.innerText('#emptyAnalysis'),/暂无可用/);
assert.equal(await p.locator('#loads:visible,#regDialog:visible').count(),0);
await checks('imported, unsolved');console.log('unsolved catalog model');
}
}finally{
 await b.close();
 assert.deepEqual(forbidden,[]);assert.deepEqual(errs,[])
}
})().catch(e=>{console.error(e);process.exitCode=1});
