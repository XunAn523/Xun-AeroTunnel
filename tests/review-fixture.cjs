// Local UI regression on existing records only. Abort any attempt to enqueue.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const out='work/p131415',forbidden=[],errors=[];
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:process.argv.includes('--cpu')?['--disable-webgl']:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 try{
   const page=await browser.newPage({viewport:{width:1440,height:920},acceptDownloads:true});
   page.setDefaultTimeout(45000);
   page.on('pageerror',e=>{errors.push(e.message);console.log('ERROR',e.message)});
   page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
   await page.route('**/api/tool/**',r=>{
     const k=r.request().url().split('/').at(-1);
     if(/submit|project_snapshot_save|assembly_kit_save|project_report|job_control|vehicle_solve|vehicle_batch|configuration_apply|training_control|study_control|job_retry|assembly_preview|vehicle_import/.test(k)){
        forbidden.push(k);return r.abort()
     }
     return r.continue()
   });
   const origin=process.env.XA_TEST_URL||'http://127.0.0.1:18762/';
   await page.goto(origin+'?tab=projects',{waitUntil:'domcontentloaded'});
   await page.waitForSelector('#revScroll');
   const rows=await page.evaluate(async()=>(await tool('study_review',{selection:{example:true,mode:'previous'}})).rows);
   const results={};
   for(const r of rows.filter(x=>x.state==='可比较')){
      const ids=[r.reference,r.candidate];
      await page.evaluate(ids=>engineeringUI.select(ids),ids);
      await page.waitForFunction(ids=>{
         const frames=[...document.querySelectorAll('#viewer iframe')];
         return frames.length===2&&frames.every((f,i)=>f.dataset.id===ids[i]&&f.contentWindow?.tunnel)
      },ids);
      await page.waitForTimeout(600);
      const pair=await page.evaluate(()=>windows().map(w=>w.tunnel.capture()));
      assert.ok(pair.every(x=>x.startsWith('data:image/png;base64,')&&x.length>20000));
      results[ids.join('|')]=pair
   }
   fs.writeFileSync(out+'/fixture-images.json',JSON.stringify(results));
   assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[]);
   console.log('Captured actual A/B Cp views for',Object.keys(results).length,'comparisons')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
