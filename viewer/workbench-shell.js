'use strict';
// Permanent panes, one navigation state. The same viewport survives switching work areas.
const desk=(()=>{
 const labels={vehicle:'车型',parts:'装配',speeds:'工况',analysis:'空力分析',fleetLab:'对比',jobs:'任务',projects:'项目'};
 const icons=['M3 16v-6l3-6h12l3 6v7H3z M3 10h18M6 13h2M16 13h2M5 17v3M19 17v3','M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5M12 12v10','M2 8h11c4 0 4-6 0-6q-3 0-3 3M2 12h17q5 0 2-4M2 16h11c4 0 4 6 0 6q-3 0-3-3','M3 3v18h18M6 15l4-5 4 3 6-8','M2 4h8v16H2zM14 4h8v16h-8z','M9 6h12M9 12h12M9 18h12M2 5l2 2 2-3M2 11l2 2 2-3M2 17l2 2 2-3','M2 5h8l2 3h10v12H2z'];
 const own=(id,tag='div')=>Object.assign(node(tag),{id});
 let right,stage,side,bar,mode='analysis',dataKey='loads',ready=false,editing=false,regionMode='',jobId='',latest=null;
 const scene='scenePane',sideKeys=['parts','inspectTools','lines','computePanel','rgOptions'];
 const selected=(el,on)=>el.setAttribute('aria-pressed',String(on));
 function btn(title,fn,id){const b=action(title,fn);if(id)b.id=id;return b}
 function box(id,label,fn){const b=btn(label,fn,id);b.title=label;return b}
 function select(id,label,items,fn){
    const s=own(id,'select');s.setAttribute('aria-label',label);s.title=label;
    for(const [key,name] of items)option(s,key,name);
    s.onchange=()=>fn(s.value);return s
 }
 function mount(){
   right=q('.right');stage=own('deskStage','section');side=own('inspector','section');bar=own('workRail','nav');
   bar.ariaLabel='风洞功能';
   for(const [i,[key,name]] of Object.entries(labels).entries()){
      const b=btn('',()=>navigate(key));b.dataset.work=key;b.title=name;
      const icon=glyph('panel');icon.innerHTML='<path d="'+icons[i]+'"/>';
      b.append(icon,node('span',name));bar.append(b)
   }
   bar.append(box('foldParam','‹',()=>{if(right.classList.contains('expanded')){maximize();collapseSide(false)}else collapseSide(!right.classList.contains('sideOff'))}));
   const top=q('.right .top'),menu=$('fleetControls'),tools=q('.right .tools'),modes=q('.right .modes');
   const meta=own('deskMeta');right.append(meta,stage);$('chatNav').append($('themeToggle'));meta.append($('foot'),$('importCar'),$('compareCars'),$('solveCar'),q('.checkRun'),$('files'),$('modelCredit'));
   const run=btn('计算',preflight,'deskRun');run.className='black';
   const chat=$('toggleChat');
   const foldChat=box('foldChat','‹',()=>chat.click());foldChat.title=foldChat.ariaLabel='收起对话';$('themeToggle').before(foldChat);chat.title='收起对话';
   top.replaceChildren(chat,$('legacyCar'),menu,node('span','│','topSplit'),$('choice'),node('div',null,'space'),run);
   const group=own(scene);right.append(group);dock.append(own('vehiclePane'));
   group.append(modes,$('viewer'),gpuPanel.strip(),tools);
   const chooser=select('canvasTone','三维背景',[['auto','◐ 跟随主题'],['light','◯ 浅色'],['dark','◑ 深色']],k=>{
      localStorage.setItem('xa.canvas',k);window.paintAppearance();windows().forEach(w=>w.paintAppearance?.())
   });chooser.value=localStorage.getItem('xa.canvas')||'auto';
   const layers=own('layerChecks');
   layers.append(...tools.querySelectorAll('label'));$('lines').prepend(layers);
   const views=select('cameraPick','相机视角',[['home','复位'],['front','车头'],['side','侧视'],['rear','车尾'],['top','俯视'],['base','底盘气流']],key=>setCamera({preset:key,spin:false}));
   const free=new Option('自由','');free.disabled=true;views.append(free);
   const closer=box('zoomIn','＋',()=>stepZoom(1.18)),farther=box('zoomOut','−',()=>stepZoom(1/1.18));
   closer.title=closer.ariaLabel='放大车模';farther.title=farther.ariaLabel='缩小车模';
   tools.append(farther,closer);
   tools.prepend(chooser,views);modes.append($('full'));markCamera();
   $('full').onclick=maximize;$('full').title='展开或还原视图';
   const vp=own('workBody');vp.append(group,$('regDialog'),$('speeds'),$('fleetLab'),$('engineering'),$('jobs'),own('emptyAnalysis'));
   stage.append(own('viewBar','nav'),own('viewActions','nav'),vp,$('modal'));
   $('viewBar').ariaLabel='视图切换';$('viewActions').ariaLabel='当前视图操作';
   $('viewBar').addEventListener('click',()=>{if($('modal').open)$('modal').close()},true);
   const head=add(own('sideHead'),own('sideTitle','b'),node('div',null,'space'),own('partTools'),box('sideClose','‹',()=>collapseSide(true)));
   const handle=own('sideGrip');handle.tabIndex=0;handle.role='separator';handle.ariaLabel='调整参数区宽度';handle.setAttribute('aria-orientation','vertical');
   side.append(handle,head,analysisNav(),own('modePeers'),own('inspectTools'),own('rgOptions'),$('parts'),$('lines'),$('computePanel'));
   side.querySelector('#modePeers').addEventListener('click',()=>{if($('modal').open)$('modal').close();if(side.dataset.panel!=='inspectTools')inspect()},true);
   const columns=btn('完整列',()=>{
      const full=$('rgBottom').classList.toggle('withExtras');
      columns.textContent=full?'精简列':'完整列';selected(columns,full)
   },'tableColumns');
   columns.title='显示或收起 A、B 绝对值及气动功率列';selected(columns,false);
   const dataTabs=own('dataTabs');dataTabs.append(own('dataMenu'),columns,box('restoreStage','收起视图',toggleStage),$('toggleResults'));
   dock.prepend(grip,dataTabs);
   dock.append(own('rideDock'),own('rgBottom'),own('deskInfo'),own('logSlot'),own('sheetSlot'),own('pointSlot'));
   const footer=q('.right>footer'),status=btn('准备就绪',()=>showLog(),'taskState');
   footer.replaceChildren(status,own('deskProgress','progress'),btn('查看日志',()=>showLog(),'quickLog'),node('div',null,'space'),own('queueInfo','span'),$('computeButton'),box('resetPane','恢复布局',reset));

   right.append(bar,side,stage,dock,footer,meta);meta.hidden=true;
   const context=own('chatContext','small');$('titleBar').append(context);
   const editor=$('editor');$('chatSurface').insertBefore(editor,$('dialogue'));
   $('attachmentMenu').append($('openMcp'));
   for(const id of ['modelMenu','mcpMenu'])$('dialogue').insertBefore($(id),$('prompt'));
   const mid=$('modal');mid.close=()=>{
      const undoCheck=side.classList.contains('checking')&&mode==='parts'&&!!q('#dataMenu [data-data=sheetSlot]');
      mid.open=false;mid.hidden=true;
      stage.classList.remove('reading');side.classList.remove('checking');
      if(mid.parentElement!==stage)stage.append(mid);
      if(side.dataset.panel==='inspectTools'&&$('modePeers').childElementCount)inspect();
      $('contents').replaceChildren();
      if(undoCheck)partMenu(dataKey==='logSlot'?'logSlot':'kit');
      fit()
   };
   const rg=$('regDialog');rg.close=()=>closeRegions(true);
   $('exit').textContent='返回';$('exit').title='返回工作台';
   $('left').addEventListener('focusin',()=>{q('main').dataset.focus='chat'});
   right.addEventListener('pointerdown',()=>{q('main').dataset.focus='work'},true);
   document.addEventListener('keydown',e=>{
     if(e.key!=='Escape'||e.isComposing)return;
     if(editor.open)editor.close();else if(mid.open)mid.close();else if(right.classList.contains('expanded'))maximize()
   });
   setupResize(handle);ready=true;
   window.addEventListener('resize',fit);
   new ResizeObserver(fit).observe(right);
   pick('analysis');layout('loads');statusUpdate();
   collapseSide(localStorage.getItem('xa.side')==='off'||right.classList.contains('sideOff'),false);
   if(localStorage.getItem('xa.dock')==='off')setResultsOpen(false);
   if(localStorage.getItem('xa.stage')==='off')toggleStage();
   $('deskRun').disabled=true
 }
 function fit(){
   if(!ready)return;
   const width=right.clientWidth;
   const want=Number(localStorage.getItem('xa.panelWidth'))||Math.min(368,Math.max(270,Math.min(width*.286,232+width*.07)));
   const px=Math.min(Math.max(220,want),Math.max(220,width-416));
   right.style.setProperty('--prop',Math.round(px)+'px');
   $('sideGrip').setAttribute('aria-valuenow',Math.round(px));
   const changed=right.classList.contains('narrow')!==(width<665);
   right.classList.toggle('narrow',width<665);
   const compact=width>=540&&width<665&&right.clientHeight<550;
   right.classList.toggle('landscape',compact);syncFold();
   if(width&&changed&&localStorage.getItem('xa.side')!=='off')collapseSide(width<665&&!['parts','vehicle'].includes(mode),false);
   right.classList.toggle('short',right.clientHeight<550);
   sizeDock()
 }
 function setupResize(handle){
   const set=v=>{localStorage.setItem('xa.panelWidth',Math.min(570,Math.max(220,v)));fit()};
   handle.onpointerdown=e=>{
     if(e.button!==0)return;
     e.preventDefault();handle.setPointerCapture(e.pointerId);
     const start=side.offsetWidth;
     handle.onpointermove=m=>set(start+m.clientX-e.clientX);
     handle.onlostpointercapture=()=>{handle.onpointermove=null}
   };
   handle.ondblclick=()=>{localStorage.removeItem('xa.panelWidth');fit()};
   handle.onkeydown=e=>{
     if(e.key==='Enter')handle.ondblclick();
     if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();set(side.offsetWidth+(e.key==='ArrowRight'?16:-16))}
   }
 }
 function reset(){
   for(const k of ['xa.panelWidth','xa.side','xa.stage','xa.dock','xunaero.chatWidthRatio'])localStorage.removeItem(k);
   q('main').classList.remove('closed');$('resize').ondblclick?.();right.classList.remove('stageOff','expanded');
   collapseSide(false);setResultsOpen(true);resetDock();updateStage();fit()
 }
 function maximize(){
   right.classList.toggle('expanded');right.classList.remove('stageOff');syncFold();updateStage();if($('maxRegion'))txt('maxRegion',right.classList.contains('expanded')?'还原':'展开')
 }
 function updateStage(){
   const off=right.classList.contains('stageOff');
   $('restoreStage').textContent=off?'恢复视图':'收起视图';
   if(off)setResultsOpen(true);
   localStorage.setItem('xa.stage',off?'off':'on');fit()
 }
 function toggleStage(){right.classList.toggle('stageOff');right.classList.remove('expanded');updateStage()}
 function collapseSide(off,save=true){
   right.classList.toggle('sideOff',off);
   syncFold();
   if(save)localStorage.setItem('xa.side',off?'off':'on');
   fit()
 }
 function syncFold(){
   const off=right.classList.contains('sideOff')||right.classList.contains('expanded');
   const fold=$('foldParam'),narrow=right.classList.contains('narrow')&&!right.classList.contains('landscape');
   fold.textContent=narrow?(off?'⌃':'⌄'):off?'›':'‹';fold.title=fold.ariaLabel=off?'展开参数区':'收起参数区';
   fold.setAttribute('aria-expanded',String(!off));fold.setAttribute('aria-controls','inspector');
   $('sideClose').textContent=narrow?'⌄':'‹';$('sideClose').title=$('sideClose').ariaLabel='收起参数区';
 }
 function pick(key){
   mode=key;right.dataset.work=key;$('sideTitle').textContent=labels[key];
   if(key!=='speeds')curveOrigin=false;
   $('analysisNav').hidden=key!=='analysis'&&!(curveOrigin&&key==='speeds');
   for(const b of bar.querySelectorAll('[data-work]'))selected(b,b.dataset.work===key);
   q('main').dataset.focus='work'
 }
 function content(id){
   for(const el of $('workBody').children)el.hidden=el.id!==id;
   $('workBody').dataset.panel=id;
   if(id===scene)requestAnimationFrame(()=>windows().forEach(w=>w.dispatchEvent(new Event('resize'))))
 }
 function inspect(id='inspectTools'){
   if(!['lines','computePanel'].includes(id)&&roadLab.active()){roadLab.stop();roadLab.restorePair()}
   const host=$('modePeers');
   const section=mode==='speeds'?$('studyModes'):mode==='fleetLab'?$('compareModes'):null;
   if(id==='inspectTools'){
      if(section&&section.parentNode===host&&section.home?.isConnected)section.home.firstElementChild.after(section);
      host.replaceChildren()
   }else if(section&&section.parentNode!==host){
      section.home=section.parentNode;host.replaceChildren(section)
   }
   for(const k of sideKeys)$(k).hidden=k!==id;
   $('inspector').dataset.panel=id;
   $('sideTitle').textContent=id==='computePanel'?'计算性能':id==='lines'?'流场与图层':mode==='parts'?'改装装配':labels[mode]
 }
 function group(title,...controls){return add(node('section',null,'controlGroup'),node('b',title),...controls)}
 function extra(...els){$('inspectTools').replaceChildren(...els);inspect()}
 function navigate(key){
   if(!ready)return;
   if(key==='speeds'&&curveOrigin){curveOrigin=false;$('analysisNav').hidden=true}
   if(right.classList.contains('expanded'))maximize();
   if(right.classList.contains('stageOff'))toggleStage();
   if(key===mode&&side.dataset.panel==='computePanel'){hideCompute();return}
   if(key===mode&&$('modal').open){$('modal').close();return}
   if(right.classList.contains('sideOff'))collapseSide(false,false);
   if(key===mode&&key!=='analysis'){if(side.dataset.panel==='lines')inspect();return}
   if(key==='analysis')return analysis();
   if(key==='projects')return projects();
   if(key==='fleetLab')reviewUI.detach();
   return selectTab(key==='vehicle'?'vehiclePane':key)
 }
 async function projects(options){
   await selectTab('fleetLab');if(tab!=='fleetLab')return;
   overview=null;pick('projects');$('viewBar').replaceChildren();stash();projectTools();
   menu([['info','项目概览'],['quality','质量诊断'],['logs','日志']]);await reviewUI.launch(options)
 }
 // Keep the current selection's readout when the bottom panel switches to logs and back.
 let overview=null;
 function summaryFor(owner,element){
    if(owner!==mode)return;
    overview=element;
    if(dataKey==='info')infoPanel()
 }
 function facts(pairs){
    const dl=node('dl',null,'deskFacts');
    for(const [label,value] of pairs)dl.append(node('dt',label),node('dd',value??'—'));
    return dl
 }
 function readout(labels,rows,title,pairs){
    const cell=(row,tag)=>add(node('tr'),...row.map(v=>add(node(tag),v??'—')));
    const table=add(node('table'),add(node('thead'),cell(labels,'th')),add(node('tbody'),...rows.map(r=>cell(r,'td'))));
    return add(node('div',null,'deskReadout'),add(node('div',null,'readoutGrid'),table),
      add(node('section'),node('b',title),facts(pairs)))
 }
 function vehicleFacts(){
    const live=$('vehicleFacts'),record=$('caseFacts');if(!live||!record)return;
    const car=vehicleOf(active),s=car?.spec||{},d=car?.profile?.dimensions||{},m=result?.summary||{};
    const mm=(field,meters)=>Number.isFinite(s[field])?s[field]:Number.isFinite(meters)?Math.round(meters*1000):'—';
    const dims=[mm('length_mm',d.length),mm('width_mm',d.width),mm('height_mm',d.height)];
    const quantity=(value,unit,places=0)=>Number.isFinite(value)?fmt(value,places)+' '+unit:'—';
    const base=car?.area_m2??m.area_m2;
    const spec=[['长 × 宽 × 高',dims.join(' × ')+' mm'],['轴距',quantity(mm('wheelbase_mm',m.wheelbase_m),'mm')],
       ['原车离地',quantity(mm('clearance_mm',d.clearance),'mm')],['参考面积',quantity(base,'m²',3)]];
    const fields=result?[['车速',quantity(Number.isFinite(m.speed_mps)?m.speed_mps*3.6:null,'km/h',1)],['偏航角',quantity(m.yaw_deg,'°',1)],
        ['网格单元',Number.isFinite(m.cells)?m.cells.toLocaleString('en-US'):'—']]:[['仿真状态','待求解']];
    if(live.dataset.record===JSON.stringify([spec,fields]))return;
    live.dataset.record=JSON.stringify([spec,fields]);
    live.replaceChildren(facts(spec));record.replaceChildren(facts(fields))
 }
 function projectTools(){
   extra(group('复盘范围',own('projectFacts'),btn('按当前勾选复盘',()=>reviewUI.launch(fleetUI.selection())),btn('三方案示例',()=>reviewUI.launch())),
     group('导出与下载',own('projectFiles'),$('files'),btn('查看分区与导出',()=>analysis('loads3d'))),
     group('当前车型来源',$('modelCredit')))
 }
 function stash(){
   for(const id of ['importCar','compareCars','solveCar','files','modelCredit','topState','foot']){
      const el=$(id);if(el&&$('inspectTools').contains(el))$('deskMeta').append(id==='topState'?el.parentElement:el)
   }
 }
 function layout(t){
   if(!ready)return;
   overview=null;
   $('modePeers').replaceChildren();
   if(t!=='parts')$('assemblyNote')?.remove();
   $('modal').close();closeRegions(false);stash();$('sheetSlot').replaceChildren();$('pointSlot').replaceChildren();
   right.classList.remove('expanded');syncFold();
   const key=({vehiclePane:'vehicle',under:'vehicle',lines:'analysis',loads:'analysis',engineering:'fleetLab',history:'parts'})[t]||t;
   pick(labels[key]?key:'analysis');
   if($('canvasTone'))q('.right .tools').prepend($('canvasTone'),$('cameraPick'));
   $('viewBar').replaceChildren();$('viewActions').replaceChildren();
   if(right.classList.contains('stageOff'))toggleStage();
   content(['speeds','jobs','fleetLab'].includes(t)?t:scene);
   if($('engineering').parentNode!==$('workBody')){$('workBody').append($('engineering'));$('engineering').hidden=true}
   if(t==='parts'||t==='history'){
      inspect('parts');if(t==='history')renderParts();
      partMenu(t==='history'?'history':'kit')
   }else if(t==='speeds'){
      extra(group('工况设置',add(own('studyModes'),btn('速度与计算',()=>speedUI.fromDraft()),btn('性能曲线',()=>speedUI.workbench()),btn('车高与悬架',()=>speedUI.workbench({ride:true})))),
        group('计算选项',btn('设备与调度',showCompute),btn('风道与风机',()=>{selectTab('parts');$('deviceOpen')?.click()})));
      menu([['info','工况说明'],['loads','已载入算例'],['logs','日志']])
   }else if(t==='jobs'){
      $('workBody').append($('jobs'));$('jobs').hidden=false;
      extra(group('设备负载',own('taskHardware'),btn('性能与数据集',showCompute)),group('新任务求解器',computeUI.picker()),group('任务分布',own('taskCounts')));
      menu([['info','任务概览'],['logs','日志']])
   }else if(t==='fleetLab'||t==='engineering'){
      const multi=btn('多车多方案',()=>{if(tab==='fleetLab'){resumeFleet();fleetUI.redraw();return}reviewUI.detach();return selectTab('fleetLab')});
      const twin=btn('压力与双车',()=>{if(tab!=='engineering')return selectTab('engineering')});
      selected(multi,t==='fleetLab');selected(twin,t==='engineering');
      extra(group('对比工具',add(own('compareModes'),multi,twin),$('compareCars'),$('files')));
      $('compareCars').onclick=()=>compareCars().catch(showError);
      if(t==='engineering'){
        $('inspectTools').append($('engineering'));$('engineering').hidden=false
      }else if($('engineering').parentNode!==$('workBody')){$('workBody').append($('engineering'));$('engineering').hidden=true}
      menu([['info','对比明细'],['logs','日志']])
   }else if(t==='vehiclePane'||t==='under'){
      extra(group('车型档案',own('vehicleFacts'),add(node('div',null,'deskPair'),$('importCar'),btn('标定与尺寸',async()=>showCalibration(await tool('vehicle_get',{vehicle_id:vehicleOf(active).vehicle_id})))),$('solveCar')),
        group('当前算例',own('caseFacts'),$('topState').parentElement,add(node('details'),node('summary','算例与求解信息'),$('foot'))),
        group('模型来源',$('modelCredit')));
      vehicleFacts();
      menu([['loads','整车载荷'],['under','车底测站'],['logs','日志']],t==='under'?'under':'loads')
   }else{
      general();
      menu([['loads','整车载荷'],['under','车底测站'],['quality','质量诊断'],['conclusion','结论'],['logs','日志']]);
      if(t==='lines')openLayers();if(t==='loads'&&dirty())empty()
   }
   if(right.classList.contains('narrow')&&t!=='lines')autoFit();
   fit()
 }
 function autoFit(){
    if(['parts','vehicle','speeds'].includes(mode))collapseSide(false,false)
 }
 let curveOrigin=false;
 function analysisNav(){
    const nav=own('analysisNav','nav');nav.ariaLabel='空力分析工具';
    const items=[['loads3d','分区下压力'],['region','阻力贡献'],['drag','阻力分解'],
       ['wake','车尾流场'],['separation','分离迹象'],['layers','流场与图层'],
       ['efficiency','效率图'],['balance','轴荷平衡'],['curve','车速曲线']];
    for(const [key,text] of items){
       const b=btn(text,()=>{
         if($('modal').open)$('modal').close();
         if(side.dataset.panel==='computePanel')hideCompute();
         if(key==='drag')return drag();
         if(['loads3d','region','wake','separation'].includes(key))return analysis(key);
         return viewPage(key)
       });
       b.dataset.analysis=key;
       if(key==='drag')b.title='阻力系数分解';
       nav.append(b)
    }
    return nav
 }
 function general(){
    const title=own('renderDevice','b');
    const list=own('renderFacts','dl');list.className='deskFacts';
    for(const [key,label] of [['renderSurface','车身渲染'],['renderVolume','实时流场'],['renderPixels','渲染尺寸'],['renderSpeed','帧率']]){
       list.append(node('dt',label),own(key,'dd'))
    }
    extra(group('三维渲染',title,list),group('视图设置',btn('压力色标与流场参数',openLayers),btn('车辆动态与四轮载荷',()=>{
       openLayers();$('roadMotion').open=true;$('lines').scrollTop=0
    })));
    viewTabs('scene');gpuPanel.stripState()
 }
 // Keep the navigation level independent of the current renderer and its tool palette.
 let studyHasPlot=false,previousInspect='inspectTools';
 function viewTabs(active){
    const row=$('viewBar');
    if(!row.querySelector('[data-view-page]')){
      row.replaceChildren();
      for(const [key,label] of [['scene','三维'],['layers','流场'],['zones','分区'],['efficiency','效率图'],['balance','轴荷平衡'],['curve','车速曲线']]){
         const b=btn(label,()=>viewPage(key),key==='layers'?'gpuLayers':undefined);
         b.dataset.viewPage=key;row.append(b)
      }
    }
    for(const b of row.querySelectorAll('[data-view-page]'))selected(b,b.dataset.viewPage===active);
    for(const b of $('analysisNav').children)selected(b,b.dataset.analysis===(active==='zones'?regionMode:active))
 }
 function viewPage(key){
    if($('modal').open)$('modal').close();
    if(right.classList.contains('expanded'))maximize();
    if(right.classList.contains('stageOff'))toggleStage();
    if(key==='curve'){
       if(tab==='speeds'&&studyHasPlot){inspect();content('speeds');viewTabs('curve');return}
       curveOrigin=mode==='analysis'||curveOrigin;
       return speedUI.workbench()
    }
    if(key==='scene'||key==='layers'){
       if(tab==='speeds'){
          content(scene);viewTabs(key);
          if(key==='layers')openLayers();else inspect();
          return
       }
       if(key==='layers')return openLayers();
       if(tab==='loads'&&!regionMode&&!$('scenePane').hidden){
          inspect();viewTabs('scene');collapseSide(false,false);return
       }
       return selectTab('loads')
    }
    if(side.dataset.panel==='computePanel')hideCompute();
    return analysis(key==='zones'?'loads3d':key)
 }
 function drag(){if(archive)return dragUI.open(archive.run_id,$('rgA').value);if(!result||dirty())return empty();return dragUI.open(active,comparison&&ref!==active?ref:'')}
 function openLayers(){
    if($('modal').open)$('modal').close();
    if(regionMode||mode==='analysis'&&$('scenePane').hidden)selectTab('loads');
    if(mode==='analysis'||tab==='speeds')viewTabs('layers');
    inspect('lines');collapseSide(false,false)
 }
 function showCompute(){if(right.classList.contains('expanded'))maximize();if(side.classList.contains('checking'))$('modal').close();if(side.dataset.panel!=='computePanel')previousInspect=side.dataset.panel;inspect('computePanel');collapseSide(false,false);computeUI.refresh?.()}
 function hideCompute(){
   if(side.dataset.panel!=='computePanel')return;
   if(regionMode)inspect('rgOptions');else if(mode==='parts')inspect('parts');else inspect(previousInspect==='lines'?'lines':'inspectTools')
 }
 function empty(){
    menu([['missing','数据说明'],['logs','日志']]);
    const preview=dirty();
    $('emptyAnalysis').replaceChildren(node('h2',preview?'装配草稿尚未计算':'当前方案暂无可用末场'),
      node('p','需要同车型的已发布风洞结果。可从顶部选择已有算例，或检查工况后再计算。'),
      btn('查看工况',()=>selectTab('speeds')),btn('返回装配',()=>selectTab('parts')));
    content('emptyAnalysis');
    $('deskInfo').replaceChildren(node('p',preview?'草稿只包含装配几何，计算前不显示压力和载荷。':'尚无压力或载荷数据，请完成原车基线。'))
 }
 function dirty(){return modern&&signature(draft,disabledParts)!==signature(visibleParts())}
 async function analysis(start='loads3d'){
    if(regionMode&&$('regDialog').open){
       const button=q('[data-region-mode="'+start+'"]');
       if(button){button.click();return}
    }
    if(tab!=='loads'||regionMode)selectTab('loads');
    if(side.dataset.panel==='lines')inspect();
    if(!result||dirty()||!Number.isFinite(result.summary?.loads?.Cd??runs.find(r=>r.run_id===active)?.Cd??0))return empty();
    return regionUI.open(active,ref!==active&&comparison?ref:'',start)
 }
 function beginRegions(){
   if(tab!=='loads')selectTab('loads');
   if($('canvasTone'))q('.right .tools').prepend($('canvasTone'));
   $('modal').close();pick('analysis');viewTabs('zones');$('viewActions').replaceChildren();content('regDialog');
   const rg=$('regDialog');rg.open=true;rg.hidden=false;
   right.classList.remove('stageOff','expanded');
   regionMode='loading';$('rgOptions').replaceChildren();$('rgBottom').replaceChildren();
   inspect('rgOptions');
   menu([['rgBottom','分区贡献'],['loads','整车载荷'],['quality','质量诊断'],['conclusion','结论'],['logs','日志']]);
   if(!right.classList.contains('narrow'))collapseSide(false,false);
 }
 function closeRegions(back){
   $('regionalNote')?.remove();
   const el=$('regDialog');if(!el.open)return;
   el.open=false;el.onclose?.();el.replaceChildren();el.hidden=true;regionMode='';unpin();
   $('rgOptions').replaceChildren();$('rgBottom').replaceChildren();
   if(back)selectTab('loads')
 }
 let dual=false,archive=null,picking=true;
 function pinArchive(){
    if(!archive)return;
    const v=$('vehicle'),c=$('choice');
    v.value=archive.vehicle_id;v.disabled=true;
    c.replaceChildren(new Option(archive.scheme+' · '+archive.speed_kmh+' km/h · 只读',archive.run_id));
    c.title=c.selectedOptions[0].textContent;c.disabled=true;$('deskRun').disabled=true
 }
 function unpin(){
    if(!archive)return;
    archive=null;$('choice').disabled=false;fillChoices();update()
 }
 async function bindCase(row,a){
    $('regionalNote')?.remove();unpin();
    const id=row.run_id;
    $('rgFilters').replaceChildren();$('rgBottom').replaceChildren(node('p','读取分区结果…'));
    if(!runs.some(r=>r.run_id===id)||dirty()||(a&&!runs.some(r=>r.run_id===a))){
       archive=row;pinArchive();menu([['rgBottom','分区贡献'],['logs','日志']]);return
    }
    menu([['rgBottom','分区贡献'],['loads','整车载荷'],['quality','质量诊断'],['conclusion','结论'],['logs','日志']]);
    if(id===active&&ref===(a||id))return;
    if(id!==active){storeDraft();current=null;disabledParts.clear();draft=structuredClone(runs.find(r=>r.run_id===id).parameters||{})}
    ref=a||id;split=false;await display(id);
    if(id===active&&!chatting){const scroll=$('chat').scrollTop;transcript();$('chat').scrollTop=scroll}
 }
 function fold(title,open,...children){
    const d=add(node('details',null,'controlGroup foldGroup'),node('summary',title),...children);
    d.open=open;return d
 }
 function placeRegions(top,a,b,download,close){
   const subject=fold('分析对象',true,add(node('label','A　参照方案'),a),add(node('label','B　当前方案'),b));
   $('rgOptions').replaceChildren(subject,own('rgFilters'),fold('数据与导出',false,download,btn('阻力系数分解',drag),close));
   close.textContent='返回整车三维';top.remove();
 }
 function regionControls(k,buttons,actions,lower,deck,pair){
    if(!$('regDialog').open)return;
    regionMode=k;viewTabs(['efficiency','balance'].includes(k)?k:'zones');
    const row=$('viewActions'),controls=$('rgFilters');
    const keys=['loads3d','region','density','wake','separation'];
    const sub=select('analysisField','分析指标',keys.map(m=>[m,buttons.find(b=>b.dataset.regionMode===m).textContent]),m=>buttons.find(b=>b.dataset.regionMode===m).click());
    sub.value=keys.includes(k)?k:'loads3d';
    const switchView=d=>{dual=d;if(!keys.includes(regionMode))sub.onchange();sync()};
    const single=btn('单车',()=>switchView(false)),pairBtn=btn('双车',()=>switchView(true));
    const onPhone=btn('切换 A / B',()=>{if(!dual)switchView(true);deck.classList.toggle('phoneA');onPhone.textContent=deck.classList.contains('phoneA')?'切到 B':'切到 A'},'swapPhone');
    onPhone.hidden=!pair;
    pairBtn.disabled=!pair;
    const sync=()=>{deck.classList.toggle('onlyB',!dual||!pair);selected(single,keys.includes(regionMode)&&(!dual||!pair));selected(pairBtn,keys.includes(regionMode)&&dual&&pair)};
    sync();
    const hiddenTabs=add(own('plotTriggers'),...buttons.filter(b=>!keys.includes(b.dataset.regionMode)));hiddenTabs.hidden=true;
    const view=$('rgCamera')||actions.querySelector('#rgCamera'),reset=$('rgReset')||actions.querySelector('#rgReset');
    const max=btn(right.classList.contains('expanded')?'还原':'展开',maximize,'maxRegion');
    row.replaceChildren(single,pairBtn,onPhone,hiddenTabs,sub,node('div',null,'space'),$('canvasTone'),view,reset,max);
    const fieldButtons=add(node('div',null,'fieldsNav'),...buttons.filter(b=>keys.includes(b.dataset.regionMode)));
    fieldButtons.hidden=true;
    const enabled=own('pickRegion','input');enabled.type='checkbox';enabled.checked=picking;enabled.onchange=()=>{picking=enabled.checked};
    const pickRow=add(node('label',null,'pickRow'),enabled,'点击车身定位分区');pickRow.hidden=!keys.includes(k)||k==='wake';
    const display=fold('显示设置',controls.querySelector('details')?.open??true,fieldButtons,actions,pickRow);
    display.classList.toggle('forceFields',k==='loads3d');
    const more=fold('流场与图层',controls.children[1]?.open??false,btn('压力 Cp / 网格',()=>selectTab('loads')),btn('气流与显示选项',()=>selectTab('lines')));
    const rangeText=own('rangeNote','small');
    const scale=fold('色标范围',controls.children[2]?.open??false,rangeText);
    const showScale=()=>{
       const ramp=q('#regDialog .rgLegend .rgRamp');
       rangeText.textContent=ramp?[ramp.previousElementSibling?.textContent,ramp.nextElementSibling?.textContent].join('　至　'):'请切换至带色标的三维视图。'
    };
    scale.ontoggle=showScale;queueMicrotask(showScale);
    controls.replaceChildren(display,more,scale);
    $('rgBottom').replaceChildren(lower);
    if(dataKey!=='rgBottom')showData('rgBottom',false);
    workSession.schedule()
 }
 function partMenu(key){
   menu([['kit','装配清单'],['checks','安装检查'],['history','装配版本'],['logs','日志']],key)
 }
 function menu(items,key){
   const list=$('dataMenu'),target=key||items[0][0];
   const links=new Map(items);
   // Contextual readouts are additional tabs. They never replace the parent menu.
   const baseline={
     analysis:[['loads','整车载荷'],['under','车底测站'],['quality','质量诊断'],['conclusion','结论']],
     speeds:[['info','工况说明'],['loads','已载入算例']],
     parts:[['kit','装配清单'],['checks','安装检查'],['history','装配版本']],
     fleetLab:[['info','对比明细']]
   };
   const full=new Map(baseline[mode]||[]);
   for(const [k,name] of links)if(k!=='logs')full.set(k,name);
   if(mode==='analysis'&&!full.has('rgBottom'))full.set('rgBottom','分区贡献');
   if(links.has('logs'))full.set('logs','日志');
   const old=new Map([...list.children].map(b=>[b.dataset.data,b]));
   const order=[...full].map(([k,name])=>{
      const b=old.get(k)||btn(name,()=>k==='rgBottom'&&!regionMode?analysis():showData(k));
      b.dataset.data=k;b.textContent=name;
      const invalid=mode==='analysis'&&(archive||links.has('missing'))&&['loads','under','quality','conclusion','rgBottom'].includes(k)&&!links.has(k);
      b.disabled=!!invalid;b.title=invalid?'当前工况没有对应的整车归档数据':name;
      return b
   });
   list.replaceChildren(...order);
   showData(target,false)
 }
 function showData(key,expand=true){
   if(expand&&right.classList.contains('expanded'))maximize();
   if(expand){
      if(right.matches('.narrow.short:not(.stageOff)'))toggleStage();
      else if(right.matches('.narrow:not(.sideOff)'))collapseSide(true,false);
      setResultsOpen(true)
   }
   if(key==='logs')return showLog();
   dataKey=key;
   const panel=['rideDock','loads','under','history','rgBottom','logSlot','sheetSlot','pointSlot'].includes(key)?key:'deskInfo';
   for(const id of ['rideDock','loads','under','history','rgBottom','deskInfo','logSlot','sheetSlot','pointSlot'])$(id).hidden=panel!==id;
   if(panel==='deskInfo')infoPanel();
   if(panel==='rideDock')roadDock.draw();
   if(key==='history')renderHistory().catch(showError);
   for(const el of all('#dataMenu button'))selected(el,el.dataset.data===key||el.dataset.data==='logs'&&key==='logSlot');
   const current=q('#dataMenu button[aria-pressed=true]');
   if(current){
      const list=$('dataMenu');
      const r=current.getBoundingClientRect(),bounds=list.getBoundingClientRect();
      if(r.left<bounds.left||r.right>bounds.right)list.scrollLeft+=r.left-bounds.left-8
   }
   sizeDock()
 }
 function infoPanel(){
   const dest=$('deskInfo');
   if(dataKey==='info'&&overview){
      if(dest.firstChild!==overview)dest.replaceChildren(overview);
      return
   }
   dest.replaceChildren();
   const row=(...texts)=>add(node('tr'),...texts.map(x=>node('td',x)));
   if(dataKey==='kit'){
      const table=node('table'),hs=['部位','零件','弦长 mm','攻角 °','高度 mm','使用状态'];
      table.append(add(node('thead'),add(node('tr'),...hs.map(h=>node('th',h)))));
      const body=node('tbody');table.append(body);
      for(const [k,p] of Object.entries(draft).sort(([a,x],[b,y])=>zoneNames.indexOf(partZone(a,x))-zoneNames.indexOf(partZone(b,y)))){
         const tr=row(partZone(k,p),garageUI.label(vehicleOf(active),k),p.chord_mm??'—',p.geometric_angle_deg??p.angle_deg??'—',p.height_mm??'—',disabledParts.has(k)?'已停用':'已启用');
         tr.onclick=()=>revealPart(k);body.append(tr)
      }
      const text=dirty()?'当前草稿 · 待计算':result?'当前方案':'装配待检查';
      dest.append(add(node('div',null,'kitReport'),Object.keys(draft).length?table:node('p','当前为原车，在装配区勾选零件开始编辑。'),add(node('section'),node('b',text),node('p',Object.keys(draft).filter(k=>!disabledParts.has(k)).map(k=>garageUI.label(vehicleOf(active),k)).join(' + ')||'原车'),node('small',dirty()?'当前仅预览几何，计算后更新载荷。':'修改参数会保留原方案，可另存为新方案。'))));
      roadLab.rapid();
   }else if(dataKey==='checks'){
      dest.append(node('b','安装与间隙检查'),node('p','正式校验将生成装配几何，请先核对尺寸。'),btn('校验装配',()=>$('fitPreview')?.click()),btn('方案迁移与检查',()=>$('fitTransfer')?.click()))
   }else if(dataKey==='quality'){
      dest.append(node('b','质量诊断'),node('p',$('hint').textContent+' · '+$('foot').textContent),btn('查看质量明细',quality));
      const why=q('#loads .qaWhy');if(why)dest.append(btn('对比诊断',()=>why.click()))
   }else if(dataKey==='conclusion'){
      const yes=!$('conclusion').hidden;
      dest.append(node('b','计算结论'),node('p',comparison?.explanation||comparison?.conclusion||'请载入两个已完成计算、可比较的方案。'));
      if(yes)dest.append(btn('查看详细结论',()=>$('conclusion').click()))
   }else if(mode==='jobs')dest.append(node('b','任务概览'),node('p',jobs.filter(j=>!end(j)).length+' 个待处理或运行中 · '+jobs.length+' 条任务记录'),btn('查看性能与数据集',showCompute));
   else if(mode==='speeds')dest.append(node('b','工况与计算'),node('p','按车型、方案和车速选择工况。提交前核对复用结果与新增计算数量。'),btn('从当前装配设置车速',()=>speedUI.fromDraft()));
   else dest.append(node('b',mode==='projects'?'工程复盘':'方案对比'),node('p','选择同车参照进行差分，跨车型结果并列显示。点击实算点查看来源与明细。'))
 }
 function inline(title,...els){
    const el=$('modal');
    const check=/预检|确认计算|确认提交/.test(title);
    side.classList.toggle('checking',check);stage.classList.toggle('reading',!check);
    if(check&&mode==='speeds'&&$('studyModes')?.parentNode!==$('modePeers')){
      const tabs=$('studyModes');if(tabs){tabs.home=tabs.parentNode;$('modePeers').replaceChildren(tabs)}
    }
    if(check){
      right.classList.remove('expanded');collapseSide(false,false);side.append(el)
    }else stage.append(el);
    el.hidden=false;el.open=true;
    right.classList.remove('stageOff');$('modalTitle').textContent=title;$('contents').replaceChildren(...els);
    $('contents').scrollTop=0;fit()
 }
 function confirmHere(title,text,yes){
    const ok=btn('确认',async()=>{if(ok.disabled)return;ok.disabled=true;$('modal').close();await yes()});
    ok.className='black';
    inline(title,node('p',text),ok,btn('取消',()=>$('modal').close()))
 }
 function sheet(title,el){
    $('sheetSlot').replaceChildren(el);menu([['sheetSlot',title],['logs','日志']])
 }
 function speedView(kind,form,details,points){
    if(tab!=='speeds')return;
    if(side.dataset.panel==='lines')inspect();
    const prior=$('studyHistory')?.closest('.sweepHead');
    if(prior)$('speeds').prepend(prior);
    $('studyForm')?.remove();
    const dest=own('studyForm');
    if(form){dest.append(...form);$('inspectTools').firstElementChild.after(dest)}
    const updateMode=()=>{
       const index=kind!=='performance'?0:dest.querySelector('.ridePanel:not([hidden])')?2:1;
       [...$('studyModes').children].forEach((b,i)=>selected(b,i===index))
    };
    updateMode();dest.querySelector('#rideToggle')?.addEventListener('click',updateMode);
    const more=$('inspectTools').lastElementChild;
    more.querySelector('[data-compute-pick]')?.remove();
    if(kind!=='new')more.querySelector('b').after(computeUI.picker());
    $('pointSlot').replaceChildren();
    if(details&&points){
       $('sheetSlot').replaceChildren(details);$('pointSlot').append(points);
       menu([['sheetSlot','性能明细'],['pointSlot','实算点'],['logs','日志']])
    }else if(details)sheet(kind==='new'?'工况清单':'性能明细',details);
    else menu([['info','工况说明'],['loads','已载入算例'],['logs','日志']]);
    studyHasPlot=kind!=='new';
    if(kind==='new'){
       const head=$('speeds').querySelector('.sweepHead');
       if(head)dest.prepend(head);
       content(scene);viewTabs('scene');$('viewActions').replaceChildren();
       if(right.clientWidth<665)collapseSide(false,false)
    }else{
       const head=$('studyHistory')?.closest('.sweepHead');
       if(head)$('speeds').prepend(head);
       content('speeds');viewTabs('curve');$('viewActions').replaceChildren()
    }
 }
 function swapScene(){
   if(!['speeds','fleetLab'].includes(tab))return;
   const parent=tab;
   content(scene);
   if(parent==='speeds'){viewTabs('scene');return}
   fleetTabs('scene')
 }
 function fleetTabs(active){
    const row=$('viewBar');
    if(!q('#viewBar [data-comparison]')){
       row.replaceChildren();
       for(const [key,label] of [['chart','对比图表'],['scene','三维'],['layers','流场']]){
          const b=btn(label,()=>{
             if(key==='chart'){resumeFleet();fleetUI.redraw();return}
             content(scene);
             if(key==='layers')openLayers();else inspect();
             fleetTabs(key)
          },key==='layers'?'gpuLayers':undefined);
          b.dataset.comparison=key;row.append(b)
       }
    }
    for(const b of row.children)selected(b,b.dataset.comparison===active)
 }
 function resumeFleet(){
    if(mode!=='fleetLab'||tab!=='fleetLab')return;
    inspect();
    if(fleetUI.scene())speedUI.resetView();
    content('fleetLab');fleetTabs('chart')
 }
 function fleetFilter(el){
    if(tab!=='fleetLab'||mode!=='fleetLab')return;
    $('inspectTools').querySelector('.flOptions')?.remove();
    $('inspectTools').prepend(el)
 }
 async function preflight(){
   if(archive||saving||$('deskRun').disabled)return;
   if(tab==='speeds'){
      const action=$('submitSweep')||$('pfPlan');
      if(action&&!action.disabled){action.click();return}
      return inline('工况预检',node('p','请先选择速度、方案及参照，在工况区检查计算清单。'))
   }
   if(tab!=='parts')selectTab('parts');
   if(!validConfiguration()){collapseSide(false,false);return}
   const check=$('fitRun'),progress=node('p','核验安装位置、离地间隙和干涉…');
   inline('计算预检 · 未提交',progress,btn('取消',()=>$('modal').close()));
   if(check?.disabled){
      await stlUI.whenChecked();
      if(tab!=='parts'||!check.isConnected||!progress.isConnected)return;
      if(check.disabled)return inline('计算预检',node('p',q('#parts .draftState')?.textContent||'请检查零件尺寸或重试。'),btn('重新检查',()=>{$('modal').close();renderParts()}))
   }
   progress.textContent='核对可复用结果和预计任务数…';
   const v=vehicleOf(active),planned=$('fitRef')?.value||v.baseline_id;
   const names=Object.keys(draft).filter(k=>!disabledParts.has(k)).map(k=>garageUI.label(v,k));
   const backend=computeUI.backend();
   const same=runs.find(r=>vehicleOf(r.run_id)?.vehicle_id===v.vehicle_id&&signature(r.parameters||{})===signature(draft,disabledParts));
   const go=btn('确认计算',async()=>{
      if(go.disabled)return;
      if(v.vehicle_id!==vehicleOf(active)?.vehicle_id||stamp!==signature(draft,disabledParts)||backend!==computeUI.backend()||planned!==($('fitRef')?.value||v.baseline_id))throw Error('计算条件已变更，请重新预检');
      go.disabled=true;$('modal').close();await manualFit('solve')
   });
   const stamp=signature(draft,disabledParts);go.className='black';
   const facts=[node('h3',v.name),node('p',names.join(' + ')||'原车'),node('p','108 km/h　·　零偏航　·　'+computeUI.label(backend)),
      node('p','参照　'+($('fitRef')?.selectedOptions[0]?.textContent||'原车')),
      node('p',same?'1 组工况有历史装配可核对，最终复用取决于计算设置。':v.baseline_id?'1 组工况 · 预计新增 1 次计算':'需建立原车基线，预计新增 '+(names.length?2:1)+' 次计算')];
   if(v.baseline_id){
      const target=active;
      const plan=await tool('study_plan',{vehicle_id:v.vehicle_id,parts:structuredClone(draft),disabled:[...disabledParts],reference:planned===v.baseline_id?'':planned,speeds_kmh:[108],backend});
      if(!progress.isConnected||target!==active||tab!=='parts'||stamp!==signature(draft,disabledParts))return;
      facts[4].textContent=plan.total+' 组工况 · 新算 '+plan.counts.new+' · 复用 '+plan.counts.cached+' · 共用任务 '+plan.counts.shared
   }
   if(same)facts.push(btn('查看历史结果',()=>{ref=planned||same.run_id;return caseSelect(same.run_id)}));
   const table=node('table');
   const cells=(tag,vals)=>add(node('tr'),...vals.map(v=>node(tag,v)));
   table.append(add(node('thead'),cells('th',['车型','方案','工况与求解器','对比对象','任务预算'])),
     add(node('tbody'),cells('td',facts.slice(0,5).map(e=>e.textContent))));
   sheet('工况清单',table);
   inline('计算预检 · 未提交',...facts,go,btn('多车速与姿态',()=>speedUI.fromDraft()),btn('返回调整',()=>$('modal').close()))
 }
 let stageDetail=null;
 function statusUpdate(task,schedule,detail){
    if(!ready)return;
    const j=task||jobs.find(x=>!end(x)&&x.stage!=='queued')||jobs.find(x=>!end(x));
    if(detail)stageDetail=detail;
    const step=stageDetail&&j&&j.job_id===stageDetail.job_id&&j.stage===stageDetail.stage?stageDetail:null;
    const total=step?.steps||j?.total_steps||j?.steps||1000,progress=$('deskProgress');
    progress.hidden=!j;progress.removeAttribute('value');
    const count=step?.step??j?.step;
    if(j?.stage==='solving'&&Number.isFinite(count)){progress.max=total;progress.value=count}
    else if(step?.total>0&&step.index>0){progress.max=step.total;progress.value=step.index-1}
    const countLabel=j?.stage==='solving'&&Number.isFinite(count)?count+' / '+total:step?.total>0?step.index+' / '+step.total:'';
    const label=j?[step?.label||states[j.stage]||j.stage,countLabel,step?.elapsed_s!=null?Math.floor(step.elapsed_s)+' s':'',j.name].filter(Boolean).join(' · '):latest?(latest.stage==='completed'?'✓ ':'')+(latest.name||latest.job_id)+(latest.stage==='completed'?' · 查看结果':' · '+(states[latest.stage]||latest.stage)+' · 日志'):result?'✓　历史算例已载入':'待计算';
    txt('taskState',label);$('taskState').title=label;
    txt('queueInfo','排队 '+(schedule?.queued??jobs.filter(x=>x.stage==='queued').length));
    $('taskState').onclick=safely(async()=>{
       if(j)return showLog(j,'phase:'+j.stage);
       if(!latest)return showLog();
       const item=latest;latest=null;
       if(item.stage!=='completed')return showLog(item);
       if(item.device_key)return devices.report(item.job_id);
       if(item.speed_key)return speedUI.openStudy(item);
       if(item.run_id){workSession.save();ref=item.compare_to||stockTag(item.run_id);return caseSelect(item.run_id,false)}
       return selectTab('jobs')
    })
 }
 function done(j){
   latest={...j,name:(cid&&!conversation?.jobs?.includes(j.job_id)?'其他任务 · ':'')+(j.name||j.job_id)};
   statusUpdate()
 }
 async function showLog(j,stage=''){
    if(!j)j=jobs.find(e=>!end(e))||jobs.find(e=>e.run_id===active)||jobs.find(e=>e.job_id===jobId)||jobs[0];
    if(!j){selectTab('jobs');return}
    jobId=j.job_id;showData('logSlot');
    return speedUI.openLog(j,stage)
 }
 function update(){
   if(!ready)return;
   if(mode==='vehicle')vehicleFacts();
   const summary=$('chatContext');
   if(summary){
      const car=vehicleOf(active);
      const name=archive?.name||[car?.name,$('choice')?.selectedOptions[0]?.textContent].filter(Boolean).join(' · ');
      summary.title=summary.textContent=name;summary.hidden=!name||!$('moveCurrent').hidden
   }
   $('deskRun').disabled=!modern||!fleet.length||saving;
   pinArchive();statusUpdate();if(dataKey==='kit'||dataKey==='info')infoPanel()
 }
 function snapshot(){return {tool:mode,view:regionMode,data:dataKey,job:jobId}}
 // Only supply the assembly readout when the conversation has no messages.
 function partNote(v,keys,changed,invalid){
    if(tab!=='parts'||!v||conversation?.messages?.length||chatting||blankChat||!keys.length||q('#chat .jobMessage')){
       $('assemblyNote')?.remove();return
    }
    const sorted=[...keys].sort((a,b)=>zoneNames.indexOf(partZone(a,draft[a]))-zoneNames.indexOf(partZone(b,draft[b])));
    const id=JSON.stringify([v.vehicle_id,sorted]);
    let note=$('assemblyNote');
    if(!note||note.dataset.for!==id){
       note?.remove();note=own('assemblyNote','section');note.dataset.for=id;
       const actions=node('div',null,'answerLinks');
       actions.append(btn('定位'+garageUI.label(v,sorted[0]),()=>revealPart(sorted[0])),btn('查看工况',()=>speedUI.fromDraft()));
       note.append(node('small'),node('p'),node('div',null,'answerMetrics'),node('p'),actions);
       $('chat').prepend(note)
    }
    const [source,description,stats,hint]=note.children;
    source.textContent=changed?'正在编辑装配草稿':'已读取当前装配';
    description.textContent='已启用 '+sorted.length+' 个零件。'+sorted.map(k=>partZone(k)+'安装'+garageUI.label(v,k)).join('，')+'。';
    const lines=[];
    for(const k of sorted){
       const record=draft[k],fields=templates[k].fields;
       const ordered=[...new Set(['geometric_angle_deg','angle_deg','height_mm','length_mm','width_mm',...Object.keys(fields)])];
       const primary=ordered.filter(f=>typeof record[f]==='number'&&fields[f]&&f!=='position_x_mm');
       for(const f of primary.slice(0,Math.min(record.angle_deg!=null?1:2,Math.max(1,4-sorted.length)))){
          const meta=templates[k].parameters?.[f],unit=meta?.unit??(f.endsWith('_deg')?'°':f.endsWith('_mm')?'mm':'');
          const label=garageUI.label(v,k)+(meta?.label||fieldNames[f]||f);
          lines.push(add(node('div'),node('span',label),node('b',record[f]+(unit==='°'?unit:unit?' '+unit:''))));
       }
    }
    stats.replaceChildren(...lines);stats.hidden=!lines.length;
    hint.textContent=invalid?'请先修正超出范围的尺寸。':'拖动滑块即可预览。确认工况并计算后，可以查看前后轴载荷与风阻变化。'
 }
 function regionNote(d,focus){
   const output=q('#chat .reportMessage');
   if(!output||!d.reference||d.candidate.run_id!==active||d.reference.run_id!==ref)return;
   const top=d.rows.filter(r=>Number.isFinite(r.delta?.down_N)).sort((x,y)=>Math.abs(y.delta.down_N)-Math.abs(x.delta.down_N))[0];
   if(!top)return;
   const data=d.delta_loads;
   if(!data||comparison?.diagnostic?.reason)return;
   const note=own('regionalNote','section');
   const quality=[d.reference,d.candidate].some(x=>x.quality==='QUALITY_WARNING');
   const line=add(node('p'),top.name+'的下压力变化最大，',node('b',signed(top.delta.down_N)+' N'),'。');
   if(data.down_N>1&&data.front_down_N>=0&&data.rear_down_N>=0){
      line.append('整车净增下压力中，',node('b',fmt(100*data.rear_down_N/data.down_N)+'%'),' 落在后轴。')
   }
   note.append(node('small','已读取 2 个历史算例　·　'+d.candidate.speed_kmh+' km/h'),line,loadMetrics(data));
   if(Number.isFinite(top.delta.front_down_N)&&Math.abs(top.delta.front_down_N)>=.01){
      const verb=top.delta.front_down_N<0?'减载':'增载';
      note.append(node('p',top.name+'使前轴'+verb+' '+fmt(Math.abs(top.delta.front_down_N))+' N。点击定位可查看该部位的阻力和轴荷变化。'))
   }
   note.append(node('small','第 '+d.candidate.end_step+' 步分区积分 · B − A'+(quality?'　质量警告，仅供趋势分析':'')),
      btn('定位'+top.name,()=>focus(top.key)));
   $('regionalNote')?.remove();
   (output.querySelector('.reportPair')||output.querySelector('.speaker'))?.after(note)
 }
 function missing(s){
   selectTab('loads');empty();
   const box=$('emptyAnalysis');
   box.replaceChildren(node('h2','无法恢复原方案'),node('p','缺少车型或算例 '+s.vehicle+' / '+s.active+'。请选择可用的历史版本。'));
   for(const run of runs.filter(r=>r.vehicle_id===s.vehicle))box.append(btn(run.name+' · '+run.run_id.slice(-4),()=>{ref=stockTag(run.run_id);return caseSelect(run.run_id,false)}));
   if(!box.querySelector('button'))box.append(btn('选择车型',()=>selectTab('vehiclePane')));
   $('deskInfo').replaceChildren(node('p','保留原会话记录。重新选择前不会显示其他方案的压力数据。'));
   $('deskRun').disabled=true
 }
 function report(title,url){
   if(!/^\/(?:comparison|engineering-file|artifact|assembly|capture)\//.test(url))return;
   const frame=own('reportFrame','iframe');frame.sandbox='allow-downloads';frame.title=title;
   frame.src=url;
   const download=node('a','下载文件');download.href=url;download.download='';
   inline(title,download,frame)
 }
 return {mount,summaryFor,facts,readout,fit,missing,regionNote,partNote,bindCase,pinArchive,sheet,speedView,swapScene,resumeFleet,fleetFilter,maximize,navigate,layout,inline,showCompute,hideCompute,confirmHere,projects,openLayers,beginRegions,closeRegions,placeRegions,regionControls,
    snapshot,showData,update,preflight,statusUpdate,showLog,done,report,analysis,collapseSide,ready:()=>ready}
})();
