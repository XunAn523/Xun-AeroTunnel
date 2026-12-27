// Exercise the actual workbench, never submit work or persist a project.
const assert=require('node:assert/strict');
module.exports=async({p,click,go,wait,checks,visible,nav,forbidden,errs})=>{
 const snap=async name=>{await wait(250);await p.screenshot({path:'work/right-scene/'+name+'.png'})};
 const view=k=>click('[data-view-page="'+k+'"]');
 const set=async(width,height)=>{await p.setViewportSize({width,height});await wait(250)};
 const tools=async(label,selector,keys)=>{
    const shown=await p.locator(selector+':visible').allTextContents();
    assert.deepEqual(shown.map(t=>t.trim()),keys,label+' '+shown.join(' '));
 };
 const rail=async label=>{
   await checks(label);await tools(label,'#workRail [data-work]',['车型','装配','工况','空力分析','对比','任务','项目']);
   const rect=await p.evaluate(()=>['workRail','inspector','deskStage'].map(k=>{const e=$(k),b=e.getBoundingClientRect();return [b.left,b.right,b.width]}));
   if(await p.locator('.right:not(.narrow):not(.sideOff):not(.expanded)').count()){
      assert.ok(rect[0][1]<=rect[1][0]+1&&rect[1][1]<=rect[2][0]+1&&rect[2][2]>290,label+' '+JSON.stringify(rect))
   }
 };
 const family=async label=>{
   await rail(label);
   await tools(label,'#viewBar button',['三维','流场','分区','效率图','轴荷平衡','车速曲线']);
   assert.equal(await p.locator('#viewBar button[aria-pressed=true]').count(),1,label);
   assert.ok(await p.locator('#viewBar').evaluate(e=>e.scrollWidth<=e.clientWidth+2),'clipped view tabs '+label)
 };
 const render=async mode=>{
   await click('[data-render="'+mode+'"]');
   if(mode==='off')return p.waitForFunction(()=>windows().every(w=>w.tunnel.field?.state()==='off'));
   await p.waitForFunction(m=>windows().length&&windows().every(w=>w.tunnel.field?.state()===m&&w.tunnel.field.live()?.clock>.16),mode);
   assert.equal(await p.innerText('#rendererTag'),'WebGPU');
   const pixels=await p.evaluate(()=>{
     const f=windows()[0].tunnel.field,c=document.createElement('canvas');c.width=200;c.height=120;const ctx=c.getContext('2d');
     const t=f.live().step;ctx.drawImage(f.snapshot(),0,0,200,120);const d=ctx.getImageData(0,0,200,120).data;
     let count=0;for(let i=3;i<d.length;i+=4)if(d[i]>4)count++;
     return [count,f.live().step-t]
   });
   assert.ok(pixels[0]>30&&pixels[1]===0,mode+' '+pixels);
   console.log(mode,pixels,await p.innerText('#renderLive'))
 };
 const analysisPeers=async name=>tools(name,'#analysisNav button',['分区下压力','阻力贡献','阻力分解','车尾流场','分离迹象','流场与图层','效率图','轴荷平衡','车速曲线']);
 try{
   if(!process.argv.includes('--compact')){
   await set(1600,960);await go('loads');await visible('#renderStrip');
   await p.waitForFunction(()=>windows().at(-1)?.tunnel.field);
   await family('first');await snap('start');
   const grip=p.locator('#sideGrip'),info=await grip.boundingBox();
   await p.mouse.move(info.x+3,info.y+61);await p.mouse.down();await p.mouse.move(info.x+46,info.y+61,{steps:8});await p.mouse.up();
   assert.ok((await grip.boundingBox()).x-info.x>32);await grip.dblclick();
   await click('#foldParam');await rail('fold');await click('#foldParam');
   await click('#full');await rail('full');await click('#full');await rail('restore');
   await render('smoke');await snap('smoke');await click('#renderPause');await wait(220);
   const time=await p.evaluate(()=>windows()[0].tunnel.field.live().step);await wait(300);assert.equal(await p.evaluate(()=>windows()[0].tunnel.field.live().step),time);
   await click('#renderPause');await click('#renderReset');await snap('smoke-inlet');await render('off');
   await view('layers');await visible('#gpuField');await family('flow');await analysisPeers('layers');
   await click('#computeButton');await visible('#computePanel');await click('#computeClose');await visible('#gpuField');
   await click('[data-analysis=loads3d]');await visible('#rgBottom td');await family('zone');await snap('zone');
   for(const k of ['region','density','wake','separation','loads3d']){
      await p.selectOption('#analysisField',k);await wait(100);
      assert.equal(await p.inputValue('#analysisField'),k);
      assert.equal(await p.locator('#analysisField option').count(),5);
      await family(k)
   }
   for(const k of ['efficiency','balance','zones','layers','scene','curve']){
      await view(k);await visible(({efficiency:'.efChart',balance:'.efChart',zones:'#rgBottom td',layers:'#gpuField',scene:'#viewer',curve:'.pfCharts'})[k]);
      await family(k);await analysisPeers(k);if(k==='efficiency'||k==='curve')await snap(k)
   }
   await view('scene');await visible('#viewer');await family('curve back');await view('curve');await visible('.pfCharts');
   for(const k of ['vehicle','parts','speeds','fleetLab','jobs','projects','analysis']){
      await nav(k);
      await visible(({vehicle:'#vehicleFacts dd',parts:'#parts .zoneTitle',speeds:'#studyModes',fleetLab:'.flGraph',jobs:'#tcList',projects:'#projectFacts',analysis:'#rgBottom td'})[k]);
      await wait(350);await rail(k);console.log('visited',k);
      if(k==='vehicle'){await click('#importCar');await visible('#modal');await rail('import');await click('#exit')}
      if(k==='parts'){
        await snap(k);
        for(const id of ['kit','checks','history','kit']){
           await click('#dataMenu [data-data="'+id+'"]');
           await tools(id,'#dataMenu button',['装配清单','安装检查','装配版本','日志'])
        }
        await click('#deskRun');await visible('#modal');await visible('#dataMenu [data-data=sheetSlot]');await tools('preflight','#dataMenu button',['装配清单','安装检查','装配版本','工况清单','日志']);await click('#exit')
      }
      if(k==='speeds'){
        for(const i of [1,2,3,1]){
           await click('#studyModes button:nth-child('+i+')');
           await visible(['','.plannedRows','.pfCharts','.ridePanel'][i]);await wait(220);
           await tools('conditions','#studyModes button',['速度与计算','性能曲线','车高与悬架']);
           await family('study '+i)
        }
      }
      if(k==='fleetLab'){
        for(const action of ['scene','layers','chart']){await click('[data-comparison='+action+']');await tools('view comparison','#viewBar button',['对比图表','三维','流场'])}
        await click('#compareModes button:last-child');await visible('#sheetSlot table');await tools('comparison','#compareModes button',['多车多方案','压力与双车']);
        await click('#compareModes button:first-child');await visible('.flGraph');await tools('compare back','#compareModes button',['多车多方案','压力与双车'])
      }
   }
   await view('scene');await visible('#viewer');
   for(const [width,height] of [[1920,1080],[1366,768],[1152,864],[1024,720],[820,860],[420,880],[360,780]]){
     await set(width,height);await family('width '+width);await snap('width-'+width);
     const cols=await p.evaluate(()=>['#viewBar','#renderStrip','.modes','.tools','#dataMenu','#viewer'].map(k=>{let e=document.querySelector(k);return [k,e.clientWidth,e.scrollWidth,e.clientHeight]}));
     console.log(width,JSON.stringify(cols));
     assert.ok(cols.at(-1)[3]>80);assert.ok(cols[1][1]+1>=cols[1][2])
   }
   }else{await go('loads');await visible('#renderStrip')}
   for(const [width,height] of [[390,844],[568,320],[1024,720]]){
      await set(width,height);
      if(await p.locator('.sideOff').count())await click('#foldParam');
      await click('#analysisNav [data-analysis=region]');await visible('#analysisField');await analysisPeers('regional '+width);
      assert.ok(await p.locator('#viewActions').evaluate(e=>e.scrollWidth<=e.clientWidth+1),'clipped actions '+width);
      if(height<500){
         await click('#dataMenu [data-data=rgBottom]');await visible('#rgBottom td');await click('#restoreStage');await visible('#analysisField')
      }else await visible('#rgBottom td');
      await click('#analysisNav [data-analysis=layers]');await visible('#gpuField');await analysisPeers('layers '+width);
      await snap('flow-'+width);
      await family('flow '+width);
      const metrics=await p.evaluate(()=>['viewer','inspector','lines','viewActions'].map(k=>[$(k).clientWidth,$(k).clientHeight]));
      console.log('layers',width,metrics);
      assert.ok(metrics[0][1]>=66&&metrics[2][1]>=60,JSON.stringify(metrics));
      await view('scene');await visible('#viewer')
   }
   await set(1600,960);
   await go('loads','cayman-dpnz8f04');await p.waitForFunction(()=>windows().at(-1)?.tunnel.field);
   await render('smoke');await snap('cayman');await render('off');
   await nav('parts');await visible('#kitLibrary');await click('#roadFlex>summary');
   await visible('#flexSpeed');await p.locator('#fitRef').scrollIntoViewIfNeeded();
   const saved=await p.locator('#kitLibrary').boundingBox(),rack=await p.locator('#parts').boundingBox();
   assert.ok(saved.y>=rack.y&&saved.y+saved.height<=rack.y+rack.height);
   await p.waitForFunction(()=>windows()[0]?.tunnel.geometry?.()?.pieces);
   assert.ok(await p.locator('[data-render=smoke]').isDisabled());
   assert.deepEqual(errs,[]);assert.deepEqual(forbidden,[]);console.log('PASS right hand scene, peer navigation, live GPU')
 }catch(e){console.log('active',await p.evaluate(()=>[tab,desk.snapshot(),$('sideTitle').textContent,$('renderLive')?.textContent,$('modalTitle')?.textContent]));await snap('error');throw e}
}
