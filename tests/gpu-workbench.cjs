const assert=require('node:assert/strict');
module.exports=async({p,click,go,wait,visible,checks,nav,forbidden,errs})=>{
 await go('loads');
 const ready=()=>p.waitForFunction(()=>windows().length>0&&windows().every(w=>w.tunnel.stats));
 await ready();
 await click('#gpuLayers');await visible('#gpuField');
 console.log(await p.evaluate(()=>windows()[0].tunnel.stats()));
 await p.evaluate(()=>setLayers({floor:false,flow:false,lowFlow:false,motion:false,measure:false}));
 await wait(450);
 const c=p.frameLocator('#viewer iframe').first().locator('#stage canvas').first();
 await c.hover();await wait(200);
 console.log('probe',await p.evaluate(()=>windows()[0].document.getElementById('tip').textContent));
 await click('#gpuLab summary');await p.check('#gpuContours');await p.selectOption('#gpuSign','1');await click('#gpuReset');
 for(const mode of ['slice','speed','slow','reverse','curl','q','particles']){
    await p.selectOption('#gpuField',mode);
    await p.waitForFunction(()=>document.getElementById('gpuReadout').textContent&&!document.getElementById('gpuReadout').textContent.includes('正在读取'));
    await wait(480);
    const info=await p.evaluate(()=>[document.getElementById('gpuReadout').textContent,windows()[0].tunnel.field.state(),windows()[0].tunnel.stats()]);
    console.log(mode,info[0],info[1],info[2].fps);
    assert.equal(info[1],mode);
    if(mode==='particles'||mode==='slice'||mode==='q')await p.locator('.right').screenshot({path:'work/gpu-'+mode+'.png'})
 }
 await p.selectOption('#gpuField','off');
 await click('#computeButton');await visible('#gpuVerify');await p.selectOption('#gpuBackend','cuda');await click('#gpuVerify');
 await p.waitForFunction(()=>document.getElementById('gpuProgress').textContent.includes('通过'));
 console.log('post',await p.innerText('#gpuProgress'),(await p.innerText('#gpuResults')).slice(0,140));
 assert.match(await p.innerText('#gpuResults'),/CUDA/);
 if(process.argv.includes('--all')){
   await p.selectOption('#gpuScope','all');await click('#gpuVerify');
   await p.waitForFunction(()=>document.getElementById('gpuProgress').textContent.includes('通过'),null,{timeout:180000});
   const progress=await p.innerText('#gpuProgress');console.log('batch',progress);
   assert.equal(progress.split(' ')[0],String(require('node:fs').readFileSync('docs/v2/gpu-post.csv','utf8').trim().split(/\r?\n/).length-1))
 }
 await click('#computeButton');await nav('parts');
 await visible('#gpuFit');await p.waitForFunction(()=>windows().at(-1)?.tunnel.geometry?.()?.pieces&&Object.keys(windows().at(-1).tunnel.geometry().pieces).length);
 const asm=p.frameLocator('#viewer iframe').first().locator('#stage canvas').first();
 await asm.click();await wait(200);
 await click('#gpuFit summary');await click('#gpuFit button');
 await p.waitForFunction(()=>document.querySelector('#gpuFit output').innerText.includes('预检完成')||!document.querySelector('#gpuFit button').disabled);
 console.log('fit',await p.innerText('#gpuFit output'));assert.match(await p.innerText('#gpuFit output'),/CUDA/);
 await go('loads3d');await visible('#rgBottom tr td');
 await p.waitForFunction(()=>document.querySelector('canvas.rgCar[data-backend]'));
 assert.equal(await p.locator('canvas.rgCar').last().getAttribute('data-backend'),'gpu');
 const car=p.locator('canvas.rgCar:visible').last();
 await car.click();await wait(320);
 await go('wake');await visible('.rgCut:visible');await wait(850);
 assert.equal(await p.locator('canvas.rgCut').last().getAttribute('data-backend'),'gpu');
 await p.locator('.right').screenshot({path:'work/gpu-wake.png'});
 await click('button:text-is("速度差 B − A")');await wait(500);
 await checks('gpu');console.log('GPU views, postprocess, picking, assembly and wake passed');assert.deepEqual(forbidden,[]);assert.deepEqual(errs,[]);
};
