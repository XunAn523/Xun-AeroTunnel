// Live app, read-only measurement queries. Intercept changes before they reach the server.
const assert=require('node:assert/strict');
module.exports=async({p,click,go,checks,visible})=>{
 let saved=null;
 await p.route('**/api/tool/compute_tune',r=>{
   saved=r.request().postDataJSON();
   return r.fulfill({json:saved})
 });
 let feed=false;
 await p.route('**/api/compute*',async r=>{
   const res=await r.fetch();
   const json=await res.json();
   if(saved)json.execution.settings=saved;
   if(feed)json.tasks=['prep','solver','report'].map((lane,i)=>({
     lane,name:'示例 '+i,stage:['meshing','solving','verifying'][i],step:100,
     wait:i===0?'等待求解通道':'',backend:'cpu',job_id:'fixture-'+i
   }));
   return r.fulfill({response:res,json})
 });
 await go('loads','flow-gr86-001');
 await click('#computeButton');await visible('#execPolicy summary');await click('#execPolicy summary');
 await visible('#execSave');
 console.log(await p.innerText('#execDetail'));
 for(const width of [1600,1280,1024]){
    await p.setViewportSize({width,height:970});
    await p.waitForTimeout(300);
    await checks('parallel '+width);
    const extra=await p.evaluate(()=>['#computePanel','#execPolicy','#execDetail','#execPolicy summary'].filter(k=>{
        const el=document.querySelector(k);return !el.clientWidth||el.scrollWidth>el.clientWidth+1
    }));
    assert.deepEqual(extra,[])
 }
 await p.setViewportSize({width:1440,height:1150});
 await p.waitForTimeout(300);
 await p.locator('#execPolicy').screenshot({path:'work/p567/parallel-panel.png'});
 await p.selectOption('#execMesh','parallel');
 await p.selectOption('#execMPI','16');
 await p.selectOption('#execCUDA','async');
 await p.selectOption('#execOverlap','off');
 feed=true;
 await click('#execSave');
 await p.waitForFunction(()=>document.querySelector('#execNotice').textContent.includes('已保存'));
 assert.deepEqual(saved,{parallel_mesh:true,mpi:'16',cuda:'async',overlap:false});
 await p.waitForFunction(()=>document.querySelectorAll('#execStages button').length===3);
 const text=await p.innerText('#execStages');
 for(const item of ['等待求解通道','100 步','报告'])assert.ok(text.includes(item),text);
 assert.equal(await p.inputValue('#execMPI'),'16');
 await click('#computeClose');
 console.log('Parallel presets and three lanes OK')
};
