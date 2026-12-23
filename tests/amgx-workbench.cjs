// Uses the single-plane harness. No submissions, no real conversation mutations.
const assert=require('node:assert/strict');
module.exports=async({p,click,go,checks,visible})=>{
 await go('loads','flow-gr86-001');
 await click('#computeButton');
 await visible('#computeChoice');
 await p.waitForFunction(()=>document.querySelector('#computeChoice option[value=amgx]:enabled'));
 for(const engine of ['cpu','ogl','petsc','amgx','auto']){
    await p.selectOption('#computeChoice',engine);
    assert.equal(await p.evaluate(()=>computeUI.backend()),engine)
 }
 await click('#benchTitle');
 await visible('#computeTable');
 const count=await p.locator('#benchScope option').count();
 assert.ok(count>=16);
 assert.equal(await p.locator('#computeTable .quickest').count(),2);
 const summary=await p.innerText('#computeTable');
 for(const label of ['GAMG','OGL','AmgX','PETSc4FOAM','GR86','Cayman'])assert.ok(summary.includes(label));
 console.log(summary.replaceAll('\n',' '));
 await p.selectOption('#benchScope','flow-gr86-001');
 const detail=await p.innerText('#computeTable');
 for(const label of ['前轴','后轴','风阻','AmgX'])assert.ok(detail.includes(label));
 assert.ok(!detail.includes('Cayman'));
 for(const width of [1600,1280]){
    await p.setViewportSize({width,height:920});
    await p.waitForTimeout(350);
    await checks('amgx '+width);
    assert.deepEqual(await p.evaluate(()=>['#computeTable','#computePanel','#benchScope'].filter(k=>{
       const e=document.querySelector(k);return e.clientWidth<=0||e.scrollWidth>e.clientWidth+1
    })),[]);
 }
 if(await p.locator('#benchScope option[value=long]').count()){
    await p.selectOption('#benchScope','long');
    assert.match(await p.innerText('#benchMethod'),/100 步/);
    assert.equal(await p.locator('#computeTable .quickest').count(),2)
 }
 await p.selectOption('#benchScope','all');
 await p.setViewportSize({width:1440,height:1320});
 await p.waitForTimeout(300);
 await p.locator('#computeBench').scrollIntoViewIfNeeded();
 assert.deepEqual(await p.locator('#computeTable .benchFirst').evaluateAll(xs=>xs.filter(x=>x.scrollWidth>x.clientWidth+1).map(x=>x.textContent)),[]);
 await p.locator('#computeBench').screenshot({path:'work/p4/solver-panel.png'});
 console.log(await p.innerText('#computeNote'));
 await click('#computeClose')
};
