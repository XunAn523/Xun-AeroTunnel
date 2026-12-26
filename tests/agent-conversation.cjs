// Run via node tests/single-workbench.cjs --agent [--capture].
// Keep history, file management and session writes in memory. Use real published CFD loads.
const assert=require('node:assert/strict');
module.exports=async function agentChecks({p,chats,click,wait,visible,go,checks,forbidden}){
const cases=['GR86 前后轴平衡','不同车速的下压力变化','侧风偏航与稳定性','尾翼高度调节','前风刃安装间隙','方案复盘','车底气流','网格质量诊断','整车阻力变化','后扩散器参数','原车数据归档'];
const fd=[{id:'a',name:'GR86 改装',version:1},{id:'b',name:'Cayman S',version:1},{id:'c',name:'风洞资料',version:1}];
const threads=cases.map((title,i)=>({...chats[0],id:'t'+i,conversation_id:'t'+i,title,updated:Date.now()/1000-[46,680,1900,12600,49000,70000,88100,100720,174000,210000,220000][i],pinned:i===1,archived:i===10,folder_id:i<=3&&i!==1?'a':i===4?'b':'',messages:[{id:'m'+i,time:Date.now()/1000-120,state:'completed',text:'对比原车和尾翼加前风刃，新增的下压力主要分布在哪里？',engine:'本地 Qwen',reply:'**主要集中在后轴。** 建议先看前后轴的增量，再判断前风刃的效果。\n\n- 参照方案为原车\n- 当前方案为尾翼和前风刃\n\n本次读取已有算例，工况为 \`108 km/h\`。',calls:[{ok:true,tool:'result_get',seconds:0.14},{ok:true,tool:'comparison_get',seconds:0.08}]}],summary:'已有算例，前后轴的增量'}));
await p.route('**/api/tool/conversation_*',r=>{
 const t=r.request().url().split('_').at(-1),args=r.request().postDataJSON(),c=threads.find(d=>d.id===args.conversation_id);
 if(t==='list')return r.fulfill({json:{items:threads.filter(d=>d.archived===!!args.archived&&(!args.folder_id||d.folder_id===(args.folder_id==='-'?'':args.folder_id))&&(!args.query||(d.title+d.summary).includes(args.query))).sort((a,b)=>b.pinned-a.pinned||b.updated-a.updated),next_cursor:''}});
 if(!c||!['update','messages','get'].includes(t)){forbidden.push('conversation_'+t);return r.abort()}
 if(t==='update')Object.assign(c,{...args,version:c.version+1});
 return r.fulfill({json:c})
});
await p.route('**/api/tool/folder_*',r=>{
 const t=r.request().url().split('_').at(-1),args=r.request().postDataJSON();
 if(t==='list')return r.fulfill({json:{items:fd.map(f=>({...f,count:threads.filter(c=>c.folder_id===f.id&&!c.archived).length}))}});
 if(t==='create'){const f={id:'test-folder',name:args.name,version:1};fd.push(f);return r.fulfill({json:f})}
 if(t==='rename'){const f=fd.find(f=>f.id===args.folder_id);f.name=args.name;f.version++;return r.fulfill({json:f})}
 forbidden.push('folder_'+t);return r.abort()
});

const capture=async name=>{
 if(!process.argv.includes('--capture'))return;
 await p.mouse.move(620,205);await wait(180);
 await p.locator('#left').screenshot({path:'docs/v2/agent-'+name+'.png'})
};
const overflow=async()=>assert.deepEqual(await p.evaluate(()=>['#left','#chatNav','#chatSurface','#chat','#historyScroll','#prompt','.composer','#editor','#rowMenu','#attachmentMenu'].filter(sel=>{
 const e=document.querySelector(sel);return e.offsetWidth&&e.scrollWidth>e.clientWidth+1
})),[]);
const rightGeometry=()=>p.evaluate(()=>['.right','#deskStage','#inspector','#workRail'].map(sel=>{
 const {x,y,width,height}=document.querySelector(sel).getBoundingClientRect();return [x,y,width,height]
}));
const pick=async id=>{
 await click('[data-chat-id="'+id+'"] .rowMain');
 await p.waitForFunction(id=>cid===id&&$('chat').dataset.conversation===id,id);
};
const current=async()=>await p.locator('#sentence').inputValue();
const field=p.locator('#sentence'),search=p.locator('#chatSearch');
const menu=async label=>await click('#rowMenu button[title="'+label+'"]');
const folder=id=>'[data-folder-id="'+id+'"]';
const isStatic=async sel=>assert.equal(await p.locator(sel).evaluate(el=>getComputedStyle(el).position),'static');
const metrics=async()=>{
 const actual=await p.locator('.reportMessage>.forceReadout b').allInnerTexts();
 const expected=await p.evaluate(()=>['down_N','front_down_N','rear_down_N','drag_N'].map(k=>signed(comparison.delta[k])+' N'));
 assert.deepEqual(actual,expected);
 assert.equal(await p.locator('.reportMessage>.forceReadout .deltaBar').count(),2);
 assert.equal(await p.locator('.reportMessage .resultWarning').count(),1);
 await click('.reportMessage summary');
 const numbers=await p.locator('.absoluteLoads td').allInnerTexts();
 assert.deepEqual(numbers,await p.evaluate(()=>['down_N','front_down_N','rear_down_N','drag_N'].flatMap(k=>[fmt(comparison.A[k]),fmt(comparison.B[k])])));
 await overflow();await click('.reportMessage summary')
};
await go('loads');await visible('.reportMessage');await wait(360);
await p.evaluate(()=>{openFolders.add('a');rememberFolders()});
const geometry=await rightGeometry();
await click('#historyToggle');await pick('t0');
await visible('.agentReply strong');await visible('.reportMessage>.forceReadout');await overflow();
assert.deepEqual(await rightGeometry(),geometry);
assert.equal(await p.locator('.agentReply li').count(),2);
await capture('thread');await metrics();
await click('.toolSteps summary');await visible('.call');
await p.evaluate(()=>transcript());
assert.ok(await p.isVisible('.toolSteps[open] .call'));await click('.toolSteps summary');
await click('.questionActions [title="放回输入框编辑"]');assert.equal(await current(),threads[0].messages[0].text);
await field.fill('暂存草稿');await field.press('Shift+Enter');
assert.equal(await current(),'暂存草稿\n');
await pick('t2');assert.equal(await current(),'');await visible('[data-chat-id="t0"] .savedDraft');
await field.fill('仅此会话');await pick('t0');assert.equal(await current(),'暂存草稿\n');
await click('.questionActions [title="放回输入框编辑"]');await visible('#editor');
await p.keyboard.press('Escape');assert.equal(await current(),'暂存草稿\n');
assert.ok(await p.isVisible('#library'));assert.ok(!await p.isVisible('#editor'));
await field.fill('很长的草稿'.repeat(290));await visible('#draftLength');
await overflow();await field.fill('');assert.ok(await p.isDisabled('#submit'));
await click('#historyToggle');await field.press('Control+k');await visible('#chatSearch');
assert.ok(await search.evaluate(e=>document.activeElement===e));
await search.fill('前后轴');await visible('mark:text-is("前后轴")');
await search.press('ArrowDown');assert.ok(await p.locator('#historyRows .rowMain:focus').count());
await search.press('Escape');await visible('#folderStrip .folderRow');assert.equal(await search.inputValue(),'');
await click('#threadActions');await isStatic('#rowMenu');await menu('重命名');
await p.fill('#editName','   ');await click('#confirmEdit');await visible('#editError');
await p.fill('#editName','前轴复盘');await click('#confirmEdit');await visible('#chatTitle:text-is("前轴复盘")');
await click('#newFolder');await p.fill('#editName','改装对比');await isStatic('#editor');await click('#confirmEdit');
await visible(folder('test-folder'));await click('[data-chat-id="t0"] .more');await menu('移动到文件夹');
await p.selectOption('#editFolder','test-folder');await click('#confirmEdit');
await visible(folder('test-folder')+' [data-chat-id="t0"]');await overflow();
await click(folder('test-folder')+' .folderCompose');await visible('.welcome');
assert.equal(await p.innerText('#folderLabel'),'改装对比');assert.equal(await current(),'');
await field.fill('新对话草稿');await pick('t0');await click(folder('test-folder')+' .folderCompose');
assert.equal(await current(),'新对话草稿');await field.fill('');
console.log('agent history, keyboard navigation, scoped drafts, inline folder actions and GR86 loads');

threads[5].messages=[...Array.from({length:8},(_,i)=>({...threads[0].messages[0],id:'old'+i})),{
 id:'safety',time:Date.now()/1000,text:'格式检查',state:'completed',
 reply:['## 数据复核','> **趋势**','| 方案 | 长列 |','| --- | --- |','| 一 | '+ '横向滚动'.repeat(20)+' |','```','<img src=x onerror=alert(1)>','```','<script>alert(1)</script>'].join('\n')
}];
await pick('t5');await visible('.agentReply table');
assert.equal(await p.locator('.agentReply img,.agentReply script').count(),0);
await visible('.agentReply blockquote strong');await visible('.agentReply pre code');
await p.evaluate(()=>$('chat').scrollTop=45);await visible('#toLatest');await p.evaluate(()=>transcript());
assert.equal(await p.evaluate(()=>$('chat').scrollTop),45);
await click('#toLatest');await wait(120);assert.ok(!await p.isVisible('#toLatest'));await overflow();
await click('#attach');await isStatic('#attachmentMenu');await overflow();await p.keyboard.press('Escape');
await click('#themeToggle');await overflow();await click('#themeToggle');
assert.deepEqual(await rightGeometry(),geometry);
for(const [width,height] of [[1920,1080],[1366,768],[1280,720],[1024,768],[820,720],[390,844]]){
 await p.setViewportSize({width,height});await wait(150);
 if(width<=970&&!await p.isVisible('#left'))await click('#toggleChat');
 if(!await p.isVisible('#sentence'))await click('#historyToggle');
 await visible('#sentence');await field.fill('长消息'.repeat(440));await overflow();
 assert.ok((await p.locator('#submit').boundingBox()).y<height-22);
 await field.fill('');await click('#attach');await overflow();await click('#attach')
}
await p.setViewportSize({width:1600,height:960});await wait(180);
if(await p.isVisible('#library'))await click('#historyToggle');
await go('loads','cayman-l_k0qul9');await visible('.reportMessage .deltaBar.loss');
await metrics();await click('.reportMessage summary');await capture('loads');await checks('Cayman S');
console.log('safe formatting, scroll retention, light/dark, responsive composer and Cayman S loads')
};
