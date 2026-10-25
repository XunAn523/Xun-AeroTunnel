// Run with a V2 service. Conversation/folder requests never reach the user's DB.
const {chromium}=require('../viewer/node_modules/playwright-core');
const assert=require('node:assert/strict');
const {mkdirSync}=require('node:fs');
const output='work/v2/chat-ui';
mkdirSync(output,{recursive:true});
const base='cayman-qv8oi07i';
function chat(id,title,folder_id='',pinned=false){
  return {id,conversation_id:id,title,folder_id,pinned,archived:false,version:1,
    updated:Date.now()/1000-2100,run_id:base,baseline:base,active_revision_id:'',jobs:[],
    messages:[{id:'turn-'+id,text:'查看原车载荷',reply:'查阅前后轴分配',engine:'本地'}]};
}
const chats=[chat('one','GR86 · 前轴增载分析','',true),chat('two','原车与单尾翼对比','f1'),chat('three','底盘流线与车底测站')];
const folders=[{id:'f1',name:'Cayman S 987.2',version:1}];
function reply(op,a){
  const c=chats.find(o=>o.id===a.conversation_id);
  const f=folders.find(o=>o.id===a.folder_id);
  switch(op){
    case 'folder_list':return {items:folders.map(f=>({...f,count:chats.filter(c=>!c.archived&&c.folder_id===f.id).length}))};
    case 'conversation_list':{
      const items=chats.filter(c=>c.messages.length&&c.archived===!!a.archived
          &&(!a.folder_id||c.folder_id===(a.folder_id==='-'?'':a.folder_id))
          &&(!a.query||c.title.includes(a.query)||c.messages.some(m=>(m.text+m.reply).includes(a.query))))
        .sort((a,b)=>b.pinned-a.pinned||b.updated-a.updated);
      return {items,next_cursor:''};
    }
    case 'folder_create':{
      const fresh={id:'f'+(folders.length+1),name:a.name,version:1};folders.push(fresh);return fresh;
    }
    case 'folder_rename':assert.equal(f.version++,a.expected_version);f.name=a.name;return f;
    case 'folder_delete':
      assert.equal(f.version,a.expected_version);folders.splice(folders.indexOf(f),1);
      for(const c of chats)if(c.folder_id===f.id){c.folder_id='';c.version++}
      return {deleted:true};
    case 'conversation_messages':return c;
    case 'conversation_update':
      assert.equal(c.version++,a.expected_version);
      for(const k of ['folder_id','pinned','archived','title'])if(k in a)c[k]=a[k];
      if(c.archived)c.pinned=false;
      return c;
    case 'conversation_start':{
      const blank=chat('draft','新对话',a.folder_id);blank.messages=[];chats.unshift(blank);return blank;
    }
    case 'conversation_send':{
      assert.equal(c.version++,a.expected_version);
      if(!c.messages.length)c.title=a.text;
      const turn={id:a.request_id,text:a.text,reply:'已读取载荷。',engine:'本地'};
      c.messages.push(turn);return {conversation:c,turn};
    }
    default:throw Error('Unexpected '+op);
  }
}
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
 const p=await b.newPage({viewport:{width:1440,height:904}});
 const errors=[];
 p.setDefaultTimeout(6500);
 p.on('pageerror',e=>{errors.push(e.message);console.error(e.stack)});
 await p.route(/\/api\/tool\/(conversation|folder)_[^/?]+$/,async route=>{
   const req=route.request(),op=req.url().split('/').pop();
   try{await route.fulfill({json:reply(op,req.postDataJSON())})}
   catch(e){errors.push(e.message);console.error(e.stack);await route.fulfill({status:400,json:{error:e.message}})}
 });
 const click=s=>p.locator(s).first().click(),visible=s=>p.waitForSelector(s,{state:'visible'});
 const menu=async(row,label)=>{await click(row+' .more');await click('#rowMenu button[title="'+label+'"]')};
 const edit=async name=>{await p.fill('#editName',name);await click('#confirmEdit')};
 const row=id=>'.chatRow[data-chat-id="'+id+'"]';
 const snap=async name=>{await p.mouse.move(610,22);await p.screenshot({path:output+'/'+name+'.png'})};
 const view=()=>p.locator('#viewer').boundingBox();
 try{
   await p.goto('http://127.0.0.1:'+(process.env.AERO_PORT||18762)+'/');
   await visible('#chat .welcome');await visible('#viewer iframe');await p.waitForFunction(()=>windows().length===1);
   const camera=()=>p.evaluate(()=>windows()[0].tunnel.camera());
   const grip=await p.locator('#resize').boundingBox();
   await p.mouse.move(grip.x+4,220);await p.mouse.down();await p.mouse.move(535,220,{steps:8});await p.mouse.up();
   assert.equal((await view()).width,905);
   await p.reload();await visible('#chat .welcome');assert.equal((await view()).width,905);
   await p.locator('#resize').dblclick();await p.waitForFunction(()=>windows().length===1);
   await click('#toggleChat');assert.equal((await view()).width,1440);await click('#toggleChat');
   await p.waitForTimeout(300);const cameraBefore=await camera();
   const frame=await p.locator('#viewer iframe').first().elementHandle(),initial=await view();
   assert.equal(initial.width,1008);
   const widths=()=>p.evaluate(()=>['chatNav','chatSurface','viewer'].map(id=>document.getElementById(id).offsetWidth));
   assert.deepEqual(await widths(),[48,384,1008]);await snap('rail');
   await click('#railSearch');await visible('#chatSearch:focus');
   await p.fill('#sentence','保留输入框内容');
   assert.deepEqual(await widths(),[170,262,1008]);assert.ok(await p.isEnabled('#submit'));
   await visible('#pinnedRows '+row('one'));await visible('#historyRows '+row('three'));
   assert.equal(await p.locator('#historyRows '+row('one')).count(),0);
   await click('.folderRow .rowMain');await visible('#items-f1 '+row('two'));
   await click('.folderRow .rowMain');await p.waitForSelector('#items-f1',{state:'hidden'});
   await click('.folderRow .rowMain');await visible('#items-f1 '+row('two'));
   assert.deepEqual(await view(),initial);assert.ok(await frame.evaluate(el=>el.isConnected));
   assert.deepEqual(await camera(),cameraBefore);
   assert.ok(await p.evaluate(()=>document.querySelector('#chatNav').getBoundingClientRect().right<=document.querySelector('#chatSurface').getBoundingClientRect().left));
   await p.fill('#sentence','');await snap('history');await p.fill('#sentence','保留输入框内容');
   await click(row('three')+' .more');await visible('#rowMenu');await snap('menu');
   await p.keyboard.press('Escape');await p.keyboard.press('Escape');
   assert.equal(await p.inputValue('#sentence'),'保留输入框内容');
   await click('#historyToggle');await menu(row('three'),'重命名');await edit('底盘流线对比');
   await visible(row('three')+' [title^="底盘流线对比"]');
   await menu(row('three'),'置顶');await visible('#pinnedRows '+row('three'));
   await menu(row('three'),'取消置顶');await visible('#historyRows '+row('three'));
   await menu(row('three'),'移动到文件夹');await p.selectOption('#editFolder','f1');await click('#confirmEdit');
   await visible('#items-f1 '+row('three'));
   await p.dragAndDrop('#items-f1 '+row('three'),'#historyRows .groupTitle');await visible('#historyRows '+row('three'));
   await p.fill('#chatSearch','单尾翼');await visible('#historyRows '+row('two'));
   await p.fill('#chatSearch','查看原车载荷');await visible('#historyRows '+row('one'));
   await p.fill('#chatSearch','');await visible('#pinnedRows '+row('one'));
   await menu(row('three'),'归档');await p.waitForSelector(row('three'),{state:'hidden'});
   await click('#archived');await visible('#historyRows '+row('three'));
   await menu(row('three'),'恢复');await p.waitForSelector(row('three'),{state:'hidden'});
   await click('#recent');await visible('#historyRows '+row('three'));
   await click('#newFolder');await edit('GR86');await visible('#items-f2 .emptyFolder');
   await menu('.folderGroup:has(#items-f2) .folderRow','重命名文件夹');await edit('GR86 改装');
   await visible('.folderRow [title="GR86 改装"]');await click('#newChat');
   assert.equal(await p.innerText('#folderLabel'),'GR86 改装');
   assert.equal(chats.length,3);
   await p.fill('#sentence','前风刃装配');await click('#submit');await visible('#chat .turn');assert.equal(chats[0].folder_id,'f2');
   await click('#renameCurrent');await edit('前风刃方案');await visible('#renameCurrent[title^="前风刃方案"]');
   await p.reload();await visible('#chat .turn');assert.equal(await p.innerText('#chatTitle'),'前风刃方案');
   await visible('#library');assert.deepEqual(await widths(),[170,262,1008]);
   await click('.folderRow [title="GR86 改装"]');
   await menu(row('draft'),'归档');await p.waitForSelector(row('draft'),{state:'hidden'});await click('#historyToggle');
   await visible('.archiveNotice');assert.ok(await p.isDisabled('#sentence'));
   await click('.archiveNotice button');await p.fill('#sentence','前后轴分配');await p.press('#sentence','Enter');
   await visible('#chat .turn:nth-of-type(2)');assert.equal(chats[0].messages.length,2);
   await click('#historyToggle');await menu('.folderGroup:has(#items-f2) .folderRow','解散文件夹');
   await click('#confirmEdit');await visible('#historyRows '+row('draft'));await click('#historyToggle');
   assert.equal(await p.innerText('#folderLabel'),'未分类');
   await click('#railSearch');await visible('#chatSearch:focus');await click(row('three')+' .rowMain');
   await visible(row('three')+' .rowMain[aria-current="true"]');await visible('#library');
   await click('[data-mode="mesh"]');await click('#flow');
   const retained=await p.locator('#viewer iframe').first().elementHandle(),pose=await camera();
   await p.fill('#sentence','草稿 3');await click(row('draft')+' .rowMain');await visible(row('draft')+' .rowMain[aria-current="true"]');
   await click(row('three')+' .rowMain');await visible(row('three')+' .rowMain[aria-current="true"]');
   assert.equal(await p.inputValue('#sentence'),'草稿 3');
   assert.ok(await retained.evaluate(n=>n.isConnected));assert.deepEqual(await camera(),pose);
   assert.ok(await p.isVisible('[data-mode="mesh"].active'));assert.equal(await p.isChecked('#flow'),false);
   await click('#attach');await visible('#attachmentMenu');await p.keyboard.press('Escape');
   await click('#attach');await click('#sourcesToggle');await visible('#knowledge');await click('#closeSources');
   await visible('#library');await click('#historyToggle');
   await p.reload();await visible('#chat .turn');assert.deepEqual(await widths(),[48,384,1008]);
   await click('#renameCurrent');await edit('GR86 组合方案的前后轴载荷与风阻对比分析以及下一轮空气动力学改装方案建议');
   for(const w of [1280,1024,820,390]){
     await p.setViewportSize({width:w,height:840});await p.waitForTimeout(200);
     if(w<=970)await click('#toggleChat');
     const before=await view();
     assert.equal(before.width,w<=970?w:w-Math.round(w*.30));
     const element=await p.locator('#viewer iframe').first().elementHandle();
     await click('#historyToggle');await visible('#pinnedRows '+row('one'));
     if(w===1024)await visible('main.focusChat #mobileBack');else assert.deepEqual(await view(),before);
     const [nav,surface]=await widths();
     if(w>540)assert.equal(nav+surface,w===1280?384:w);else assert.ok(nav>w*.5&&nav<w*.8&&surface===w-48);
     assert.ok(await p.evaluate(()=>['chatSurface','historyScroll','chat','dialogue','chatNav'].every(id=>{
        const el=document.getElementById(id);return el.scrollWidth<=el.clientWidth;
     })));
     await snap('width-'+w);
     assert.ok(await p.evaluate(()=>document.body.scrollWidth===innerWidth&&['.top','.tabs','.modes','.tools'].every(s=>{
        const el=document.querySelector(s);return el.scrollWidth<=el.clientWidth;
     })));
     if(w===1024)await click('#mobileBack');
     else if(w<=540){
       await click('#chatSearch');await p.fill('#chatSearch','前风刃方案');await visible('#historyRows '+row('draft'));
       await click('#historyRows '+row('draft')+' .rowMain');await visible(row('draft')+' .rowMain[aria-current="true"]');
       await visible('#library');await p.fill('#chatSearch','');await visible('#pinnedRows '+row('one'));
       await click(row('three')+' .rowMain');await visible(row('three')+' .rowMain[aria-current="true"]');
       const count=chats.find(c=>c.id==='three').messages.length;
       await p.fill('#sentence','点抽屉外侧不发送这条消息');
       const send=await p.locator('#submit').boundingBox();
       await p.mouse.click(send.x+12,send.y+12);await p.waitForSelector('#library',{state:'hidden'});
       assert.equal(chats.find(c=>c.id==='three').messages.length,count);
       assert.equal(await p.inputValue('#sentence'),'点抽屉外侧不发送这条消息');
     }
     else await click('#historyToggle');
     if(w<=970)await click('#mobileBack');
     assert.deepEqual(await view(),before);assert.ok(await element.evaluate(n=>n.isConnected));
   }
   assert.deepEqual(errors,[]);console.log('PASS chat layout and isolated conversation actions');
 }catch(e){await snap('failed');throw e}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
