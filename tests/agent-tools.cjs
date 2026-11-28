// Default checks are read only. --smoke submits a synthetic Codex query and archives that conversation.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict');
const live=process.argv.includes('--smoke');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await browser.newPage({viewport:{width:1440,height:900}});
 p.setDefaultTimeout(18000);
 const errors=[];
 p.on('pageerror',e=>{console.log('PAGE',e);errors.push(e.message)});
 p.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
 const shot=async name=>p.locator('#left').screenshot({path:'work/multi/codex-'+name+'.png'});
 const click=sel=>p.locator(sel).first().click();
 const testText='请通过 MCP 的 template_get 读取 rear_wing.v1 模板，告诉我默认翼展，单位毫米。只查询，不做任何修改。';
 let id=null;
 try{
   await p.goto((process.env.XA_TEST_URL||'http://127.0.0.1:18762/')+'?run=flow-gr86-001');
   await p.waitForFunction(()=>!cid&&windows().length===1);
   assert.match(await p.locator('#engine').innerText(),/本地/);
   await click('#modelPicker');await p.waitForFunction(()=>!document.getElementById('codexStatus').textContent.includes('正在检测'));
   console.log('model',await p.locator('#codexStatus').innerText());await shot('models');
   if(live){
     await click('#pickCodex');await click('#confirmEdit');
     assert.equal(await p.locator('#engine').innerText(),'Codex');
     await p.fill('#sentence',testText);await click('#submit');
     await p.waitForFunction(()=>!!cid);id=await p.evaluate(()=>cid);
     await p.waitForFunction(()=>!chatting&&conversation?.messages.length===1,null,{timeout:205000});
     const m=await p.evaluate(()=>conversation.messages[0]);
     console.log('response',m.engine,m.reply,m.calls.map(x=>[x.tool,x.ok]));
     assert.match(m.reply,/1,?400/);assert.ok(m.calls.some(c=>c.ok&&c.tool==='template_get'));
     await shot('chat');await p.goto(process.env.XA_TEST_URL||'http://127.0.0.1:18762/');await p.waitForFunction(()=>!!conversation?.messages.length);
     assert.equal(await p.locator('#engine').innerText(),'Codex');
     await click('#modelPicker');await click('#pickLocal');
     await p.fill('#sentence','/mcp study_submit {"vehicle_id":"gr86-zn8","speeds_kmh":[90,108],"parts":{}}');
     await click('#submit');await p.waitForSelector('.confirmMcp');
     const proposal=await p.evaluate(()=>conversation.messages.at(-1));
     assert.equal(proposal.proposal.tool,'study_submit');
     assert.deepEqual(proposal.calls.map(c=>c.tool),['study_plan']);await shot('confirm');
     await click('.mcpActions button:first-child');
     await p.fill('#sentence','/mcp profile_get');await click('#submit');
     await p.waitForFunction(()=>!chatting&&conversation.messages.length===3);
     assert.equal(await p.evaluate(()=>conversation.messages.at(-1).calls[0].tool),'profile_get')
   }else await p.keyboard.press('Escape');
   await click('#openMcp');await p.waitForSelector('#agentToolList button');
   assert.equal(await p.locator('#agentToolList button').count(),83);
   assert.equal(await p.locator('#agentToolList button:enabled').count(),72);
   await p.fill('#filterTools','study');await shot('catalog');
   await click('#agentToolList button:has-text("study_plan")');
   assert.ok((await p.inputValue('#sentence')).startsWith('/mcp study_plan '));
   await p.setViewportSize({width:1170,height:800});await click('#historyToggle');
   await p.waitForTimeout(350);await click('#modelPicker');await p.waitForTimeout(600);
   assert.equal(await p.evaluate(()=>document.getElementById('prompt').scrollWidth<=document.getElementById('prompt').clientWidth+1),true);
   await shot('narrow');
   assert.deepEqual(errors,[]);console.log('PASS')
 }catch(e){await shot('error').catch(()=>{});console.error(e,await p.evaluate(()=>document.querySelector('dialog[open]')?.innerText));process.exitCode=1}
 finally{
   if(id)await p.evaluate(async ({id,testText})=>{
      const c=await tool('conversation_messages',{conversation_id:id});
      if(!c.busy&&c.messages[0].text===testText)await tool('conversation_update',{conversation_id:id,expected_version:c.version,archived:true,title:'Codex 接入验证 · GR86 模板查询'})
   },{id,testText}).catch(e=>console.error(e.message));
   await browser.close()
 }
})().catch(e=>{console.error(e);process.exitCode=1})