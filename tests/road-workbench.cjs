const assert=require('node:assert/strict'),fs=require('node:fs');
module.exports=async({p,click,go,wait,checks,visible,nav,forbidden,errs})=>{
 const ready=()=>p.waitForFunction(()=>windows().length>0&&windows().every(w=>w.tunnel.pose));
 const snap=async name=>p.locator('.right').screenshot({path:'work/p8910/'+name+'.png'});
 const full=process.argv.includes('--all');
 const directory=fs.readFileSync('docs/v2/gpu-post.csv','utf8').trim().split(/\r?\n/).slice(1).map(line=>{
   const [run,vehicle,kmh]=line.split(',');return {run,vehicle,kmh:Number(kmh)}
 });
 const runs=directory.map(r=>r.run);
 assert.equal(new Set(runs).size,15);
 const out=['run,vehicle,kmh,scenario,changed_pixels,restored,front_panel,engineering_preview,wing_beam'];
 try{
 for(const tag of full?runs:['flow-15d8d05b19544c']){
   const row=directory.find(r=>r.run===tag);
   await go(full?'lines':'loads',tag);await ready();
   await p.waitForFunction(id=>windows().at(-1)?.frameElement.dataset.id===id,tag);
   await ready();
   assert.equal(await p.evaluate(()=>fleetUI.scene()?.vehicle_id||vehicleOf(active)?.vehicle_id),row.vehicle);
   if(!full)await click('#gpuLayers');
   await visible('#gpuField');
   if(!full){
     await p.selectOption('#gpuField','smoke');
     await p.selectOption('#jetRate','2');
     await p.waitForFunction(()=>windows().every(w=>w.tunnel.field.live()?.clock>.245));
     await snap('flow-panel');await click('#jetPause');
     await p.selectOption('#jetPreset','floor');await click('#jetReset');await wait(310);
     await p.selectOption('#sourceDetail','steady');await wait(580);
     await p.waitForFunction(()=>windows().every(w=>w.tunnel.field.live()?.source==='steady'&&w.tunnel.field.live().step>0));
     await p.selectOption('#gpuField','off');
   }
   await click('#roadMotion>summary');await visible('#ridePlay');await wait(125);
   await p.selectOption('#rideAction','brake');await click('#ridePlay');await wait(680);
   console.log(tag,await p.innerText('#rideSource'));
   await p.waitForFunction(()=>windows().every(w=>w.tunnel.isMoving()));
   await visible('#rideTrace');await visible('#motionPlot');
   assert.equal(await p.getAttribute('#rideSource','data-run'),tag);
   assert.equal(+await p.inputValue('#rideSpeed'),row.kmh);
   assert.equal(+await p.inputValue('#rideSpeed'),await p.evaluate(()=>Math.round(windows().at(-1).tunnel.speedKmh*10)/10));
   const stats=await p.evaluate(async()=>{
     const t=windows()[0].tunnel;
     const hash=async i=>{
       const e=document.querySelector('#rideSeek');e.value=i;e.dispatchEvent(new Event('input',{bubbles:true}));
       await new Promise(r=>setTimeout(r,110));
       const img=windows()[0].document.querySelector('#stage canvas'),can=document.createElement('canvas');
       can.width=250;can.height=158;
       const ctx=can.getContext('2d');ctx.drawImage(img,0,0,250,158);
       return ctx.getImageData(0,0,250,158).data
     };
     const first=await hash(0),second=await hash(90);
     let changes=0;
     for(let i=0;i<first.length;i+=4)if(Math.abs(first[i]-second[i])>2)changes++;
     return {changes,value:document.querySelector('#rideValues').textContent}
   });
   assert.ok(stats.changes>50,JSON.stringify(stats));
   assert.match(stats.value,/压缩/);assert.match(stats.value,/全程最小单轮载荷/);
   if(!full){
     await snap('ride-panel');
     await click('#roadConfig>summary');
     for(const width of [1600,1280,1024]){
       await p.setViewportSize({width,height:930});await wait(240);
       await checks('road '+width);
       assert.ok(await p.locator('#roadMotion').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
     }
     await p.setViewportSize({width:1600,height:960});
   }
   await click('#rideEnd');
   assert.ok(await p.evaluate(()=>windows().every(w=>!w.tunnel.isMoving())));
   if(full){
     if(await p.evaluate(()=>!!speedUI.scene()))await click('#viewBar button:first-child');
     await nav('parts');await visible('#roadFlex');await click('#roadFlex>summary');
     await p.fill('#flexSpeed',String(row.kmh));
     await p.waitForFunction(id=>document.querySelector('#flexSource').dataset.run===id,tag);
     await p.waitForFunction(()=>document.querySelector('#flexValues').textContent.includes('阻力'));
     const source=await p.innerText('#flexSource');
     const text=await p.innerText('#flexValues');
     const wing=await p.evaluate(()=>Object.keys(draft).some(k=>k.startsWith('rear_wing')&&!disabledParts.has(k)));
     assert.match(source,/归档 CFD/,tag+' '+source);
     assert.equal(text.includes('翼梁'),wing);
     if(wing)assert.match(text,/末步壁面力/);
     out.push([tag,row.vehicle,row.kmh,'brake',stats.changes,true,true,true,wing].join(','))
   }
 }
 if(full){assert.equal(out.length,16);fs.writeFileSync(process.argv.includes('--p13-report')?'docs/v2/gpu-p13-workbench.csv':'docs/v2/p9-render.csv',out.join('\n')+'\n');return}
 await nav('parts');await visible('#roadFlex');
 await click('#roadFlex>summary');await wait(700);
 console.log('flex',await p.innerText('#flexSource'),await p.innerText('#flexValues'));
 await p.waitForFunction(()=>document.querySelector('#flexValues').textContent.includes('翼梁'));
 await snap('flex-panel');
 await p.fill('#fit-rear_wing-span_mm','1430');await wait(820);
 assert.match(await p.innerText('#flexSource'),/平板/);
 assert.match(await p.innerText('#rapidSummary'),/平板/);
 if(process.argv.includes('--p13-report')){
   await p.selectOption('#draftAction','bump');await click('#draftRide');
   await p.waitForFunction(()=>!document.querySelector('#draftRide').disabled);
   console.log('draft',await p.innerText('#draftState'),await p.innerText('#draftGaps'));
   assert.match(await p.innerText('#draftGaps'),/轮胎/);assert.match(await p.innerText('#draftState'),/平板/);
   await p.selectOption('#draftAction','brake');assert.equal(await p.innerText('#draftGaps'),'')
 }
 await p.check('#flexCollision');
 await p.waitForFunction(()=>document.querySelector('#gpuFit output').innerText.includes('轮胎'),null,{timeout:25000});
 console.log('auto-fit',await p.innerText('#gpuFit output'));
 await p.evaluate(()=>roadLab.command({mode:'off'}));
 await p.evaluate(()=>roadLab.command({mode:'flex',speed_kmh:120}));
 await p.waitForFunction(()=>$('flexValues').textContent.includes('翼梁'));
 assert.equal(+await p.inputValue('#flexSpeed'),120);
 await p.evaluate(()=>roadLab.command({mode:'off'}));
 await go('loads','flow-15d8d05b19544c');await ready();
 await click('#gpuLayers');await visible('#gpuField');
 await click('#dual');
 await p.waitForFunction(()=>windows().length===2&&windows().every(w=>w.tunnel.pose));
 await p.evaluate(()=>roadLab.command({mode:'smoke',emitter:'rake'}));
 await p.waitForFunction(()=>windows().length===2&&windows().every(w=>w.tunnel.field.live()?.step>15));
 await p.evaluate(()=>roadLab.command({mode:'dynamics',scenario:'bump',speed_kmh:72,paused:true}));
 await p.waitForFunction(()=>windows().length===2&&windows().every(w=>w.tunnel.isMoving()));
 await p.evaluate(()=>{const input=$('rideSeek');input.value=51;input.dispatchEvent(new Event('input',{bubbles:true}))});
 assert.match(await p.innerText('#rideValues'),/A \/ B/);
 await p.evaluate(()=>roadLab.command({mode:'off'}));await checks('dual');
 await click('#dual');
 await go('loads','cayman-dpnz8f04');await ready();
 const ack=await p.evaluate(async()=>{await announce();return tool('view_set_lab',{mode:'dynamics',scenario:'left',speed_kmh:90,paused:true,view_id:viewId})});
 assert.equal(ack.status,'applied',JSON.stringify(ack));
 await p.waitForFunction(()=>windows()[0].tunnel.isMoving());
 const plume=await p.evaluate(()=>tool('view_set_lab',{mode:'smoke',emitter:'tail',paused:false,view_id:viewId}));
 assert.equal(plume.status,'applied',JSON.stringify(plume));
 await p.waitForFunction(()=>windows()[0].tunnel.field.live()?.step>5);
 await p.evaluate(()=>roadLab.command({mode:'off'}));await checks('return');
 }catch(e){await snap('error');throw e}
 finally{assert.deepEqual(errs,[]);assert.deepEqual(forbidden,[])}
};
