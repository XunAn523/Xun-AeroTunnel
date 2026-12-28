// Exercise the actual paired workbench, including premultiplied GPU overlay readback.
const assert=require('node:assert/strict'),fs=require('node:fs');
module.exports=async({p,click,go,wait,checks,forbidden,errs})=>{
  const out='work/smoke-transport/';
  fs.mkdirSync(out,{recursive:true});p.setDefaultTimeout(26000);
  const stock='cayman-qv8oi07i',wing='cayman-dpnz8f04';
  const inspect=async(name,visible)=>{
    const frames=await p.evaluate(()=>windows().map(w=>{
      const f=w.tunnel.field,s=f.live();
      const c=document.createElement('canvas');c.width=480;c.height=300;
      const ctx=c.getContext('2d',{willReadFrequently:true});
      ctx.drawImage(f.snapshot(),0,0,c.width,c.height);
      const px=ctx.getImageData(0,0,c.width,c.height).data;
      let purple=0,translucent=0,peak=0,smoke=0;
      for(let i=0;i<px.length;i+=4){
        const a=px[i+3];if(a>32)smoke++;
        if(a>32&&px[i]>px[i+1]+4&&px[i+2]>px[i]+25){
          purple++;if(a<242)translucent++;
          peak=Math.max(peak,a)
        }
      }
      return {grid:s.inkDims,bytes:s.bytes,resolution:[s.width,s.height],gpu:s.gpuMs,fps:s.fps,target:w.tunnel.camera().target,id:w.frameElement.dataset.id,tick:s.tick,step:s.step,source:s.source,clock:s.clock,mask:s.zones,error:s.error,smoke,purple,translucent,peak}
    }));
    console.log(name,JSON.stringify(frames));await p.screenshot({path:out+name+'.png'});
    assert.deepEqual(frames.map(r=>r.id),[stock,wing]);
    for(const f of frames){
      assert.equal(f.error,'');assert.equal(f.tick,frames[0].tick);assert.equal(f.clock,frames[0].clock);
      if(visible===false)assert.equal(f.purple,0,name+' '+f.id);
      if(visible!==false){
        assert.ok(f.smoke>250,name+' missing smoke '+f.id);
        if(f.purple>0)assert.ok(f.translucent>.9*f.purple,name+' too opaque');
      }
      // Oblique views resolve the stock car's low wake. In a full-car
      // thumbnail only the unobstructed upper tips reliably retain this hue.
      if(visible===true&&(f.id===wing||name==='cayman-dual'||name==='held'))assert.ok(f.purple>0,name+' '+f.id);
    }
    return frames
  };
  const ready=(source,n)=>p.waitForFunction(([source,n])=>windows().length===2&&windows().every(w=>{
    const f=w.tunnel?.field,r=f?.live();return f?.state()==='smoke'&&r?.source===source&&r.running&&!r.error&&r.tick>=n&&(n>=0||r.tick<0)
  }),[source,n]);
  p.on('console',m=>{if(/validation|Shader Error|WGSL/i.test(m.text()))errs.push(m.text().slice(0,250))});
  await p.route('**/api/gpu/volume/**',r=>{
    if(!r.request().url().includes('cached=true')){forbidden.push(r.request().url());return r.abort()}
    return r.continue()
  });
  try{
    await go('loads&flow=smoke&compare=stock',wing);
    await ready('gpu',22);const wide=await inspect('first-inlet',false);
    assert.equal(await p.locator('#coreToggle,#coreDetail,#jetCount,#gpuDensity,[data-render=tracers],#gpuField option[value=particles],#gpuField option[value=tracers]').count(),0);
    await ready('gpu',310);await click('#renderPause');const detail=await inspect('cayman-dual',true);
    assert.notDeepEqual(detail[0].target,wide[0].target);
    const paused=await inspect('held',true);
    assert.deepEqual(paused.map(r=>r.purple),detail.map(r=>r.purple));
    await p.selectOption('#flowFocus','wing');await wait(300);const tips=await inspect('cayman-wing',null);
    // Stock has no wing. Only the modified car should have strong paired
    // spirals in the upper wake. Both cars can have low-level rotation.
    assert.ok(tips[1].purple>tips[0].purple+100);
    assert.ok(tips[1].translucent>.9*tips[1].purple);
    await p.selectOption('#flowFocus','all');await wait(360);
    await click('#renderReset');await ready('gpu',20);await inspect('restart',false);
    await ready('gpu',400);await click('#renderPause');const manual=await inspect('full',true);
    assert.ok(manual[0].target.every((v,i)=>Math.abs(v-wide[0].target[i])<1e-6),'overrode manual camera');
    await p.selectOption('#flowSource','replay');await ready('replay',-338);
    const first=await inspect('cfd-intro',false);assert(first[0].tick<0&&first[0].clock===0);
    await ready('replay',12);await click('#renderPause');await inspect('cfd-dual',true);
    await p.locator('#replayScrub').evaluate(el=>{el.value=0;el.dispatchEvent(new Event('input',{bubbles:true}))});
    await p.waitForFunction(()=>windows().every(w=>w.tunnel.field.live()?.tick===0));
    await inspect('cfd-zero',true);await click('#renderPause');await ready('replay',72);
    await inspect('cfd-final',true);
    for(const [width,height] of [[1920,1080],[1366,768],[1024,768],[820,860],[420,880],[360,780],[568,320],[1600,960]]){
       await p.setViewportSize({width,height});await wait(290);
       const spans=await p.evaluate(()=>['renderStrip','flowZones','viewer'].map(id=>{const el=$(id);return [id,el.clientWidth,el.scrollWidth,el.clientHeight]}));
       assert.ok(spans.every(([,w,s,h])=>w>0&&h>0&&s-w<=1),JSON.stringify(spans));
       if(width===360)await inspect('mobile',true);
       await checks('smoke '+width)
    }
    await p.selectOption('#flowSource','steady');await ready('steady',370);await inspect('steady',true);
    await click('[data-render=off]');await p.waitForFunction(()=>windows().length===1);
    await click('[data-render=smoke]');await p.waitForFunction(()=>windows()[0].tunnel.field.live()?.step>2);
    await go('loads&flow=smoke&compare=stock&source=replay',wing);
    await ready('replay',-335);const start=await inspect('direct-intro',false);
    assert.ok(start.every(r=>r.tick<0&&r.clock===0));
    await ready('replay',72);const end=await inspect('direct-cfd',true);
    assert.notDeepEqual(end[0].target,start[0].target);
    assert.deepEqual(errs,[]);assert.deepEqual(forbidden,[])
  }catch(e){
    await p.screenshot({path:out+'error.png'});
    console.log(await p.evaluate(()=>[active,$('flowPair').innerHTML,$('gpuReadout').textContent,$('renderLive').textContent,windows().map(w=>w.tunnel?.field.live()?.error)]));
    throw e
  }
}
