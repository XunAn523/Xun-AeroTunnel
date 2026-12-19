'use strict';
const glyphs={
 down:'M12 4v16m-7-7 7 7 7-7',
 reuse:'M4 11h11a5 5 0 0 1 5 5v3M10 5l-6 6 6 6',
 menu:'M4 6h16M4 12h16M4 18h16',
 panel:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM9 4v16',
 back:'M20 12H4m7-7-7 7 7 7',close:'M6 6l12 12M6 18 18 6',next:'m9 6 6 6-6 6',
 clip:'m20 11-8.9 8.9a5.7 5.7 0 0 1-8-8L13 2.2a4 4 0 0 1 5.6 5.6l-9.8 9.7a2.2 2.2 0 0 1-3.1-3.1L15 5.1',
 folderPlus:'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM9 13h6m-3-3v6',
 archive:'M3 4h18v4H3zM5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M10 12h4',
 pin:'m15 3 6 6-3 1-4 5v4l-9-9h4l5-4zM9.5 14.5 4 20',
 chat:'M8 19l-5 2 1.6-5A9 9 0 1 1 8 19Z',
 restore:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2',
 delete:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15m-6 4v7m-3-7v7m6-7v7',
 copy:'M9 8h10q2 0 2 2v9q0 2-2 2H9q-2 0-2-2v-9q0-2 2-2zM4 16q-1 0-1-2V5q0-2 2-2h9q2 0 2 2',
 check:'m4 12 5 5L20 6',
 wave:'M2 15c6 1 8-9 15-9h5M2 20c8 1 10-9 16-9h4M2 10c4 1 6-7 11-8',
 history:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2',
 book:'M12 6q-5-3-10-1v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
 new:'M12 4H6a3 3 0 0 0-3 3v11a3 3 0 0 0 3 3h11a3 3 0 0 0 3-3v-6M10 14l1-4 8-8 3 3-8 8-4 1',
 pencil:'M4 20l4-1L21 6l-3-3L5 16zM15 6l3 3',
 folder:'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
 plus:'M12 5v14M5 12h14',send:'M12 20V4m-7 7 7-7 7 7',search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',
 cloud:'M6 18a4 4 0 1 1 0-8 6 6 0 1 1 12 0 4 4 0 1 1 0 8z',
 chart:'M4 4v16h16M8 15v-4m5 4V6m5 9V9',wing:'M2 7l20-3-7 10H8zM9 14l-2 6m8-6 2 6',
 dots:'M5 12h.1m6.9 0h.1m6.9 0h.1'
};
function glyph(k){
 const e=document.createElementNS('http://www.w3.org/2000/svg','svg');
 e.setAttribute('class','ico');e.setAttribute('viewBox','0 0 24 24');e.setAttribute('aria-hidden','true');
 const p=document.createElementNS(e.namespaceURI,'path');p.setAttribute('d',glyphs[k]);if(k==='dots')p.setAttribute('stroke-width','3');e.append(p);return e
}
let panel='dialogue',archived=false,folderFilter='',folders=[],listSeq=0,searchTimer,externalToken='',modern=false;
const safely=fn=>(...args)=>Promise.resolve().then(()=>fn(...args)).catch(showError);
function control(k,name,fn){
 const b=action('',fn,'more');b.append(glyph(k));b.title=name;b.setAttribute('aria-label',name);return b
}
function edit(heading,{value='',max=60,select=false,confirm=false,note='',label='保存',extra}={}){
 const d=$('editor'),field=$('editName'),options=$('editFolder');
 if(d.open)d.close();
 const anchor=editingRow?.isConnected?editingRow:null;editingRow=null;
 const focusTarget=anchor?.querySelector('.more')||document.activeElement;
 txt('editHeading',heading);txt('confirmEdit',label);txt('editNote',note);
 if(extra)$('editNote').append(node('br'),extra);
 field.hidden=select||confirm;field.maxLength=max;field.value=value;field.required=!field.hidden;
 options.hidden=!select;
 if(select){options.replaceChildren(new Option('未分类',''),...folders.map(f=>new Option(f.name,f.id)));options.value=value||''}
 return new Promise(resolve=>{
    d.onclose=()=>resolve(null);$('dismiss').onclick=()=>d.close();
    $('editForm').noValidate=true;
    const invalid=$('editError');invalid.hidden=true;
    field.removeAttribute('aria-invalid');
    field.oninput=()=>{field.removeAttribute('aria-invalid');invalid.hidden=true};
    $('editForm').onsubmit=e=>{
      e.preventDefault();
      if(!field.hidden&&!field.value.trim()){
         invalid.textContent='请输入名称';invalid.hidden=false;field.setAttribute('aria-invalid','true');field.focus();return
      }
      resolve(select?options.value:confirm?true:field.value.trim());d.close()
    };
    d.open=true;d.hidden=false;
    d.close=()=>{
       d.open=false;d.hidden=true;d.onclose?.();$('chatSurface').insertBefore(d,$('dialogue'));
       if(focusTarget?.isConnected)focusTarget.focus({preventScroll:true})
    };
    if(anchor){anchor.after(d);d.scrollIntoView({block:'nearest'})}
    if(!field.hidden){field.focus();field.select()}else (select?options:$('confirmEdit')).focus()
 })
}
const openFolders=new Set();
try{for(const key of JSON.parse(localStorage.getItem('xa.openFolders')||'[]'))openFolders.add(key)}catch{}
function rememberFolders(){localStorage.setItem('xa.openFolders',JSON.stringify([...openFolders]))}
let menuTrigger=null,editingRow=null;
function closePopups(restore=false){
 const origin=menuTrigger;
 if(origin)origin.setAttribute('aria-expanded','false');
 menuTrigger=null;
 $('rowMenu').hidden=true;
 if($('rowMenu').parentNode!==$('left'))$('left').append($('rowMenu'));
 $('attachmentMenu').hidden=true;
 $('modelMenu').hidden=true;$('mcpMenu').hidden=true;
 if(restore)origin?.focus({preventScroll:true})
}
function showMenu(trigger,actions){
 const same=menuTrigger===trigger;
 closePopups();
 if(same)return;
 const menu=$('rowMenu'),row=trigger.closest('.chatRow,.folderRow');
 menuTrigger=trigger;trigger.setAttribute('aria-expanded','true');
 menu.replaceChildren(...actions.map(([icon,label,fn])=>{
    const b=action('',()=>{editingRow=/重命名|移动到|解散/.test(label)?row:null;closePopups();return fn()});
    b.title=label;b.append(glyph(icon),node('span',label));
    return b
 }));
 menu.hidden=false;
 if(row)row.after(menu);else $('chatSurface').insertBefore(menu,$('dialogue'));
 menu.firstElementChild.focus({preventScroll:true});menu.scrollIntoView({block:'nearest'})
}
function moreButton(label,actions){
 const b=control('dots',label,()=>showMenu(b,actions));
 b.setAttribute('aria-controls','rowMenu');b.setAttribute('aria-expanded','false');return b
}
let historyOpen=false,updateSplit;
const historyKey='xunaero.historyOpen';
const phone=window.matchMedia('(max-width: 540px)');
function panelTitle(){
 const reading=panel==='knowledge';
 $('threadActions').hidden=reading||!modern||!conversation?.messages?.length;
 $('titleBar').hidden=reading;$('panelLabel').hidden=!reading;
 $('closeSources').hidden=!reading;
 $('sourcesToggle').setAttribute('aria-expanded',String(reading));
 txt('navTitle',archived?'已归档':'历史会话')
}
async function choosePanel(name){
 closePopups();
 if($('editor').open)$('editor').close();
 const previous=panel;panel=name;
 $('dialogue').inert=name==='knowledge';
 $('knowledge').hidden=name!=='knowledge';
 panelTitle();
 if(name==='knowledge'){
    $('kbSearch').focus({preventScroll:true});await loadSources()
 }else if(previous!=='dialogue')$('sentence').focus({preventScroll:true})
}
function draftMark(row){
 const badge=row.querySelector('.age');
 if(!badge)return;
 const saved=drafts.has(row.dataset.chatId);
 badge.classList.toggle('savedDraft',saved);
 badge.textContent=saved?'草稿':shortAge(+badge.dataset.updated)
}
function markCurrent(){
 for(const row of all('#library .chatRow')){
    const current=row.dataset.chatId===cid;
    row.classList.toggle('chosen',current);draftMark(row);
    const b=row.querySelector('.rowMain');
    if(current)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current')
 }
}
async function setHistory(open,{remember=true,search=false}={}){
 if(!modern)return;
 const chat=$('chat'),atEnd=chat.scrollHeight-chat.clientHeight-chat.scrollTop<8;
 const toggle=$('historyToggle');
 const hadFocus=$('chatNav').contains(document.activeElement);
 historyOpen=open;
 if(remember)localStorage.setItem(historyKey,open?'1':'0');
 closePopups();if($('library').contains($('editor')))$('editor').close();clearTimeout(searchTimer);++listSeq;
 $('left').classList.toggle('historyOpen',open);
 $('library').hidden=!open;$('railSearch').hidden=open;
 toggle.title=open?'收起历史':'展开历史';
 toggle.setAttribute('aria-label',toggle.title);
 toggle.setAttribute('aria-expanded',String(open));
 if(open){
    archived=false;folderFilter='';$('chatSearch').value='';$('chatSearch').placeholder='搜索对话';
    $('historyScroll').scrollTop=0;panelTitle()
 }
 updateSplit();
 if(atEnd)chat.scrollTop=chat.scrollHeight;
 if(search)$('chatSearch').focus({preventScroll:true});
 else if(hadFocus)toggle.focus({preventScroll:true});
 if(open){await loadHistory();$('historyScroll').scrollTop=+localStorage.getItem('xa.lastScroll')||0}
}
function sizeComposer(){
 const el=$('sentence');
 const pos=el.scrollTop,stream=$('chat');
 const attached=stream.clientHeight>0&&stream.scrollHeight-stream.clientHeight-stream.scrollTop<5;
 el.style.height='auto';el.style.height=el.scrollHeight+'px';
 el.scrollTop=document.activeElement===el&&el.selectionStart===el.value.length?el.scrollHeight:pos;
 const busy=chatting||!!conversation?.busy;
 $('submit').disabled=!el.value.trim()||busy||!!conversation?.archived;
 $('submit').classList.toggle('sending',busy);
 $('draftLength').hidden=el.value.length<el.maxLength*.8;
 $('draftLength').textContent=el.value.length+' / '+el.maxLength;
 $('submit').setAttribute('aria-busy',String(busy));
 if(attached)stream.scrollTop=stream.scrollHeight;
}
function chatHeading(){
 if(historyOpen)markCurrent();
 const d=conversation,editable=modern&&!!d?.messages?.length;
 const title=d?.title||'新对话';
 txt('chatTitle',title);
 $('threadActions').hidden=!editable||panel!=='dialogue';
 $('renameCurrent').disabled=!editable;$('renameCurrent').title=editable?title+' · 修改标题':title;
 const folder=d?.folder_id||(!cid&&draftFolder);
 txt('folderLabel',folders.find(f=>f.id===folder)?.name||'未分类');
 $('moveCurrent').hidden=!modern||(!editable&&!folder);
 $('moveCurrent').disabled=!editable;if($('chatContext'))$('chatContext').hidden=!$('moveCurrent').hidden;
 $('newChat').disabled=!!chatting&&!cid;
 $('sentence').disabled=!!d?.archived;
 $('sentence').placeholder=d?.archived?'恢复后可继续对话':chatting||d?.busy?'可先写下一条消息…':editable?'继续追问，或描述下一步改装…':'询问风洞结果，或描述改装想法…';
 sizeComposer()
}
function initSplit(){
 const main=q('main'),handle=$('resize'),root=document.documentElement;
 const mobile=window.matchMedia('(max-width: 970px)');
 const key='xunaero.chatWidthRatio';
 let fraction=Number(localStorage.getItem(key))||.30;
 function layout(save=false){
   const width=main.clientWidth||innerWidth;
   const min=Math.min(306,width*.28),max=Math.max(min,Math.min(width*.54,width-640));
   const px=Math.min(max,Math.max(min,Math.round(width*fraction)));
   handle.setAttribute('aria-valuemin',Math.round(100*min/width));
   handle.setAttribute('aria-valuemax',Math.round(100*max/width));
   handle.setAttribute('aria-valuenow',Math.round(100*px/width));
   root.style.setProperty('--left',px+'px');
   root.style.setProperty('--history-width',Math.min(280,Math.max(160,Math.round(px*.375)))+'px');
   if(save){fraction=px/width;localStorage.setItem(key,String(fraction))}
   const shown=mobile.matches?main.classList.contains('mobileChat'):!main.classList.contains('closed');
   // If the left column cannot fit both panes, keep the scene mounted at its original size behind them.
   const wideChat=shown&&historyOpen&&!mobile.matches&&px<380&&!main.classList.contains('resizing');
   main.classList.remove('focusChat');$('left').classList.toggle('onlyHistory',!!wideChat||historyOpen&&mobile.matches&&width<540);
   const t=$('toggleChat');t.setAttribute('aria-expanded',String(shown));
   t.title=shown?'收起对话栏':'打开对话栏';t.setAttribute('aria-label',t.title);
   q('.right').inert=mobile.matches&&shown;
   $('left').inert=!shown;
   closePopups();sizeComposer()
 }
 function toggle(){
   main.classList.toggle(mobile.matches?'mobileChat':'closed');
   if(!mobile.matches)localStorage.setItem('xa.chatOff',String(main.classList.contains('closed')));
   layout();
   if($('left').inert)$('toggleChat').focus({preventScroll:true});
   else $('historyToggle').focus({preventScroll:true})
 }
 updateSplit=layout;
 $('toggleChat').onclick=toggle;
 $('mobileBack').onclick=safely(()=>{
    if(main.classList.contains('focusChat'))return setHistory(false);
    toggle()
 });
 handle.onpointerdown=e=>{
    if(e.button!==0)return;
    e.preventDefault();handle.setPointerCapture(e.pointerId);main.classList.add('resizing');
    const rect=main.getBoundingClientRect();
    handle.onpointermove=ev=>{
       fraction=(ev.clientX-rect.left)/rect.width;layout()
    };
    handle.onlostpointercapture=()=>{handle.onpointermove=null;main.classList.remove('resizing');layout(true)}
 };
 handle.ondblclick=()=>{fraction=.3;layout(true)};
 handle.onkeydown=e=>{
   if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
   e.preventDefault();
   fraction=e.key==='Home'?0:e.key==='End'?1:($('left').offsetWidth+(e.key==='ArrowLeft'?-16:16))/main.clientWidth;
   layout(true)
 };
 window.addEventListener('resize',()=>layout());
 function adapt(){
   main.classList.remove('closed');
   main.classList.toggle('mobileChat',mobile.matches&&!!document.activeElement?.closest('#left :is(input,textarea,[contenteditable=true])'));
   layout()
 }
 mobile.addEventListener('change',adapt);
 if(!mobile.matches&&localStorage.getItem('xa.chatOff')==='true')main.classList.add('closed');
 layout()
}
async function refreshFolders(){folders=(await tool('folder_list')).items;chatHeading()}
async function changeChat(d,patch){
 try{
   const data=await tool('conversation_update',{conversation_id:d.conversation_id,expected_version:d.version,request_id:crypto.randomUUID(),...patch});
   if(patch.archived===true){
      $('archiveUndo')?.remove();const row=add(node('div',null,'undoLine'),node('span','已归档'));
      row.id='archiveUndo';
      row.append(action('撤销',async()=>{row.remove();await changeChat(data,{archived:false})}),action('×',()=>row.remove()));
      $('historyScroll').before(row)
   }
   if(data.conversation_id===cid){Object.assign(conversation,data);if('archived' in patch)transcript();else chatHeading()}
 }catch(e){
   if(e.message.includes('STALE_VERSION')){
      if(d.conversation_id===cid)await syncMessages();
      throw Error('此对话已在另一窗口更新，已读取最新版本。请重新确认修改。')
   }throw e
 }finally{if(historyOpen)await loadHistory()}
}
async function renameChat(d){
 const title=await edit('修改对话标题',{value:d.title});
 if(title!==null&&title!==d.title)await changeChat(d,{title})
}
async function moveChat(d){
 await refreshFolders();const v=await edit('移动到文件夹',{select:true,value:d.folder_id});
 if(v!==null&&v!==(d.folder_id||'')){if(v){openFolders.add(v);rememberFolders()}await changeChat(d,{folder_id:v})}
}
async function modifyFolder(f,remove=false){
 const args=f?{folder_id:f.id,expected_version:f.version}:{};
 if(remove){
   if(!await edit('解散“'+f.name+'”？',{confirm:true,note:'此文件夹里的对话将移回未分类，归档记录也会保留。',label:'解散'}))return;
   await tool('folder_delete',args);if(folderFilter===f.id)folderFilter='';
   if(draftFolder===f.id)draftFolder='';
   openFolders.delete(f.id);
   if(conversation?.folder_id===f.id)await syncMessages()
 }else{
   const name=await edit(f?'重命名文件夹':'新建文件夹',{max:40,value:f?.name||''});
   if(name===null)return;
   const saved=await tool(f?'folder_rename':'folder_create',{name,...args});
   if(!f){openFolders.add(saved.id);folderFilter=saved.id;rememberFolders()}
 }
 await loadHistory()
}
function shortAge(t){
 const date=new Date(t*1000),seconds=Math.max(0,(Date.now()-date)/1000);
 if(seconds<60)return '刚刚';
 if(seconds<3600)return Math.floor(seconds/60)+'分';
 if(date.toDateString()===new Date().toDateString())return date.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
 const yesterday=new Date();yesterday.setDate(yesterday.getDate()-1);
 return date.toDateString()===yesterday.toDateString()?'昨天':(date.getMonth()+1)+'/'+date.getDate()
}
function historyRow(item,showFolder=false){
 const row=node('div',null,'chatRow'+(item.id===cid?' chosen':''));
 row.dataset.chatId=item.id;row.draggable=true;
 row.ondragstart=e=>{
    e.dataTransfer.effectAllowed='move';
    e.dataTransfer.setData('application/x-aero-chat',JSON.stringify({conversation_id:item.id,version:item.version}))
 };
 const open=action('',async()=>{
    if(cid!==item.id)await openChat(item.id);else{if($('left').classList.contains('onlyHistory'))await setHistory(false);await choosePanel('dialogue')}
    if(!phone.matches)$('sentence').focus({preventScroll:true})
 },'rowMain');
 const folder=folders.find(f=>f.id===item.folder_id)?.name;
 const text=node('span',null,'rowText');
 const label=node('span',null,'truncate');
 const word=$('chatSearch').value.trim(),offset=word?item.title.toLowerCase().indexOf(word.toLowerCase()):-1;
 if(offset<0)label.textContent=item.title;
 else label.append(item.title.slice(0,offset),node('mark',item.title.slice(offset,offset+word.length)),item.title.slice(offset+word.length));
 text.append(label);
 if($('chatSearch').value.trim()&&item.summary)text.append(node('small',item.summary,'truncate'));
 else if(showFolder&&folder)text.append(node('small',folder,'truncate'));
 open.append(text,node('small',shortAge(item.updated),'age'));
 open.title=item.title+' · '+new Date(item.updated*1000).toLocaleString('zh-CN');
 if(item.id===cid)open.setAttribute('aria-current','true');
 row.append(open,moreButton('对话操作',chatActions(item)));
 open.querySelector('.age').dataset.updated=item.updated;draftMark(row);return row
}
function chatActions(item){
 const actions=[['pencil','重命名',()=>renameChat(item)],['folder','移动到文件夹',()=>moveChat(item)]];
 if(!item.archived)actions.push(['pin',item.pinned?'取消置顶':'置顶',()=>changeChat(item,{pinned:!item.pinned})]);
 actions.push([item.archived?'restore':'archive',item.archived?'恢复':'归档',()=>changeChat(item,{archived:!item.archived})]);
 return actions
}
function dropTarget(row,id){
 row.ondragover=e=>{
    if(!e.dataTransfer.types.includes('application/x-aero-chat'))return;
    e.preventDefault();row.classList.add('dragOver')
 };
 row.ondragleave=e=>{if(!row.contains(e.relatedTarget))row.classList.remove('dragOver')};
 row.ondrop=e=>{
    e.preventDefault();row.classList.remove('dragOver');
    const raw=e.dataTransfer.getData('application/x-aero-chat');
    if(!raw)return;
    safely(async()=>{
      const item=JSON.parse(raw);
      if(id)openFolders.add(id);
      await changeChat(item,{folder_id:id})
    })()
 }
}
function heading(name,icon){
 const el=node('div',null,'groupTitle');
 if(icon)el.append(glyph(icon));el.append(node('span',name));return el
}
function showFolders(seq){
 const root=$('folderStrip');
 root.replaceChildren();
 if(!folders.length)root.append(action('新建文件夹',()=>modifyFolder(),'emptyFolder'));
 for(const f of folders){
   const box=node('div',null,'folderGroup'),row=node('div',null,'folderRow'),items=node('div',null,'folderItems');
   const toggle=action('',async()=>{
      if(openFolders.has(f.id)){
         openFolders.delete(f.id);if(folderFilter===f.id)folderFilter='';
      }else{openFolders.add(f.id);folderFilter=f.id}
      rememberFolders();
      await expand()
   },'rowMain');
   toggle.append(glyph('next'),glyph('folder'),node('span',f.name,'truncate'),node('small',String(f.count),'age'));
   box.dataset.folderId=f.id;
   toggle.title=f.name+' · '+f.count+' 个对话';items.id='items-'+f.id;toggle.setAttribute('aria-controls',items.id);
   const more=moreButton('文件夹操作',[
     ['new','在此新建对话',()=>newConversation(f.id)],
     ['pencil','重命名文件夹',()=>modifyFolder(f)],
     ['delete','解散文件夹',()=>modifyFolder(f,true)]
   ]);
   const create=control('new','在'+f.name+'中新建对话',()=>newConversation(f.id));create.className='folderCompose';
   row.append(toggle,create,more);dropTarget(row,f.id);box.append(row,items);root.append(box);
   let ticket=0;
   async function expand(cursor=''){
     const open=openFolders.has(f.id),request=++ticket;
     if(items.contains($('editor')))$('editor').close();
     if(items.contains($('rowMenu')))closePopups();
     toggle.setAttribute('aria-expanded',String(open));items.hidden=!open;
     if(!open)return;
     if(!cursor)items.replaceChildren(node('div','正在读取…','emptyNote'));
     const result=await tool('conversation_list',{folder_id:f.id,cursor});
     if(seq!==listSeq||request!==ticket)return;
     if(!cursor)items.replaceChildren();
     appendPage(items,result,expand,false);
     if(!items.childElementCount)items.append(action('在此新建对话',()=>newConversation(f.id),'emptyFolder'))
   }
   if(openFolders.has(f.id))expand().catch(showError);else{items.hidden=true;toggle.setAttribute('aria-expanded','false')}
 }
}
function appendPage(root,page,next,showFolder){
 root.querySelector('.loadMore')?.remove();
 for(const item of page.items)root.append(historyRow(item,showFolder));
 if(page.next_cursor){
    const more=action('更多对话',async()=>{more.disabled=true;try{await next(page.next_cursor)}finally{more.disabled=false}},'loadMore');
    root.append(more)
 }
}
async function historyPage(args,pinned){
 let cursor=args.cursor||'',items=[];
 // The API orders pinned conversations first. Split the two regions at that boundary.
 do{
   const d=await tool('conversation_list',{...args,cursor,limit:60});
   items.push(...d.items.filter(i=>pinned==null||i.pinned===pinned));
   cursor=d.next_cursor;
   if(pinned===true&&d.items.some(i=>!i.pinned)){cursor='';break}
   if(pinned==null||pinned===false&&items.length)break
 }while(cursor);
 return {items,next_cursor:cursor}
}
async function loadHistory(cursor=''){
 const seq=cursor?listSeq:++listSeq,root=$('historyRows'),pinned=$('pinnedRows'),query=$('chatSearch').value.trim();
 const normal=!archived&&!query;
 const args={query,archived,cursor,folder_id:normal?'-':''};
 const [page,fs,pins]=await Promise.all([historyPage(args,normal?false:null),
    !cursor?tool('folder_list'):null,normal&&!cursor?historyPage({},true):null]);
 if(seq!==listSeq||!historyOpen)return;
 if(!cursor){
    if(!$('rowMenu').hidden&&$('library').contains($('rowMenu')))closePopups();
    if($('library').contains($('editor')))$('editor').close();
    rememberFolders();folders=fs.items;chatHeading();panelTitle();
    if(!folders.some(f=>f.id===folderFilter))folderFilter='';
    $('recent').hidden=!archived;$('archived').hidden=archived;
    $('folderSection').hidden=!normal;
    pinned.replaceChildren();pinned.hidden=!pins?.items.length;
    if(pins?.items.length){
       pinned.append(heading('置顶','pin'));
       for(const item of pins.items)pinned.append(historyRow(item,true))
    }
    if(normal)showFolders(seq);
    const title=heading(query?'搜索结果':archived?'已归档':'最近会话');
    if(normal){dropTarget(title,'');title.title='拖动对话到这里可移出文件夹'}
    root.replaceChildren(title)
 }
 appendPage(root,page,loadHistory,!normal);
 if(!page.items.length&&!cursor)root.append(node('p',query?'没有匹配的对话':archived?'暂无归档对话':'暂无最近会话','emptyNote'))
}
async function showCitation(x){
 if(x.run_id){const d=await tool('result_get',{run_id:x.run_id});await edit(x.title,{confirm:true,label:'关闭',note:JSON.stringify(d.values||d,null,2)});return}
 const d=await tool('citation_get',{chunk_id:x.chunk_id});const l=d.locator;
 await edit(d.title,{confirm:true,label:'关闭',note:[l.heading,l.page?'第 '+l.page+' 页':'第 '+l.line+'–'+l.end_line+' 行',d.retired?'已撤下':d.state,d.version_id,'',d.body,''].join('\n'),extra:link('下载此版本原文 ↗',d.url)})
}
async function loadSources(){
 const root=$('sources'),query=$('kbSearch').value.trim();
 const d=await tool(query?'knowledge_search':'knowledge_list',query?{text:query}:{});
 root.replaceChildren();
 for(const s of d.items){
   const r=node('div',null,'sourceItem');r.append(node('b',s.title));
   if(query)r.append(node('p',s.body.slice(0,160)),action('查看出处',()=>showCitation(s)));
   else{
     const labels={active:'已索引',pending:'等待处理',indexing:'索引中',needs_ocr:'需要 OCR',failed:'索引失败'};
     r.append(node('p',(labels[s.state]||s.state)+' · '+s.chunks+' 个片段'+(s.active_id&&s.active_id!==s.document_version_id?' · 旧版仍可检索':''),'minor'));
     r.append(action('版本',async()=>{const v=await tool('knowledge_get',{source_id:s.source_id});await edit(s.title,{confirm:true,label:'关闭',note:v.versions.map(o=>o.id+' · '+o.state+'\n'+o.created_at+'\n'+(o.error||o.sha)).join('\n\n')})}),
      action('重建索引',async()=>{await tool('knowledge_reindex',{document_version_id:s.document_version_id});await loadSources()}));
     if(s.kind.startsWith('user_'))r.append(action('更新文件',()=>pickFile(s.source_id)),action('撤下',async()=>{
       if(await edit('撤下这份资料？',{note:'已保存的历史引用继续可查。',confirm:true,label:'撤下'})){await tool('knowledge_retire',{source_id:s.source_id});await loadSources()}
     }))
   }
   root.append(r)
 }
 if(!d.items.length)root.append(node('p','没有找到匹配资料。','minor'))
}
function pickFile(id=''){$('upload').dataset.source=id;$('upload').value='';$('upload').click()}
async function uploadSource(){
 const f=$('upload').files[0];if(!f)return;
 $('upload').value='';
 if(f.size>52428800)throw Error('文件超过 50 MiB');
 $('kbSearch').value='';await choosePanel('knowledge');txt('fileNote','正在上传 '+f.name);
 const r=await fetch('/api/upload?name='+encodeURIComponent(f.name),{method:'POST',body:f});
 const d=await r.json();if(!r.ok)throw Error(d.detail||'上传失败');
 await tool('knowledge_import',{artifact_id:d.artifact_id,source_id:$('upload').dataset.source||''});
 txt('fileNote','已接收 '+f.name+'，正在本机索引。');await loadSources()
}
async function syncMessages(){
 const id=cid;if(!id)return;
 const d=await tool('conversation_messages',{conversation_id:id});
 if(cid===id){conversation=d;transcript()}
}
function initAgent(health){
 modern=health.api===2;
 for(const i of all('[data-glyph]'))i.append(glyph(i.dataset.glyph));
 $('historyToggle').onclick=safely(()=>setHistory(!historyOpen));
 $('railSearch').onclick=safely(()=>setHistory(true,{search:true}));
 $('sourcesToggle').onclick=safely(()=>choosePanel('knowledge'));
 $('closeSources').onclick=safely(()=>choosePanel('dialogue'));
 $('newFolder').onclick=safely(()=>{editingRow=$('newFolder').closest('.groupTitle');return modifyFolder()});
 $('threadActions').onclick=()=>{if(conversation)showMenu($('threadActions'),chatActions(conversation))};
 $('prompt').before($('attachmentMenu'));
 const stream=$('chat');
 const follow=()=>{$('returnLine').hidden=stream.scrollHeight-stream.clientHeight-stream.scrollTop<80};
 stream.addEventListener('scroll',follow,{passive:true});
 stream.addEventListener('toggle',follow,true);
 new ResizeObserver(follow).observe(stream);
 $('toLatest').onclick=()=>{stream.scrollTop=stream.scrollHeight;$('returnLine').hidden=true};
 $('left').addEventListener('keydown',e=>{
   if(e.isComposing||!modern)return;
   if($('editor').open){
      if(e.key==='Escape'){e.preventDefault();e.stopPropagation();$('editor').close()}
      return
   }
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
      e.preventDefault();closePopups();
      if(!historyOpen)setHistory(true,{search:true}).catch(showError);
      else{$('chatSearch').focus();$('chatSearch').select()}
   }else if(e.key==='Escape'&&e.target===$('chatSearch')&&e.target.value){
      e.preventDefault();e.stopPropagation();e.target.value='';e.target.dispatchEvent(new Event('input'))
   }else if(e.key==='ArrowDown'&&e.target===$('chatSearch')){
      e.preventDefault();all('#historyScroll .chatRow .rowMain').find(el=>el.offsetWidth)?.focus()
   }else if(e.target.matches('#library .rowMain')&&['ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault();
      const buttons=[...all('#historyScroll .rowMain')].filter(el=>el.offsetWidth);
      (buttons[buttons.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)]||$('chatSearch')).focus()
   }
 });
 $('renameCurrent').onclick=safely(()=>renameChat(conversation));$('moveCurrent').onclick=safely(()=>moveChat(conversation));
 function archiveView(on){
    archived=on;folderFilter='';$('chatSearch').value='';$('historyScroll').scrollTop=0;
    $('chatSearch').placeholder=on?'搜索归档对话':'搜索对话';return loadHistory()
 }
 $('recent').onclick=safely(()=>archiveView(false));
 $('archived').onclick=safely(()=>archiveView(true));
 $('chatSearch').oninput=()=>{clearTimeout(searchTimer);listSeq++;searchTimer=setTimeout(safely(()=>loadHistory()),160)};
 $('attach').onclick=()=>{
   const open=$('attachmentMenu').hidden;
   closePopups();if(!open)return;
   menuTrigger=$('attach');menuTrigger.setAttribute('aria-expanded','true');$('attachmentMenu').hidden=false;
   if(menuTrigger.matches(':focus-visible'))$('importSource').focus()
 };
 $('importSource').onclick=$('addFile').onclick=()=>{closePopups();pickFile()};
 $('sentence').oninput=sizeComposer;
 document.addEventListener('pointerdown',e=>{
   if(menuTrigger&&!menuTrigger.contains(e.target)&&!e.target.closest('.popMenu'))closePopups();
 });
 // The phone drawer dismisses on the exposed area without forwarding taps to Send.
 $('chatSurface').addEventListener('click',e=>{
    if(historyOpen&&phone.matches&&e.target===$('chatSurface'))setHistory(false).catch(showError)
 });

 window.addEventListener('blur',()=>closePopups());
 document.addEventListener('keydown',e=>{
   if($('editor').open||$('modal').open||e.isComposing)return;
   if(e.key==='Escape'){
      if(menuTrigger){closePopups(true);e.preventDefault()}
      else if(panel!=='dialogue'){choosePanel('dialogue').catch(showError);e.preventDefault()}
      else if(historyOpen){setHistory(false).catch(showError);e.preventDefault()}
      else if(q('main').classList.contains('mobileChat'))$('mobileBack').click()
   }
   if(menuTrigger&&e.target.tagName!=='SELECT'&&['ArrowUp','ArrowDown'].includes(e.key)){
      const buttons=all('.popMenu:not([hidden]) button:not(:disabled)');
      e.preventDefault();buttons[(buttons.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length]?.focus()
   }
 });
 document.addEventListener('focusin',e=>{
   if(menuTrigger&&e.target!==menuTrigger&&!e.target.closest('.popMenu'))closePopups()
 });
 initSplit();
 $('historyScroll').addEventListener('scroll',()=>{if(historyOpen&&!archived&&!$('chatSearch').value)localStorage.setItem('xa.lastScroll',$('historyScroll').scrollTop)});
 if(modern&&localStorage.getItem(historyKey)==='1')setHistory(true,{remember:false}).catch(showError);
 $('upload').onchange=safely(uploadSource);$('kbSearch').onkeydown=safely(e=>{if(e.key==='Enter'&&!e.isComposing)return loadSources()});
 $('kbSearch').onsearch=safely(loadSources);
 $('remote').hidden=!health.external;
 $('remote').onclick=safely(async()=>{
    if(!$('sentence').value.trim()||chatting)return;
    if(!await ensureChat())return;
    const ticket=chatSelection,text=$('sentence').value.trim();
    const d=await tool('external_preview',{conversation_id:cid,text});
    if(ticket!==chatSelection)return;
    if(!d.enabled)throw Error('外部接口未配置');
    if(await edit('仅本次发送至 '+d.host,{note:JSON.stringify(d.payload,null,2),confirm:true,label:'同意发送'})){
       if(ticket!==chatSelection||$('sentence').value.trim()!==text)return;
       externalToken=d.external_token;$('prompt').requestSubmit()
    }
 });
 if(!modern)for(const id of ['historyToggle','railSearch','sourcesToggle','attach'])$(id).hidden=true;
}
function agentEvents(stream){
 for(const k of ['source.ready','source.failed','source.retired'])stream.addEventListener(k,()=>{if(panel==='knowledge')loadSources().catch(showError)});
 for(const k of ['turn.completed','conversation','folder'])stream.addEventListener(k,e=>{
   const d=JSON.parse(e.data);
   if((k==='folder'||cid===d.id)&&!chatting)syncMessages().catch(()=>{});
   if(historyOpen)loadHistory().catch(()=>{});
   if(k==='folder')refreshFolders().catch(()=>{})
 });
}
