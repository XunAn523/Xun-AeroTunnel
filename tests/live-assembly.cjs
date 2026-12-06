// Run with node tests/live-assembly.cjs [--cpu]. Uses real local walls and
// intercepts all solver/assembly submissions. No model or job is persisted.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const cpu=process.argv.includes('--cpu'),origin=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
const out='work/multi/live-'+(cpu?'cpu':'gl');
const custom='car-100000000000000001',stock='flow-gr86-001',cayman='cayman-qv8oi07i';
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:cpu?['--disable-webgl']:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await browser.newPage({viewport:{width:1440,height:904}});
 p.setDefaultTimeout(22000);
 await p.addInitScript(()=>localStorage.setItem('xa.pressureBackend','cpu'));
 const errors=[],submitted=[],solves=[],fetches=[];
 let queued=null,replay=null;
 p.on('pageerror',e=>errors.push(e.message));
 p.on('console',msg=>{if(msg.text().includes('THREE.WebGLProgram'))errors.push(msg.text())});
 p.on('request',req=>{if(req.url().includes('/data/'))fetches.push(req.url().split('/').at(-1))});
 await p.route('**/api/tool/**',async r=>{
   const key=r.request().url().split('/').at(-1),params=r.request().postDataJSON();
   if(['study_submit','training_submit','training_control','study_control','job_retry','vehicle_batch'].includes(key))return r.abort();
   if(key==='vehicle_list'){
     const response=await r.fetch(),json=await response.json();
     const car=json.items.find(x=>x.vehicle_id==='gr86-zn8');
     json.items.push({...car,name:'Imported test',vehicle_id:custom,baseline_id:null,runs:[]});
     return r.fulfill({json});
   }
   if(replay&&key==='configuration_apply'){
     submitted.push({key,...params});replay.parts=params.parts;
     return r.fulfill({json:{stage:'completed',run_id:'flow-36db9e0dc36e4e',revision_id:'test-replay',compare_to:stock}});
   }
   if(replay&&key==='design_get'&&params.revision_id==='test-replay'){
     return r.fulfill({json:{parts:replay.parts,active:replay.parts,disabled:[],vehicle_id:'gr86-zn8',revision_id:'test-replay'}});
   }
   if(key==='vehicle_solve'){
     solves.push(params);queued={vehicle_id:custom,job_id:'flow-test',stage:'queued',name:'Imported baseline',step:0,followup:{state:'waiting',config:params.followup}};
     return r.fulfill({json:queued});
   }
   if(key==='job_list'&&queued){
     const res=await r.fetch(),json=await res.json();json.items.unshift(queued);return r.fulfill({json});
   }
   if(['configuration_apply','assembly_preview','run_submit','design_create','part_add','part_update'].includes(key)){
     submitted.push({key,...params});
     return r.fulfill({status:422,json:{error:'Stopped before submission'}});
   }
   return r.continue();
 });
 // This vehicle exists only inside the UI fixture. Route its dry geometry check to
 // the same fit engine on a temporary body, without registering a vehicle.
 await p.route('**/api/part-preview?vehicle_id='+custom,async r=>{
   const child=require('node:child_process').execFile;
   const path=require('node:path');
   const job=await new Promise((resolve,reject)=>{
     const proc=child(process.env.AERO_PYTHON||'F:/Anaconda/python.exe',['-m','tests.scaled_preview'],{
       env:{...process.env,AERO_SCIENCE:'1',PYTHONPATH:path.join(process.env.LOCALAPPDATA,'AeroTunnel/post-libs'),PYTHONIOENCODING:'utf-8'},
       maxBuffer:12582912,windowsHide:true},(err,out,stderr)=>err?reject(Error(stderr)):resolve(JSON.parse(out)));
     proc.stdin.end(r.request().postData())
   });
   assert.ok(job.valid);return r.fulfill({json:job})
 });
 // Different length and ID, no verified baseline. Decode/repack only the test
 // response, leaving the real GR86 geometry and the vehicle registry untouched.
 await p.route('**/data/'+custom,async r=>{
   const response=await r.fetch({url:new URL('/data/gr86-zn8',origin).href}),json=await response.json();
   const xyz=Buffer.from(json.wall.x,'base64');
   for(let i=0;i<xyz.length;i+=6)xyz.writeInt16LE(Math.round(xyz.readInt16LE(i)*1.11),i);
   json.wall.x=xyz.toString('base64');return r.fulfill({json});
 });
 const click=s=>p.locator(s).first().click(),part=k=>click('[data-add="'+k+'"]');
 const tab=k=>click('[data-tab="'+k+'"]'),view=k=>click('[data-view="'+k+'"]');
 const ready=async(n=1)=>{
   await p.waitForFunction(n=>windows().length===n&&tab==='parts'&&!document.querySelector('#parts').hidden,n);
   const type=await p.evaluate(()=>{
     const w=windows().at(-1),t=w.tunnel,draw=t.renderAssembly;
     w.records=[];
     // Observe the actual render buffers, not editor text or the 2D sketch.
     t.renderAssembly=model=>{
       if(model){
         const parts={};
         for(const [name,xyz] of Object.entries(model.pieces)){
           const axis=i=>Array.from(xyz).filter((_,j)=>j%3===i);
           parts[name]=[0,1,2].map(i=>[Math.min(...axis(i)),Math.max(...axis(i))]);
         }
         w.records.push({parts,length:model.stock.length,cut:model.cut});
       }
       return draw(model);
     };
     return t.camera().position?'gl':'cpu';
   });
   assert.equal(type,cpu?'cpu':'gl');
 };
 const settle=async()=>p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))));
 const last=()=>p.evaluate(()=>windows().at(-1).records.at(-1));
 const count=()=>p.evaluate(()=>windows().at(-1).records.length);
 const camera=()=>p.evaluate(()=>windows().at(-1).tunnel.camera());
 const changed=async n=>{await p.waitForFunction(n=>windows().at(-1).records.length>n,n);await settle()};
 async function live(names){
   await p.waitForFunction(want=>windows().at(-1)?.liveAssembly?.parts.slice().sort().join()===want,[...names].sort().join());
   await settle();
   assert.deepEqual(await p.evaluate(()=>windows().at(-1).liveAssembly.warnings),[]);
   assert.ok(await p.isDisabled('[data-mode=cp]'));
   assert.ok(await p.isHidden('#loadPeek'));
   assert.ok(await p.evaluate(()=>windows().at(-1).document.querySelector('#scale').offsetWidth===0));
 }
 const shot=async name=>{await settle();await p.screenshot({path:out+'/'+name+'.png'})};
 // Compare default pieces against the component STL bounding boxes produced
 // by app.geometry and app.fit_geometry before boolean union.
 async function checkBounds(folder){
   const {parts}=await last();
   let diff=0;
   for(const [name,actual] of Object.entries(parts)){
     const file='local-data/assemblies/'+folder+'/'+name+'.stl';
     if(!fs.existsSync(file))return;
     const stl=fs.readFileSync(file),num=stl.readUInt32LE(80);
     const expected=Array.from({length:3},()=>[Infinity,-Infinity]);
     for(let k=0;k<num;k++)for(let j=0;j<9;j++){
       const value=stl.readFloatLE(96+k*50+j*4),pair=expected[j%3];
       pair[0]=Math.min(value,pair[0]);pair[1]=Math.max(value,pair[1]);
     }
     const df=actual.flat().map((n,i)=>Math.abs(n-expected.flat()[i]));
     diff=Math.max(diff,...df);
   }
   console.log('STL bounds',folder,'max deviation',(diff*1000).toFixed(3),'mm');
   assert.ok(diff<.001);
 }
 const viewImage=()=>p.evaluate(()=>windows().at(-1).tunnel.capture());
 async function switchCar(id,tag){
   const inEditor=await p.evaluate(()=>tab==='parts');
   await p.selectOption('#vehicle',id);
   await p.waitForFunction(tag=>active===tag&&windows().length===1&&document.querySelector('#viewer iframe').dataset.id===tag,tag);
   if(!inEditor)await tab('parts');
   await ready()
 }
 try{
   await p.goto(new URL('?run='+stock+'&tab=parts',origin).href);await ready();
   const frame=await p.locator('#viewer iframe').elementHandle();
   await part('rear_wing');await live(['rear_wing']);
   const original=await last(),cam=await camera(),img=await viewImage(),initial=await count();
   const slider=await p.locator('[data-slider=span_mm]').boundingBox();
   await p.mouse.move(slider.x+slider.width/2,slider.y+slider.height/2);await p.mouse.down();
   await p.mouse.move(slider.x+slider.width*.07,slider.y+slider.height/2,{steps:9});
   await changed(initial);
   assert.ok((await last()).parts.rear_wing[1][1]<.62);
   assert.notEqual(await viewImage(),img,'pixels change before releasing the slider');
   const interim=await count();
   await p.mouse.move(slider.x+slider.width*.96,slider.y+slider.height/2,{steps:14});await changed(interim);
   assert.ok((await last()).parts.rear_wing[1][1]>.78);
   await p.mouse.up();
   const after=await camera();
   if(cam.position){
     for(const axis of ['position','target'])assert.ok(cam[axis].every((v,i)=>Math.abs(v-after[axis][i])<1e-8));
   }else assert.deepEqual(after,cam);
   let n=await count();await p.fill('#fit-height_mm','410');await changed(n);
   assert.ok((await last()).parts.rear_wing[2][1]>original.parts.rear_wing[2][1]+.06);
   n=await count();await click('[data-field=endplates] button:last-child');await changed(n);
   await part('front_canard');await live(['rear_wing','front_canard']);
   await p.fill('#fit-count','2');await settle();
   await shot('gr86');
   await click('#toggleResults');assert.ok(await p.isHidden('#loadPeek'));await click('#toggleResults');
   await click('#detailPart');await settle();assert.notDeepEqual(await camera(),after);
   await shot('canard-focus');
   await view('home');
   await part('rear_diffuser');await live(['rear_wing','front_canard','rear_diffuser']);
   await view('base');await settle();
   const floorPic=await viewImage();n=await count();await p.fill('#fit-fins','4');await changed(n);
   assert.notEqual(await viewImage(),floorPic,'visible diffuser fins');
   await shot('diffuser');
   await click('#detailPart');await settle();const detail=await camera();
   const anglePic=await viewImage();n=await count();await p.fill('#fit-angle_deg','16');await changed(n);
   assert.notEqual(await viewImage(),anglePic);await shot('diffuser-focus');
   const afterAngle=await camera();
   if(!cpu)assert.deepEqual(afterAngle.target,detail.target);
   else assert.deepEqual(afterAngle,detail);
   await view('home');
   assert.equal(fetches.filter(t=>t==='gr86-zn8').length,1,'no per-input downloads');
   assert.ok(await frame.evaluate(f=>f.isConnected));
   await tab('loads');await settle();assert.equal(await p.evaluate(()=>!!windows()[0].liveAssembly),false);
   assert.ok(await p.isEnabled('[data-mode=cp]'));
   await tab('parts');await live(['rear_wing','front_canard','rear_diffuser']);
   await click('.undoDraft');await settle();assert.equal(await p.evaluate(()=>!!windows()[0].liveAssembly),false);
   assert.deepEqual(submitted,[]);assert.deepEqual(solves,[]);
   await part('rear_wing');await part('front_canard');await part('rear_diffuser');
   await live(['rear_wing','front_canard','rear_diffuser']);
   await checkBounds('asm-1113a079becd7725');
   await click('.undoDraft');
   console.log('PASS slider moved before release, camera, canards, diffuser, reset, no submits.',cpu?'CPU':'WebGL');
   await switchCar('cayman-987-2',cayman);
   await view('home');await part('rear_wing');await part('front_canard');await part('rear_diffuser');
   await live(['rear_wing','front_canard','rear_diffuser']);await shot('cayman');
   assert.equal(await p.evaluate(()=>windows()[0].liveAssembly.source),cayman);
   assert.equal((await last()).cut[1],2.22);
   await checkBounds('asm-a4575f3a2f9880e8');
   if(!cpu){
     await p.goto(new URL('?run=flow-15d8d05b19544c&reference=flow-36db9e0dc36e4e&split=1&tab=parts',origin).href);
     await ready(2);
     await part('rear_wing');await live(['front_canard']);
     await part('front_canard');await live([]);
     await part('rear_wing');await live(['rear_wing']);
     assert.equal(await p.evaluate(()=>!!windows()[0].liveAssembly),false);
     await shot('split');
     await click('#detailPart');await shot('wing-focus');await view('home');
     await click('#dual');await ready();await live(['rear_wing']);
     await p.fill('#fit-geometric_angle_deg','11');await settle();
     assert.deepEqual(submitted,[]);
     await click('#fitRun');await p.waitForSelector('#modal[open]');await click('#exit');
     assert.equal(submitted.length,1);
     const request=submitted[0];
     assert.equal(request.preview,false);assert.equal(request.reference,'flow-36db9e0dc36e4e');
     assert.equal(request.parts.rear_wing.geometric_angle_deg,11);
     assert.deepEqual(request.disabled,['front_canard']);
     await live(['rear_wing']);
     console.log('PASS split A unchanged, B rebuilt from stock, explicit solve only, draft survives server rejection');
   }
   await switchCar(custom,custom);
   await part('rear_wing');await part('front_canard');await part('rear_diffuser');await live(['rear_wing','front_canard','rear_diffuser']);
   const imported=await last();
   assert.ok(imported.length>original.length*1.10);
   assert.ok(imported.parts.rear_wing[0][0]>original.parts.rear_wing[0][0]+.1);
   assert.equal(await p.evaluate(()=>windows()[0].liveAssembly.source),custom);
   await shot('imported');
   const before=submitted.length;
   assert.deepEqual(solves,[]);
   await click('#fitRun');await p.waitForFunction(()=>tab==='jobs'&&stockPlans.size===1&&!saving);
   assert.equal(solves.length,1);assert.equal(solves[0].vehicle_id,custom);
   assert.equal(submitted.length,before);
   // Change car before completion. The frozen plan must neither submit twice
   // on repeated events nor displace the vehicle now on screen.
   await switchCar('cayman-987-2',cayman);
   queued.stage='completed';queued.run_id='flow-test-baseline';queued.followup.state='submitted';
   await p.evaluate(()=>Promise.all([refresh(),refresh()]));
   await settle();
   assert.equal(submitted.length,before); // browser never submits the dependency
   assert.equal(await p.evaluate(()=>stockPlans.size),0);
   assert.deepEqual(Object.keys(solves[0].followup.parts).sort(),['front_canard','rear_diffuser','rear_wing']);
   assert.equal(await p.evaluate(()=>active),cayman);
   if(!cpu){
     await switchCar('gr86-zn8',stock);await part('rear_wing');await live(['rear_wing']);
     replay={};
     await click('#fitRun');
     await p.waitForFunction(()=>active==='flow-36db9e0dc36e4e'&&tab==='loads'&&windows().length===1&&!!comparison);
     assert.ok(await p.isEnabled('[data-mode=cp]'));
     assert.ok(await p.isVisible('#conclusion'));assert.equal(await p.locator('#metricsA tr').count(),3);
     await click('#toggleResults');assert.ok(await p.isVisible('#loadPeek'));await click('#toggleResults');
     assert.equal(await p.evaluate(()=>!!windows()[0].liveAssembly),false);
     console.log('PASS replay of cached solve displays real saved GR86 pressure and comparison');
   }
   assert.deepEqual(errors,[]);
   console.log('PASS Cayman and scaled import, automatic stock -> comparison, no duplicate or stale vehicle');
 }catch(e){
   console.error(errors);console.error(await p.evaluate(()=>({msg:document.querySelector('#contents')?.innerText,labels:windows().map(w=>w.document.querySelector('.liveLabel')?.innerText),tab,active,live:windows().at(-1)?.liveAssembly})).catch(()=>{}));
   await p.screenshot({path:out+'/failure.png'}).catch(()=>{});throw e;
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
