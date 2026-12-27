// Browser-only fault injection. These are devices created by this test page.
const assert=require('node:assert/strict'),fs=require('node:fs');
module.exports=async({p,go,visible,errs,forbidden})=>{
 await p.addInitScript(()=>{
   if(typeof GPUAdapter!=='undefined'){
     const old=GPUAdapter.prototype.requestDevice;
     window.captured=[];
     GPUAdapter.prototype.requestDevice=async function(...args){
       const device=await old.apply(this,args);
       window.captured.push(device);
       return device
     }
   }
 });
 const ready=async()=>{await go('lines');await p.waitForFunction(()=>windows()[0]?.tunnel.field);await visible('#gpuField')};
 await ready();
 const tunnel=process.argv.includes('--tunnel');
 const result=await p.evaluate(async tunnel=>{
    const win=windows()[0],f=win.tunnel.field,seq=[];
    const base={external:true,paused:true,fixed:true,origin:[.064,.45,.368],shape:tunnel?'zones':'rake',radius:.075,opacity:.58};
    const dt=1/1200;
    const sample=c=>{
       const srv=document.createElement('canvas');srv.width=c.width;srv.height=c.height;
       const g=srv.getContext('2d');g.drawImage(c,0,0);return g.getImageData(0,0,srv.width,srv.height).data
    };
    for(let i=0;i<30;i++){
       const source=i%2?'steady':'gpu';
       await f.show({...base,mode:'smoke',source,skip:true});
       f.advance(performance.now(),{step:16,dt,seeking:true});
       await new Promise(requestAnimationFrame);
       if(f.live().error)throw Error(f.live().error);
       if(win.document.querySelectorAll('canvas.xaFlow').length!==1)throw Error('duplicate layer');
       seq.push(f.live().bytes)
    }
    for(let step=32;step<=192;step+=16)f.advance(performance.now(),{step,dt,seeking:true});
    const a=sample(win.document.querySelector('.xaFlow')),b=sample(f.snapshot());
    let error=0,visible=0;
    for(let i=3;i<a.length;i+=4){if(b[i]>2)visible++;if(Math.abs(a[i]-b[i])>1)error++}
    if(f.live().step!==192)throw Error('snapshot changed time');
    f.hide();
    return {switches:seq.length,first_pair:seq.slice(0,2),last_pair:seq.slice(-2),visible,alpha_diff_gt1:error}
 },tunnel);
 console.log(result);assert.deepEqual(result.first_pair,result.last_pair);assert.ok(result.visible>100&&result.alpha_diff_gt1===0);
 await p.waitForFunction(()=>!windows()[0].tunnel.field.live()&&!windows()[0].document.querySelector('.xaFlow'),null,{timeout:36000});
 result.idle_released=true;
 const play=()=>p.selectOption('#gpuField','smoke');
 const active=()=>p.waitForFunction(()=>windows()[0].tunnel.field.live()?.step>12);
 await play();await active();
 await p.evaluate(()=>windows()[0].captured.at(-1).destroy());
 await p.waitForFunction(()=>windows()[0].captured.length>=3);await active();
 result.recovered_once=true;
 await p.evaluate(()=>windows()[0].captured.at(-1).destroy());
 await p.waitForFunction(()=>$('gpuField').value==='off'&&$('gpuReadout').textContent.includes('基础车模'));
 result.repeat_loss_fallback=true;
 await p.addInitScript(()=>Object.defineProperty(navigator,'gpu',{value:undefined,configurable:true}));
 await ready();await play();
 await p.waitForFunction(()=>$('gpuReadout').textContent.includes('WebGPU')&&!windows()[0].tunnel.field.dynamic());
 result.no_webgpu=true;
 assert.deepEqual(errs,[]);assert.deepEqual(forbidden,[]);
 fs.writeFileSync(tunnel?'docs/v2/gpu-flow-stress.json':'docs/v2/gpu-p11-switch.json',JSON.stringify(result,null,2));
 console.log('PASS',result)
}
