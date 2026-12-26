// Run with node tests/single-workbench.cjs --scene [--webgl] [--capture].
// Shared harness blocks work submissions and redirects conversation/session writes.
const assert=require('node:assert/strict');
module.exports=async function testScene({p,webgl,click,go,wait,checks,visible}){
 const snap=async tag=>{
    if(!process.argv.includes('--capture'))return;
    await p.mouse.move(20,205);await wait(260);
    await p.locator('.right').screenshot({path:'docs/v2/tunnel-'+tag+'.png'})
 };
 const ready=async (n=1)=>{
    await p.waitForFunction(n=>windows().length===n&&windows().every(w=>w.tunnel.size&&w.document.querySelector('#scale .ramp')),n);
    await wait(webgl?480:160)
 };
 const bounds=()=>p.evaluate(()=>windows().map(w=>{
    const src=w.document.querySelector('#stage canvas');
    const c=document.createElement('canvas');c.width=src.width;c.height=src.height;
    const ctx=c.getContext('2d');ctx.drawImage(src,0,0);
    const {width,height}=c,px=ctx.getImageData(0,0,width,height).data;
    let l=width,r=0,t=height,b=0;
    for(let i=0;i<width*height;i++){
       if(px[i*4+3]<160)continue;
       const x=i%width,y=Math.floor(i/width);
       l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y)
    }
    return {left:l/width,right:r/width,top:t/height,bottom:b/height,fit:Math.max((r-l)/width,(b-t)/height)}
 }));
 const geom=async view=>{
    await click('[data-view="'+view+'"]');
    await p.evaluate(()=>setLayers({floor:false,flow:false,lowFlow:false,motion:false,measure:false}));
    await wait(webgl?400:220);
    const [s]=await bounds();
    assert.ok(s.fit>.58&&s.fit<.93&&s.top>.03&&s.bottom<.97&&s.left>.03&&s.right<.97,view+' '+JSON.stringify(s));
    assert.equal(await p.inputValue('#cameraPick'),view);
    return Math.round(s.fit*100)
 };
 const view=name=>click('#viewBar button:text-is("'+name+'")');
 const fitLayout=async()=>{
   const overflow=await p.evaluate(()=>['#scenePane .tools','#scenePane .modes','#loads .numbers','#loads .loadMeta','#speeds .pfPage','#speeds .pfCharts','.right'].filter(s=>{
     const e=document.querySelector(s);return e?.offsetWidth&&e.scrollWidth>e.clientWidth+1
   }));
   assert.deepEqual(overflow,[]);
   await checks('scenes');
 };
 for(const [id,name,axle] of [['flow-15d8d05b19544c','gr86',2.575],['cayman-l_k0qul9','cayman',2.415]]){
   await go('loads',id);await ready();await fitLayout();
   const size=await p.evaluate(()=>windows()[0].tunnel.size);
   assert.equal(size.wheelbase,axle);
   assert.equal(await p.evaluate(()=>!!windows()[0].tunnel.camera().position),webgl);
   assert.equal(await p.evaluate(()=>windows()[0].document.querySelector('#scale .zero').style.left),'60%');
   const left=await p.locator('#left').boundingBox();
   if(name==='gr86')await snap('surface');
   const sizes={};
   for(const v of ['front','side','rear','top','base','home'])sizes[v]=await geom(v);
   console.log(name,webgl?'WebGL':'CPU','occupied %, width or height',JSON.stringify(sizes));
   await click('#zoomIn');await wait(260);
   assert.equal(await p.inputValue('#cameraPick'),'');
   const [larger]=await bounds();assert.ok(larger.fit>sizes.home/100);
   await click('[data-view="home"]');await click('[data-mode="mesh"]');
   await p.waitForFunction(()=>!windows()[0].document.querySelector('#scale .ramp'));
   await click('[data-mode="cp"]');await ready();
   await click('#dual');await ready(2);
   const [a,b]=await p.evaluate(()=>windows().map(w=>w.tunnel.camera()));
   if(webgl)assert.ok(a.target.every((x,i)=>Math.abs(x-b.target[i])<1e-5),'linked targets agree within 0.01 mm');
   else assert.ok(Math.abs(a.oy-b.oy)<1);
   assert.deepEqual(await p.locator('#left').boundingBox(),left);
   if(name==='cayman')await snap('pair');
   await click('#dual');await ready();await view('车速曲线');await visible('.pfCharts svg');await visible('.pfRead tbody tr');
   assert.equal(await p.locator('.pfPlot:visible').count(),4);
   if(name==='gr86')await snap('performance');
   await click('[data-data=pointSlot]');await visible('#pointSlot tbody button');
   await click('#pointSlot tbody button');await visible('#pointSlot .pfSelected');
   await click('[data-data=sheetSlot]');await visible('.pfRead');

   await click('.pfPlot:visible .pfLine button');
   assert.equal(await p.locator('.pfPlot:visible').count(),1);
   await click('.pfGroups button:text-is("全部")');
   assert.ok(await p.locator('.pfPlot:visible').count()>=8);
   await click('.pfGroups button:text-is("载荷与阻力")');
   await p.fill('#pfAt','100');await p.locator('#pfAt').press('Enter');await visible('.pfRead th:text-is("100 km/h")');
   assert.ok(!/NaN|Infinity/.test(await p.innerText('.pfRead')));
   assert.equal(await p.locator('.pfPlot:visible .pfMark').evaluateAll(items=>new Set(items.map(x=>x.getAttribute('x1'))).size),1);
   await view('三维');await visible('#viewer');
   await click('#viewBar button:first-child');await visible('.pfCharts');
   await fitLayout()
 }
 await go('engineering');await ready(2);await click('#engDiff');
 await p.waitForFunction(()=>windows().at(-1).document.querySelector('#scale .zero')?.style.left==='50%');
 await p.selectOption('#engSpan','0.25');
 await p.waitForFunction(()=>windows().at(-1).document.querySelector('#scale').innerText.includes('+0.25'));
 await snap('pressure-difference');
 await go('loads');await ready();
 for(const [width,height] of [[1366,768],[820,720],[390,844],[320,640]]){
    await p.setViewportSize({width,height});await wait(240);await fitLayout();
    const cells=await p.locator('#loads table:visible tbody td').count();
    assert.equal(cells,width<680?18:21);
    if(width===390)await snap('mobile')
 }
 console.log('Cp/ΔCp, split views, responsive loads, speed selection and chart focus passed')
};
