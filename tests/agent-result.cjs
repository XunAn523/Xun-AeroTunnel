// Restore an existing workflow via the same URL as the user. No submission.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs');
const id=process.argv[2];assert.match(id||'',/^chat-[a-z0-9_-]{6,48}$/);
const url=(process.env.XA_TEST_URL||'http://127.0.0.1:18762/')+'?chat='+id;
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-gpu','--use-angle=d3d11']});
 const errors=[];
 try{
   const p=await b.newPage({viewport:{width:1730,height:990}});
   p.setDefaultTimeout(40000);
   p.on('pageerror',e=>errors.push(e.message));
   await p.route('**/api/workbench/*',r=>r.request().method()==='PUT'?r.fulfill({json:{ok:true}}):r.continue());
   await p.goto(url);
   await p.waitForFunction(t=>cid===t&&!!conversation?.assembly_flow&&!!windows().at(-1)?.tunnel&&
        (active===conversation.assembly_flow.assembly_id||active===conversation.assembly_flow.run_id),id);
   await p.waitForTimeout(800);
   const r=await p.evaluate(()=>({flow:conversation.assembly_flow,ref,active,mode,case:comparison?.candidate,
     revision:current?.revision_id,reply:conversation.messages.find(x=>x.id===conversation.assembly_flow.turn_id)?.reply,
     src:document.querySelector('#viewer iframe:last-child')?.src,loaded:!!windows().at(-1)?.tunnel}));
   console.log(JSON.stringify(r));
   const {flow}=r,done=flow.stage==='completed';
   fs.mkdirSync('work/agent-flow',{recursive:true});
   await p.screenshot({path:'work/agent-flow/reopen-'+flow.stage+'.png'});
   assert.equal(r.ref,flow.reference);assert.ok(r.loaded);
   assert.equal(r.mode,done?'cp':'mesh');
   assert.equal(r.active,done?flow.run_id:flow.assembly_id);
   assert.ok(r.src.includes(encodeURIComponent(r.active)));
   if(done&&flow.reference!==r.active){
      assert.equal(r.case,r.active);assert.match(r.reply,/下压力|升力|增载|减载|变化|质量/);
      assert.ok(await p.locator('#chat .reportMessage').count());
   }
   assert.deepEqual(errors,[]);
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
