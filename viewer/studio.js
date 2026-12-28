'use strict';
const $=id=>document.getElementById(id),all=q=>[...document.querySelectorAll(q)],txt=(id,v)=>$(id).textContent=v;
const node=(tag,t,cls)=>{const e=document.createElement(tag);if(t!=null)e.textContent=t;if(cls)e.className=cls;return e};
function add(p,...els){p.append(...els);return p}
function action(label,fn,cls=''){let e=node('button',label,cls);e.type='button';e.onclick=()=>Promise.resolve().then(fn).catch(showError);return e}
function link(title,url){
 const a=node('a',title.replace(' ↗',''));a.href=url;a.rel='noopener';
 if(url.startsWith('/')){
   if(/\.html?(?:\?|$)/i.test(url))a.onclick=e=>{e.preventDefault();desk.report(title,url)};
   else a.download='';
 }else{a.title='复制来源地址';a.onclick=async e=>{e.preventDefault();await navigator.clipboard.writeText(url);a.textContent='已复制地址'}}
 return a
}
const BASE='cayman-qv8oi07i',viewId='view-'+crypto.randomUUID();
let storageOK=true;
let active=BASE,ref=BASE,cid='',conversation=null,current=null,mode='cp',split=false,preset='home',camera=null,spin=false;
let runs=[],info={},result=null,comparison=null,templates={},jobs=[],tab='loads',model='',draft={},saving=false,sceneNo=0,following=true;
const isRun=id=>id?.startsWith('cayman-')||id?.startsWith('flow-'),title=id=>runs.find(x=>x.run_id===id)?.name||(isFleet(id)?carFor(id)?.name:'待求解装配');
const labels={down_N:'总下压力',front_down_N:'前轴增载',rear_down_N:'后轴增载',drag_N:'阻力',Cd:'整车 Cd',Cl:'Cl'};
const states={queued:'排队中',checking:'装配检查',assembling:'组合中',meshing:'建网中',mesh_check:'复检壁面',solving:'求解中',postprocessing:'提取流场',verifying:'验证中',comparing:'对比中',completed:'已完成',failed:'失败',cancelled:'已取消',interrupted:'中断',quality:'质量检查',clone_mesh:'核验并复制网格',snapshot:'保存网格校验',mesh_export:'导出网格',mesh_ready:'网格就绪'};
const end=j=>['completed','failed','cancelled','interrupted','mesh_ready'].includes(j.stage);
let disabledParts=new Set();
const fieldNames={position_x_mm:'纵向位置',span_mm:'翼展',chord_mm:'弦长',height_mm:'安装高度',offset_mm:'纵向偏移',spacing_mm:'支座间距',geometric_angle_deg:'攻角',length_mm:'长度',width_mm:'宽度',angle_deg:'角度',extension_mm:'外伸',fins:'导流片',side:'安装侧',count:'每侧数量',endplates:'端板'};
const captions={result_get:'读取计算结果',comparison_get:'读取对比数据',vehicle_list:'查看车型',job_list:'读取任务状态',design_create:'新建版本',assembly_preview:'生成网格预览',part_add:'添加零件',part_update:'修改零件',part_remove:'移除零件',assembly_check:'装配检查',run_submit:'提交任务',comparison_create:'比较载荷',station_get:'读取测站',view_set_station:'定位车底'};
async function post(url,body){
 const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const v=await r.json();if(!r.ok)throw Error(v.error||v.detail||'服务异常');return v
}
const tool=(key,p={})=>post('/api/tool/'+key,p);
const loadResult=async id=>info[id]||=await tool('result_get',{run_id:id});
const jobLabel=j=>states[j.stage]+(j.stage==='solving'?' '+j.step+'/'+(j.total_steps||1000):'');
function modal(title,...els){desk.inline(title,...els)}
$('exit').onclick=()=>$('modal').close();
function showError(e){modal('操作未完成',node('p',e.message||String(e)))}
const fmt=(v,n=2)=>v==null?'—':v.toFixed(n),signed=(v,n=2)=>v==null?'—':(v>0?'+':'')+fmt(v,n);
const q=(s)=>document.querySelector(s);
// Keep a separate preferred content height per tab. A smaller window only limits the displayed height.
const dock=q('.results'),grip=$('dockGrip');
const heightKey=()=> 'xunaero.dockHeight.'+tab;
function dockBounds(){
 const frame=q('.right'),available=Math.max(80,frame.clientHeight-q('.top').offsetHeight-($('dataTabs')?.offsetHeight||40)-q('.right>footer').offsetHeight);
 return {available,min:Math.min(94,available*.33),max:Math.max(88,available*.69)}
}
function rememberDock(h,key=heightKey()){
 localStorage.setItem(key,String(h));
 localStorage.setItem(key+'.available',String(dockBounds().available))
}
function sizeDock(height){
 const {min,max,available}=dockBounds();
 if(height===undefined){
    const saved=Number(localStorage.getItem(heightKey()));
    const initial=Number(localStorage.getItem(heightKey()+'.available'));
    height=saved*(initial>0?available/initial:1)
 }
 const h=Math.round(Math.max(min,Math.min(max,height)));
 dock.classList.toggle('customHeight',height>0);
 dock.style.setProperty('--pane-limit',max+'px');
 if(height>0)dock.style.setProperty('--pane-height',h+'px');else dock.style.removeProperty('--pane-height');
 grip.setAttribute('aria-controls',tab);
 grip.setAttribute('aria-valuemin',dock.classList.contains('folded')?0:min);
 grip.setAttribute('aria-valuemax',max);
 const now=dock.classList.contains('folded')?0:(dock.clientHeight-($('dataTabs')?.offsetHeight||40));
 grip.setAttribute('aria-valuenow',now);
 grip.setAttribute('aria-valuetext',now?now+' 像素':'已收起');
 return h
}
function resetDock(){
 localStorage.removeItem(heightKey());localStorage.removeItem(heightKey()+'.available');sizeDock(0)
}
grip.ondblclick=resetDock;
grip.onkeydown=e=>{
 if(!['ArrowUp','ArrowDown','Home','End','Enter'].includes(e.key))return;
 e.preventDefault();
 if(e.key==='Enter'){resetDock();return}
 if(dock.classList.contains('folded'))setResultsOpen(true);
 const {min,max}=dockBounds();
 const height=e.key==='End'?max:e.key==='Home'?min:(dock.clientHeight-($('dataTabs')?.offsetHeight||40))+(e.key==='ArrowUp'?16:-16);
 rememberDock(sizeDock(height))
};
grip.onpointerdown=e=>{
 if(e.button!==0||!e.isPrimary)return;
 e.preventDefault();grip.setPointerCapture(e.pointerId);
 const y=e.clientY,initial=(dock.clientHeight-($('dataTabs')?.offsetHeight||40)),key=heightKey();
 let saved=0;
 grip.onpointermove=move=>{
   if(move.pointerId!==e.pointerId||key!==heightKey())return;
   const dy=y-move.clientY;
   if(!saved&&Math.abs(dy)<3)return;
   if(!initial&&dy<=0)return;
   if(dock.classList.contains('folded'))setResultsOpen(true);
   q('main').classList.add('sizingDock');
   saved=sizeDock(initial+dy)
 };
 grip.onlostpointercapture=()=>{
   grip.onpointermove=null;grip.onlostpointercapture=null;
   q('main').classList.remove('sizingDock');
   if(saved)rememberDock(saved,key)
 }
};
const dockObserver=new ResizeObserver(()=>{if(!grip.onpointermove)sizeDock()});
 for(const sel of ['.right','.right .top','.right .modes','.right .tools','.right .tabs','.right footer'])dockObserver.observe(q(sel));
function setResultsOpen(open){
 if(!open&&q('.right').classList.contains('stageOff'))$('restoreStage').click();
 localStorage.setItem('xa.dock',open?'on':'off');
 const b=$('toggleResults');
 q('.results').classList.toggle('folded',!open);
 b.setAttribute('aria-expanded',String(open));
 b.title=open?'收起数据区':'展开数据区';
 b.setAttribute('aria-label',b.title);sizeDock()
}
$('toggleResults').onclick=()=>setResultsOpen(q('.results').classList.contains('folded'));
function selectTab(t){const before=tab;if(t!==tab){roadLab.stop();roadLab.restorePair()}tab=t;all('.tabs button[data-tab]').forEach(b=>{b.classList.toggle('active',b.dataset.tab===t);b.setAttribute('aria-pressed',String(b.dataset.tab===t))});all('.pane').forEach(b=>b.hidden=b.id!==t);
 if(modern&&t!=='parts'&&liveEdit)showLiveEdit(null);
 if(before==='engineering'&&t!==before)engineeringUI.close();
 desk.layout(t);speedUI.tabChanged(before,t);workSession.schedule();
 if(t==='engineering'&&before!==t){sizeDock();return engineeringUI.open().catch(showError)}
 if(t==='fleetLab'){sizeDock();return fleetUI.open().catch(showError)}
 if(t==='jobs')renderJobs();if(t==='parts')renderParts();sizeDock()}
function option(e,k,t){let o=node('option',t);o.value=k;e.append(o)}
function fillChoices(){
 drawFleet();
 for(const [id,el] of [['choice',$('choice')],['reference',$('reference')]]){
   el.replaceChildren();
   for(let [i,r] of runs.entries()){
      if(modern&&r.vehicle_id!==vehicleOf(active)?.vehicle_id&&!(id==='reference'&&r.run_id===ref))continue;
      const name=isFleet(r.run_id)?(id==='choice'?r.name.replace(vehicleOf(r.run_id).name+' · ',''):r.name):((id==='reference'||isFleet(active))?(vehicleOf(r.run_id)?.name||'历史车型')+' · ':'')+r.name;
      const duplicate=runs.some(x=>x!==r&&x.vehicle_id===r.vehicle_id&&x.name===r.name);
      option(el,r.run_id,name+(duplicate?' / '+r.run_id.slice(-4):''));
      el.lastElementChild.title=r.name+' · '+r.run_id
   }
   if(id==='choice'&&!isRun(active))option(el,active,isFleet(active)?title(active)+' · 几何预览':active.startsWith('asm-')?'装配预览':'求解网格');
   el.value=id==='choice'?active:ref;
   el.title=el.selectedOptions[0]?.title||el.selectedOptions[0]?.textContent||''
 }
 if(modern&&liveEdit)labelSourceCase();desk.pinArchive()
}
function renderAxles(data,changes){
 const plot=$('axlePlot');
 plot.hidden=!data||![data.front_down_N,data.rear_down_N].every(Number.isFinite);
 if(plot.hidden)return;
 txt('axleCaption',changes?'轴荷变化 · B − A':'前后轴下压力');
 for(const key of ['front','rear']){
    const v=data[key+'_down_N'],value=(changes?signed:fmt)(v);
    const arrow=$(key+'Force'),out=$(key+'Load');
    out.textContent=value;
    const dir=Number(value)>0?'down':Number(value)<0?'up':'zero';
    out.parentElement.dataset.dir=dir;
    arrow.dataset.dir=dir;
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');
    path.setAttribute('d',dir==='down'?'M0 2V46m-6-7 6 7 6-7':dir==='up'?'M0 46V2m-6 7 6-7 6 7':'M-6 46H6');
    arrow.replaceChildren(path.cloneNode(),path)
 }
}
function renderLoads(){
 const compare=active!==ref&&!!result&&!!comparison;
 const delta=compare&&!comparison.diagnostic?.reason?comparison.delta:null;
 // An unsolved imported car may use the default run as a camera reference only.
 const hasReference=!modern||result||vehicleOf(ref)?.vehicle_id===vehicleOf(active)?.vehicle_id;
 const baseline=hasReference?info[ref]?.values:null;
 const data=result?.values||baseline;
 const items=compare?[['A  参照',baseline],['B  当前',data],...(delta?[[ 'Δ  B − A',delta]]:[])]:data?[[result?'当前':'参照',data]]:[];
 const root=$('loads');
 root.classList.toggle('comparing',compare);
 root.classList.toggle('noResult',!data);
 $('metricsA').replaceChildren();
 for(const [name,values] of items){
    const tr=add(node('tr'),node('td',name));
    const change=values===delta;
    tr.classList.toggle('loadDelta',change);
    for(const k of Object.keys(labels)){
       const n=values?.[k];
       const cell=node('td',(change?signed:fmt)(n,k==='Cd'?5:k==='Cl'?4:2));
       cell.dataset.metric=labels[k]+(k.endsWith('_N')?' N':'');
       if(change&&n)cell.dataset.sign=n>0?'plus':'minus';
       if(change&&['front_down_N','rear_down_N'].includes(k)&&Number.isFinite(n)){
          const span=Math.max(Math.abs(delta.front_down_N||0),Math.abs(delta.rear_down_N||0));
          cell.style.setProperty('--fraction',(span?Math.abs(n)*48/span:0)+'%');
          cell.classList.add('axleChange');cell.title='前后轴共用零点和刻度，向右增载，向左减载'
       }
       tr.append(cell)
    }
    $('metricsA').append(tr)
 }
 $('noLoads').hidden=!!data;
 const fullTable=q('#loads table');
 fullTable.hidden=!data;
 // Narrow screens transpose the same formatted cells, keeping A, B and Δ together.
 q('#loads .compactLoads')?.remove();
 if(data){
    const small=node('table',null,'compactLoads');
    small.setAttribute('aria-label','气动载荷与系数');
    const rows=[...$('metricsA').rows],body=node('tbody');
    small.append(add(node('thead'),add(node('tr'),node('th','指标'),...rows.map(r=>node('th',r.cells[0].textContent)))),body);
    for(let i=1;i<fullTable.rows[0].cells.length;i++){
       const th=fullTable.rows[0].cells[i].cloneNode(true);th.scope='row';
       body.append(add(node('tr'),th,...rows.map(r=>r.cells[i].cloneNode(true))))
    }
    fullTable.after(small)
 }
 q('.loadReference').hidden=!hasReference;
 txt('hint',!result?(baseline?'当前版本未求解，仅显示参照':'当前车型未求解'):'下压力为正时向下');
 const cd=$('cdOpen');
 cd.hidden=!modern||!result||!Number.isFinite(data?.Cd);
 cd.onclick=()=>dragUI.open(active,delta?ref:'');
 $('rgOpen').hidden=false;
 $('rgOpen').onclick=()=>desk.analysis();
 txt('loadPeek',result?'下压力 '+fmt(data.down_N)+' N　·　阻力 '+fmt(data.drag_N)+' N　·　Cd '+fmt(data.Cd,5):'待求解');
 q('#loads .qaWhy')?.remove();
 if(compare&&comparison.diagnostic)$('hint').after(reviewUI.why(comparison.diagnostic));
 desk.update();renderAxles(result?delta||data:null,!!delta);
 $('dual').disabled=active===ref||!hasReference;
}
function updateReadout(i){
 if(!result)return;
 const m=result.summary,st=m.underbody?.stations?.[i];if(!st)return;
 txt('position','X = '+st.x_m.toFixed(1)+' m');txt('readout',fmt(st.mean_speed_mps));txt('flux',fmt(st.partial_Q_m3s,3)+' m³/s');
 txt('height',fmt(1000*m.clearance_m)+' mm');txt('wallHeight',fmt(1000*m.mesh_clearance_m)+' mm');
 const ds=comparison?.stations?.[i];
 txt('sectionHelp',(m.variant?.parameters?.rear_diffuser?'几何最低点包含导流片。':'')+'每站窗口 1 m × '+Math.round(m.underbody.height_m*1000)+' mm。'+(ds?(ds.available?'相对参照，平均流速 '+signed(ds.delta_speed_mps,3)+' m/s，局部流量 '+signed(ds.delta_partial_Q_m3s,4)+' m³/s。':'采样窗口尺寸不同或受几何干涉，无法对比。'):'流量只计窗口内的纵向分量。'));
 all('#stations button').forEach((b,j)=>{b.classList.toggle('active',j===i);b.setAttribute('aria-pressed',String(j===i))})
}
function renderStations(){
 $('stations').replaceChildren();
 if(!result?.summary?.underbody?.stations?.length){
   for(const k of ['position','readout','flux','height','wallHeight'])txt(k,'—');
   txt('sectionHelp',result?'该算例没有车底测站数据。':'当前装配未求解，无速度场。');return
 }
 let sts=result.summary.underbody.stations,max=Math.max(...sts.map(s=>s.mean_speed_mps||0),1);
 sts.forEach((s,i)=>{
    const b=action('',()=>setStation(i)),bar=node('span');
    b.disabled=s.available===false||!Number.isFinite(s.mean_speed_mps);
    const v=b.disabled?'—':fmt(s.mean_speed_mps,2);
    bar.style.height=b.disabled?'0':Math.max(0,Math.round(46*s.mean_speed_mps/max))+'px';
    b.title=b.ariaLabel='X '+s.x_m.toFixed(1)+' m · '+v+' m/s';
    add(b,node('b',v),bar,s.x_m.toFixed(1));$('stations').append(b)
 });
 const best=sts.map((s,i)=>({i,x:Math.abs(s.x_m)})).filter(({i})=>!$('stations').children[i].disabled).sort((a,b)=>a.x-b.x)[0];
 if(best)updateReadout(best.i);
 else{for(const k of ['position','readout','flux','height','wallHeight'])txt(k,'—');txt('sectionHelp','当前测站没有有效流速。')}
}
function setStation(i){
 const st=result?.summary?.underbody?.stations?.[i];
 if(!Number.isFinite(st?.mean_speed_mps)||st.available===false)throw Error('该测站不可用');
 if($('under').hidden||$('scenePane').hidden)selectTab('under');
 setCamera({preset:'base'});apply('station',{index:i});updateReadout(i)
}
const windows=()=>all('#viewer iframe').map(e=>e.contentWindow).filter(w=>w?.applyAction&&w?.tunnel);
const apply=(key,data)=>windows().forEach(w=>w.applyAction(key,data));
function layers(){
 const f={};for(const key of ['flow','lowFlow','motion','floor','measure'])f[key]=$(key).checked;f.density=+$('density').value;f.playback=+$('playback').value;return f
}
function showCounts(){
 const tracks=windows().map(w=>w.tunnel.airflow?.()).filter(Boolean);
 const flow=tracks.at(-1);
 txt('playRate',Number($('playback').value)+'×');
 const ready=flow&&flow.tracks!==0&&!liveEdit;
 const moving=ready&&$('motion').checked&&($('flow').checked||$('lowFlow').checked);
 txt('flowStatus',!ready?'求解后可查看气流':(flow.renderer==='Canvas'?'软件渲染':'WebGL 2')+' · '+(moving?'动态回放':'静态流线')+' · 稳态 CFD 轨迹，1× 为实际流速的 1/20');
 $('playback').disabled=!moving&&!windows().some(w=>w.tunnel.field?.playing());
 if(flow)Array.from($('airLegend').children).forEach((e,i)=>e.textContent=i?+(i*.5*flow.reference).toFixed(2):'0 m/s');
 let s=windows().at(-1)?.snapshot();txt('count',isRun(active)?s?.count||'0':'—');txt('visibleCount',isRun(active)?s?.visible||'':'未求解');
 if(result&&!speedUI.scene()){const m=result.summary;$('density').max=Math.max(4,($('flow').checked?m.streamlines-m.underbody_tracks:0)+($('lowFlow').checked?m.underbody_tracks:0))}
}
function setLayers(state){for(let [k,v] of Object.entries(state))if(k==='density'||k==='playback')$(k).value=v;else if(k in layers())$(k).checked=v;
 apply('layers',state);showCounts()}
function setMode(k){
 if(!speedUI.scene()&&!result&&k==='cp')throw Error('未求解的装配只能查看网格。');
 mode=k;all('button[data-mode]').forEach(e=>{e.classList.toggle('active',k===e.dataset.mode);e.setAttribute('aria-pressed',String(k===e.dataset.mode));e.disabled=!!liveEdit||!speedUI.scene()&&!result&&e.dataset.mode==='cp'});apply('mode',k)
}
// A preset fits the current geometry again on resize. A manual camera preserves the user's orbit.
function markCamera(){
 $('spin').classList.toggle('active',spin);$('spin').setAttribute('aria-pressed',String(spin));
 if($('cameraPick'))$('cameraPick').value=preset;
 for(const b of all('[data-view]')){
    const current=preset===b.dataset.view;
    b.classList.toggle('active',current);b.setAttribute('aria-pressed',String(current))
 }
}
function stepZoom(factor){
 const w=windows().at(-1);if(!w)return;
 const state=w.tunnel.camera();state.spin=false;
 if(state.position)state.position=state.position.map((v,i)=>state.target[i]+(v-state.target[i])/factor);
 else state.zoom=Math.max(.12,Math.min(12,state.zoom*factor));
 setCamera(state)
}
function setCamera(state){
 if(!state.flowView)gpuPanel.manualCamera();
 preset=state.preset||'';spin=!!state.spin;camera=state.position||state.yaw!==undefined?state:null;
 markCamera();
 for(const w of windows())w.applyAction('camera',state);
 if(preset==='base'||preset==='home')setLayers({flow:preset==='home',lowFlow:true});
}
function draw(flowPair=null){
 gpuPanel.beginDraw(flowPair);
 const v=$('viewer');++sceneNo;let count=sceneNo;
 const previous=windows().at(-1);
 camera=preset?null:previous?.tunnel.camera()||camera;
 markCamera();
 const scene=flowPair||roadLab.scene()||speedUI.scene();
 if(!flowPair)split=split&&(scene?scene.ids.length>1:ref!==active);
 const divided=!!flowPair||split;
 if(previous&&camera?.position&&v.classList.contains('split')!==divided&&v.clientHeight>0&&v.clientWidth>0){
    const fit=(width,height)=>Math.max(1,1.5*height/width);
    const stacked=flowPair?v.classList.contains('flowStack'):matchMedia('(max-width:640px)').matches;
    const cols=divided&&!stacked?2:1,rows=divided&&stacked?2:1;
    let factor=fit(v.clientWidth/cols,v.clientHeight/rows)/fit(previous.innerWidth,previous.innerHeight);
    camera.position=camera.position.map((x,i)=>camera.target[i]+(x-camera.target[i])*factor)
 }
 v.replaceChildren();v.classList.toggle('split',divided);$('dual').classList.toggle('active',divided);$('dual').setAttribute('aria-pressed',String(divided));sizeDock();
 for(const id of scene?(divided?scene.ids:[scene.ids.at(-1)]):split?[ref,active]:[active]){
    const f=node('iframe');f.title=scene?.labels[id]||title(id);f.dataset.id=id;
    f.src='/ui/scene.html?'+new URLSearchParams({id,label:scene?.labels[id]||((split?id===ref?'A · ':'B · ':'')+(id===BASE?'Cayman S':title(id)))});
    f.onload=()=>{if(count!==sceneNo)return};v.appendChild(f)
 }
}
window.frameReady=(w,id)=>{
 if(!windows().includes(w))return;
 gpuPanel.connect(w);roadLab.connected();
 w.applyAction('mode',mode);w.tunnel.budget?.(computeUI.budget());
 if(camera)w.applyAction('camera',camera);else if(preset)w.applyAction('camera',{preset,spin});
 w.applyAction('layers',layers());
 const doc=w.document;
 let queued=0;
 function propagate(){
    if(queued)return;
    queued=requestAnimationFrame(()=>{
        queued=0;if(!windows().includes(w))return;
        gpuPanel.manualCamera();camera=w.tunnel.camera();preset=w.tunnel.preset?.()||'';spin=camera.spin;markCamera();workSession.schedule();
        if(!preset&&(gpuPanel.paired()||split&&engineeringUI.linked()))for(let other of windows())if(other!==w)other.tunnel.setCamera(camera);
    })
 }
 for(const name of ['pointermove','wheel','pointerup'])doc.addEventListener(name,e=>{if(e.buttons||name!=='pointermove'){propagate();if(name!=='pointermove')setTimeout(propagate,480)}});
 doc.addEventListener('dblclick',()=>setCamera({preset:'home'}));
 if(modern&&tab==='parts')connectDraft(w);
 if(split||gpuPanel.paired()){
    const [a,b]=windows().map(view=>view.tunnel);
    if(a&&b&&a.unit===b.unit){
      a.fitWith?.(b.fitGeometry);b.fitWith?.(a.fitGeometry)
    }
 }
 if(tab==="engineering")engineeringUI.ready(w,id);
 showCounts();announce()
};
let version=0;
async function display(id,keepTab=true){
 if(roadLab.scene()||roadLab.active()){roadLab.stop();roadLab.restorePair(false)}
 const n=++version;let next=isRun(id)?await loadResult(id):null;
 await loadResult(ref);
 let cmp=next&&id!==ref?await tool('comparison_create',{candidate:id,reference:ref}):null;
 if(n!==version)return;
 if(modern&&liveEdit)showLiveEdit(null);
 speedUI.resetView(false);
 active=id;result=next;comparison=cmp;fillChoices();renderLoads();renderStations();
 setMode(next?mode:'mesh');draw();
 if(!keepTab)selectTab('loads');
 if(tab==='parts')renderParts();
 if(tab==='speeds'&&keepTab)speedUI.init().catch(showError);
 if(modern)conclusion();desk.update();
 txt('foot',next?'OpenFOAM v2412　 /　 '+active+'　 ·　 108 km/h　 ·　 901–1000 步均值　 ·　 下压力正值向下':'装配网格 · 尚无压力及流场');
 announce()
}
async function caseSelect(id,save=true){
 if(save)workSession.save();
 if(!isRun(id)&&isFleet(id))return pickCar(id);
 if(modern&&vehicleOf(active)?.vehicle_id!==vehicleOf(id)?.vehicle_id)storeDraft();
 current=null;disabledParts.clear();draft=structuredClone(runs.find(r=>r.run_id===id)?.parameters||{});
 mode='cp';await display(id,false);await startChat(id)
}
$('choice').onchange=e=>{
 const id=e.target.value;
 if($('regDialog').open&&[...$('rgB').options].some(o=>o.value===id)){$('rgB').value=id;$('rgB').onchange();return}
 if(modern){workSession.save();storeDraft();ref=runs.find(r=>r.run_id===id)?.baseline_id||stockTag(id);plannedReference.delete(vehicleOf(id).vehicle_id)}
 caseSelect(id,false).catch(showError)
};
$('reference').onchange=e=>{
 blankChat=false;
 if(modern)plannedReference.delete(vehicleOf(active).vehicle_id);
 ref=e.target.value;display(active).then(()=>{if(!chatting)transcript()}).catch(showError)
};
$('dual').onclick=()=>{split=gpuPanel.paired()?false:!split;draw()};
all('[data-mode]').forEach(b=>b.onclick=()=>setMode(b.dataset.mode));
all('[data-tab]').forEach(b=>b.onclick=()=>selectTab(b.dataset.tab));
all('[data-view]').forEach(b=>b.onclick=()=>setCamera({preset:b.dataset.view}));
try{
 const v=JSON.parse(localStorage.getItem('xa.air')||'{}');
 $('motion').checked=typeof v.motion==='boolean'?v.motion:!matchMedia('(prefers-reduced-motion: reduce)').matches;
 if(v.playback>=.25&&v.playback<=3)$('playback').value=v.playback;
}catch{}
for(const key of Object.keys(layers()))$(key).oninput=()=>{
 setLayers({[key]:layers()[key]});
 if(['motion','playback'].includes(key))try{localStorage.setItem('xa.air',JSON.stringify({motion:$('motion').checked,playback:+$('playback').value}))}catch{}
};
$('spin').onclick=()=>setCamera({...windows().at(-1)?.tunnel.camera(),spin:!spin});
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('viewer').requestFullscreen().catch(showError);
$('save').onclick=()=>windows().at(-1)?.applyAction('save',{});
$('velocityScale').style.background='linear-gradient(90deg,#403b9a,#2272b6,#008d83,#cc8822,#b3442a)';
function quality(){
 if(!result)return modal('当前装配尚未完成求解',node('p','几何预览不包含压力数据。'));
 const m=result.summary,lines=[['工况','108 km/h · 0° · 移动地面'],['体单元数',m.cells.toLocaleString()],['参考面积',m.area_m2+' m²'],['实际投影面积',fmt(m.variant_projected_area_m2||m.area_m2,5)+' m²'],['压力残差中位数',m.median_residuals.p.toExponential(3)],['凹单元',m.face_plane_diagnostic.flagged||0],['残差检查',m.residual_pass?'通过':'未达标'],['车底流线',m.underbody_tracks],['y⁺ 30–100 面积',fmt(m.area_fraction_30_100*100,1)+'%'],['流量不平衡',m.max_flux_error_100.toExponential(2)],...['Cd','Cl','Cl(f)','Cl(r)'].map(k=>[k+' 漂移 / σ',signed(m.stats[k].drift,6)+' / '+fmt(m.stats[k].sd,6)])];
 modal('计算检查 · 仅限试算',...lines.map(([k,v])=>add(node('div',null,'pair'),node('span',k),node('b',v))),node('p',comparison?.explanation||'未做实车验证，完整诊断见导出数据。'))
}
q('[data-dialog]').onclick=()=>speedUI.quality(quality);
$('files').onclick=async()=>{
 const entries=[];
 if(speedUI.scene()){
    const id=speedUI.scene().ids.at(-1);
    for(const name of (await tool('artifact_list',{run_id:id})).items)entries.push(link(name+' ↗','/artifact/'+id+'/'+name));
    return modal('车速工况 · '+id,...entries)
 }
 if(comparison)for(const [n,label] of [['report.html','查看离线对比报告'],['loads.csv','A/B 载荷差值 CSV'],['compare.json','对比证据 JSON']])entries.push(link(label+' ↗','/comparison/'+comparison.comparison_id+'/'+n));
 if(result)for(let name of (await tool('artifact_list',{run_id:active})).items)entries.push(link(name+' ↗','/artifact/'+active+'/'+name));
 const assembly=result?.summary?.variant||current;
 if(assembly?.assembly_id){
    for(const k of ['body',...Object.keys(assembly.parameters||assembly.active||{})])entries.push(link(k+'.stl ↗','/assembly/'+assembly.assembly_id+'/'+k+'.stl'));
    entries.push(link('安装与间隙核验 ↗','/assembly/'+assembly.assembly_id+'/checks.json'))
 }
 modal('导出与下载',...entries)
};


function formRow(k,p){
 const inactive=disabledParts.has(k);
 const row=node('div',null,'partRow');const spec=templates[k];
 row.append(node('b',spec.name),action(inactive?'启用':'停用',()=>{
    if(inactive)disabledParts.delete(k);else disabledParts.add(k);renderParts()
 }));
 for(const [field,b] of Object.entries(spec.fields)){
    let input;
    const shift=field==='position_x_mm'&&modern&&vehicleOf(active)?.vehicle_id!==stockID?1891:0;
    if(typeof b[0]==='string'){
        input=node('select');for(const v of b)option(input,v,({both:'双侧',left:'左侧',right:'右侧'})[v]);
        input.value=p[field];input.onchange=()=>p[field]=input.value
    }else if(typeof b[0]==='boolean'){
        input=node('input');input.type='checkbox';input.checked=p[field];input.onchange=()=>p[field]=input.checked
    }else{
        input=node('input');input.type='number';input.step=['count','fins'].includes(field)?1:'any';input.min=b[1]+shift;input.max=b[2]+shift;input.value=(p[field]??b[0])+shift;input.oninput=()=>{p[field]=input.valueAsNumber-shift;refreshDerived()};input.title=input.min+' – '+input.max
    }
    input.disabled=inactive;input.dataset.field=field;
    row.append(add(node('label',shift?'相对前杠安装点偏移':fieldNames[field]),input,field.endsWith('mm')?'mm':field.endsWith('deg')?'°':''))
 }
 const derived=node('span',null,'minor');
 function refreshDerived(){
   if(k==='rear_diffuser'&&modern&&vehicleOf(active).vehicle_id!==stockID)derived.textContent='自动贴合底板 · 抬升 '+fmt(p.length_mm*Math.tan(p.angle_deg*Math.PI/180),1)+' mm';
   else if(k==='rear_diffuser')derived.textContent='入口 X '+fmt(2060-p.length_mm,1)+' mm　出口离地 '+fmt(200+p.length_mm*Math.tan(p.angle_deg*Math.PI/180),1)+' mm';
   if(k==='rear_wing')derived.textContent='尾缘 '+(p.geometric_angle_deg>0?'↗ 上扬':p.geometric_angle_deg<0?'↘ 下倾':'→ 水平');
 }
 refreshDerived();
 row.append(derived,action('移除',()=>{delete draft[k];disabledParts.delete(k);renderParts()}));return row
}
function renderParts(){
 if(modern)return editConfiguration(vehicleOf(active));
 const root=$('parts'),header=node('div',null,'edit');root.replaceChildren(header);
 for(const [k,t] of Object.entries(templates)){
   const b=action('＋ '+t.name,()=>{draft[k]=Object.fromEntries(Object.entries(t.fields).map(([k,a])=>[k,a[0]]));renderParts()});
   b.disabled=k in draft;header.append(b)
 }
 header.append(node('div',null,'space'),action('预览装配',()=>manual('preview')),action('仅建网',()=>manual('mesh')),action('计算对比',()=>manual('solve'),'black'));
 for(let [k,p] of Object.entries(draft))root.append(formRow(k,p));
 if(!Object.keys(draft).length)root.append(node('p','选择零件后可编辑参数。每次提交保留独立版本。','minor'));
 if(saving)for(const b of root.querySelectorAll('button'))b.disabled=true
}
async function manual(kind){
 if(modern&&!validConfiguration())return;
 if(isFleet(ref))ref=BASE;
 if(saving)return;
 if(!Object.keys(draft).some(k=>!disabledParts.has(k)))throw Error('请至少启用一件改装件。');
 for(const input of all('#parts input'))if(input.type==='number'&&(!input.checkValidity()||!input.value)){input.reportValidity();throw Error('请检查零件尺寸和取值范围')}
 saving=true;renderParts();txt('topState','正在检查装配');
 try{
   const d=await tool('design_create',{name:Object.keys(draft).map(k=>templates[k].name).join(' + ')});
   let state=d;
   for(const [k,p] of Object.entries(draft))state=await tool('part_add',{design_id:d.design_id,expected_revision:state.revision,template_id:k,parameters:p});
   for(const part_id of disabledParts)if(part_id in draft)state=await tool('part_set_enabled',{design_id:d.design_id,expected_revision:state.revision,part_id,enabled:false});
   const a=await tool('assembly_check',{revision_id:state.revision_id});
   await startChat(BASE,state.revision_id);await selectRevision(state.revision_id,true);
   if(kind!=='preview'){
      const job=await tool('run_submit',{revision_id:state.revision_id,assembly_id:a.assembly_id,compare_to:ref,mode:kind,idempotency_key:crypto.randomUUID()});
      await refresh();if(job.stage==='completed'){mode='cp';await display(job.run_id,false)}else selectTab('jobs')
   }
 }finally{saving=false;renderParts();txt('topState',jobs.some(j=>!end(j))?jobLabel(jobs.find(j=>!end(j))):'工程试算')}
}
// An agent result belongs to one immutable revision and one reference. Do
// not use the first matching assembly from another run or a later draft.
function unchangedAssembly(d,parts=draft,off=disabledParts){
 return signature(parts)===signature(d.parts)&&signature(parts,off)===signature(d.active)
}
async function showAgentAssembly(flow,ticket=chatSelection){
 const d=flow.revision_id?await tool('design_get',{revision_id:flow.revision_id}):null;
 if(ticket!==chatSelection)return;
 if(d&&d.assembly_id!==flow.assembly_id)throw Error('任务装配与保存的版本不一致。');
 const done=flow.stage==='completed',tag=done?flow.run_id:flow.assembly_id;
 if(!tag||done&&!runs.some(r=>r.run_id===tag&&r.vehicle_id===flow.vehicle_id&&(!d||r.assembly_id===flow.assembly_id)))throw Error('等待本车型的结果发布。');
 ref=flow.reference;current=d;disabledParts=new Set(d?.disabled||[]);draft=structuredClone(d?.parts||{});
 plannedReference.delete(flow.vehicle_id);
 if(ref===tag||!done)split=false;
 mode=done?'cp':'mesh';
 await display(tag);
 if(ticket!==chatSelection)return;
 selectTab(flow.stage==='preview'?'parts':'loads');
 workSession.schedule()
}
let settlingJob='';
async function settleAssembly(){
 const flow=conversation?.assembly_flow;
 if(!flow?.job_id||!cid||chatting||settlingJob||['completed','failed','cancelled','interrupted'].includes(flow.stage))return;
 const job=jobs.find(j=>j.job_id===flow.job_id);
 if(!job||!end(job))return;
 const ticket=chatSelection,id=cid;settlingJob=flow.job_id;
 try{
    const next=await tool('conversation_messages',{conversation_id:id,limit:40});
    if(ticket!==chatSelection||id!==cid||chatting||next.version<conversation.version)return;
    conversation=next;
    const f=next.assembly_flow;
    if(f?.job_id===job.job_id&&f.stage==='completed'&&f.run_id===job.run_id&&
       current?.revision_id===f.revision_id&&active===f.assembly_id&&ref===f.reference&&
       unchangedAssembly(current)&&!speedUI.scene()&&!engineeringUI.scene()&&!fleetUI.scene()){
       mode='cp';await display(f.run_id,false);workSession.schedule()
    }
    if(ticket===chatSelection)transcript()
 }finally{settlingJob=''}
}
async function selectRevision(rid,preview=false,ticket,flow){
 if(flow&&flow.revision_id===rid)return showAgentAssembly(flow,ticket);
 const d=await tool('design_get',{revision_id:rid});if(ticket&&ticket!==chatSelection)return;current=d;disabledParts=new Set(d.disabled);draft=structuredClone(d.parts);
 if(modern&&vehicleOf(ref)?.vehicle_id!==(d.vehicle_id||stockID))ref=d.baseline||BASE;
 if(!Object.keys(d.active).length)return display(d.baseline||BASE);
 const run=runs.find(r=>r.assembly_id===d.assembly_id);
 const job=jobs.find(j=>j.assembly_id===d.assembly_id&&j.stage==='mesh_ready');
 if(job&&!preview&&job.revision_id===rid&&conversation?.preview_only)return display(job.job_id);
 if(run&&!preview){mode='cp';return display(run.run_id)}
 await tool('assembly_preview',{revision_id:rid});
 if(ticket&&ticket!==chatSelection)return;
 await display(job&&!preview?job.job_id:d.assembly_id)
}
async function renderHistory(){
 const designs=await tool('design_list');
 const root=$('history');root.replaceChildren();
 for(const d of designs.items){
    if(!Object.keys(d.active).length)continue;
    const row=add(node('div',null,'listline'),node('b',(modern?(fleet.find(v=>v.vehicle_id===(d.vehicle_id||stockID))?.name||'')+' · ':'')+d.name),node('span',d.revision_id.slice(-8),'mono minor'),node('div',null,'space'));
    row.append(action('打开版本',async()=>{await selectRevision(d.revision_id);await startChat(d.baseline||BASE,d.revision_id);selectTab('parts')}),
      action('版本记录',async()=>{const v=await tool('design_list',{design_id:d.design_id});
          modal(d.name,...v.items.map(o=>add(node('div',null,'listline'),node('span',o.revision_id),node('span',Object.keys(o.active).map(k=>templates[k].name).join(' + ')||'原车'),
            action('恢复',async()=>{const rev=await tool('design_restore',{design_id:d.design_id,expected_revision:d.revision,revision_id:o.revision_id});$('modal').close();await selectRevision(rev.revision_id);await startChat(rev.baseline||BASE,rev.revision_id);selectTab('parts')}))))}));
    root.append(row)
 }
 if(!root.childElementCount)root.append(node('p','保存装配后可在这里查看版本。'))
}
async function logs(j,stage=''){return desk.showLog(j,stage)}
function renderJobs(){speedUI.tasks()}
function answerTitle(title,meta=''){
 return add(node('div',null,'speaker agent'),glyph('wave'),node('span',title),meta?node('small',meta):'')
}
function copyAnswer(text){
 const b=control('copy','复制回复',async()=>{
    const region=b.closest('.reportMessage')?.querySelector('#regionalNote');
    const summary=region?[...region.querySelectorAll('small,p,.answerMetrics')].map(el=>el.innerText).join('\n'):'';
    await navigator.clipboard.writeText(summary?summary+'\n\n'+text:text);
    const title=b.ariaLabel||'复制回复';b.replaceChildren(glyph('check'));b.title='已复制';
    setTimeout(()=>{b.replaceChildren(glyph('copy'));b.title=title},1400)
 });
 b.classList.add('copyAnswer');return b
}
// Format the small Markdown subset produced by local and remote agents.
// User and tool text are always inserted as text nodes, never as markup.
function messageBody(text,error){
 const root=node('div',null,'agentReply'+(error?' warn':''));
 const inline=(el,s)=>{
   const tokens=/\*\*([^*\n]+)\*\*|\x60([^\x60\n]+)\x60/g;
   let start=0;
   for(const m of s.matchAll(tokens)){
     el.append(s.slice(start,m.index),node(m[1]?'strong':'code',m[1]||m[2]));
     start=m.index+m[0].length
   }
   el.append(s.slice(start));return el
 };
 const lines=String(text||'').replace(/\r\n?/g,'\n').split('\n');
 const cells=s=>s.trim().replace(/^\||\|$/g,'').split('|').map(v=>v.trim());
 for(let i=0;i<lines.length;i++){
    const line=lines[i],clean=line.trim();
    if(!clean)continue;
    if(clean.startsWith('\x60\x60\x60')){
       const code=[];
       while(++i<lines.length&&!lines[i].trim().startsWith('\x60\x60\x60'))code.push(lines[i]);
       root.append(add(node('pre'),node('code',code.join('\n'))));continue
    }
    if(clean.includes('|')&&lines[i+1]?.includes('|')&&cells(lines[i+1]).every(cell=>/^:?-{3,}:?$/.test(cell))){
       const row=(s,tag)=>add(node('tr'),...cells(s).map(v=>inline(node(tag),v)));
       const body=node('tbody');
       const table=add(node('table'),add(node('thead'),row(line,'th')),body);
       i++;
       while(lines[i+1]?.includes('|'))body.append(row(lines[++i],'td'));
       root.append(add(node('div',null,'replyTable'),table));continue
    }
    const bullet=clean.match(/^([-*+]|\d+[.)])\s+(.+)/);
    if(bullet){
       const type=bullet[1].length>1?'ol':'ul';
       if(root.lastElementChild?.localName!==type){
          const list=node(type);if(type==='ol')list.start=Number.parseInt(bullet[1],10)||1;
          root.append(list)
       }
       root.lastElementChild.append(inline(node('li'),bullet[2]));continue
    }
    const heading=clean.match(/^#{1,6}\s+(.+)/);
    if(heading){root.append(inline(node('h4'),heading[1]));continue}
    if(clean.startsWith('> ')){root.append(inline(node('blockquote'),clean.slice(2)));continue}
    const prev=root.lastElementChild;
    if(lines[i-1]?.trim()&&prev?.localName==='p'){prev.append(node('br'));inline(prev,line)}
    else root.append(inline(node('p'),line))
 }
 return root
}
function messageQuestion(text){
 const reuse=control('reuse','放回输入框编辑',async()=>{
    const el=$('sentence');
    if(el.disabled)return;
    const ticket=chatSelection;
    if(el.value.trim()&&el.value!==text&&!await edit('替换输入框中的草稿？',{confirm:true,note:text,label:'替换'}))return;
    if(ticket!==chatSelection||el.disabled)return;
    el.value=text;sizeComposer();el.focus();el.setSelectionRange(text.length,text.length)
 });
 reuse.disabled=!!conversation?.archived;
 const copy=copyAnswer(text);copy.title='复制提问';copy.ariaLabel=copy.title;
 return add(node('div',null,'question'),node('p',text,'userText'),add(node('div',null,'questionActions'),copy,reuse))
}
function loadMetrics(delta){
 const stats=node('div',null,'answerMetrics forceReadout');
 const scale=Math.max(...['front_down_N','rear_down_N'].map(k=>Math.abs(delta[k])||0));
 const stat=(label,key,axis=false)=>{
    const value=delta[key];if(!Number.isFinite(value))return;
    const line=add(node('div'),node('span',label));
    if(axis){
       const graph=add(node('span',null,'deltaBar'),node('i'));
       graph.setAttribute('aria-hidden','true');
       graph.firstChild.style.width=(scale?Math.abs(value)*50/scale:0)+'%';
       graph.classList.toggle('loss',value<0);
       graph.title='前后轴共用零点和刻度，向右增载，向左减载';
       line.append(graph)
    }
    line.append(node('b',signed(value)+' N'));stats.append(line)
 };
 stat('整车下压力变化','down_N');
 stat('前轴','front_down_N',true);
 stat('后轴','rear_down_N',true);
 stat('阻力变化','drag_N');
 return stats
}
function comparisonPair(d){
 const a=d.reference_name||runs.find(r=>r.run_id===d.reference)?.name||d.reference;
 const b=d.candidate_name||runs.find(r=>r.run_id===d.candidate)?.name||d.candidate;
 if(!a||!b)return null;
 const prefix=a.includes(' · ')?a.slice(0,a.indexOf(' · ')+3):'';
 const cut=b.startsWith(prefix)?prefix.length:0;
 const pair=node('div','A '+a.slice(cut)+'  →  B '+b.slice(cut),'reportPair');
 pair.title=a+' → '+b;return pair
}
function absoluteLoads(d){
 const body=node('tbody');
 for(const [k,name] of [['down_N','整车下压力'],['front_down_N','前轴'],['rear_down_N','后轴'],['drag_N','风阻']]){
    if([d.A?.[k],d.B?.[k]].every(Number.isFinite)){
       const row=add(node('tr'),node('th',name),node('td',fmt(d.A[k])),node('td',fmt(d.B[k])));
       if(k!=='drag_N')for(const cell of [1,2])if([d.A,d.B][cell-1][k]<0)row.cells[cell].className='liftValue';
       body.append(row)
    }
 }
 if(!body.childElementCount)return null;
 const head=add(node('tr'),node('th','载荷 / N'),node('th','A'),node('th','B'));
 const table=add(node('table'),add(node('thead'),head),body);
 table.setAttribute('aria-label','方案 A 与 B 的实际载荷，单位牛顿');
 const block=add(node('div',null,'absoluteLoads'),table);
 if(body.querySelector('.liftValue'))block.append(node('small','下压力为负表示净升力。'));
 return block
}
function comparisonMessage(label){
 const message=node('div',null,'turn reportMessage');
 message.dataset.pair=JSON.stringify([active,ref]);
 const text=comparison.explanation||comparison.conclusion||'';
 const body=node('div',null,'answerBody');
 const sentences=text.split(/(?<=。)/).filter(Boolean);
 for(let i=0;i<sentences.length;i+=2)body.append(node('p',sentences.slice(i,i+2).join('')));
 const delta=comparison.diagnostic?.reason?null:comparison.delta;
 const view=add(node('div',null,'answerLinks'),action('分区贡献',()=>desk.analysis()),action('效率图',()=>desk.analysis('efficiency')),action('轴荷平衡',()=>desk.analysis('balance')));
 message.append(answerTitle(label));
 const pair=comparisonPair(comparison);if(pair)message.append(pair);
 if(delta){
    const basis='B − A　·　末 100 步均值';
    const warning=comparison.diagnostic?.warning||comparison.diagnostic?.status==='trend_only'||text.includes('质量警告');
    const more=add(node('details'),node('summary','载荷明细与质量说明'));
    const values=absoluteLoads(comparison);
    more.append(add(node('div',null,'meanDetail'),node('small',basis),loadMetrics(delta)));
    if(values)more.append(values);
    more.append(body);
    message.append(node('small',basis,'basis'),loadMetrics(delta));
    if(warning)message.append(node('small','质量警告，仅供趋势分析','resultWarning'));
    message.append(more)
 }else message.append(body);
 const copy=copyAnswer([pair?.textContent,delta?'B − A · 末 100 步均值':'',text].filter(Boolean).join('\n'));
 copy.title=copy.ariaLabel='复制对比结论';message.append(view,copy);
 return message
}
function jobMessage(j){
 const box=node('div',null,'jobMessage');box.dataset.job=j.job_id;
 const line=add(node('div',null,'jobHeading'),glyph('chart'),node('span',jobLabel(j)),node('span',null,'space'),action('日志',()=>logs(j)));
 box.append(line);
 if(!end(j)){
   const strip=node('div',null,'progress'),bar=node('div');
   bar.style.width=j.step/10+'%';strip.classList.toggle('pending',!j.step);box.append(add(strip,bar))
 }
 if(j.error)box.append(node('p',j.error,'warn'));
 return box
}
function greeting(){
 const root=$('chat');delete root.dataset.conversation;$('returnLine').hidden=true;
 const job=jobs.find(j=>!end(j)&&(j.assembly_id?j.assembly_id===active:j.vehicle_id===active));
 root.replaceChildren();
 if(job){root.append(answerTitle('计算进度'),jobMessage(job));return}
 if(comparison&&!blankChat){
   root.append(comparisonMessage('对比结论'));
   if(tab==='parts')desk.partNote(vehicleOf(active),Object.keys(draft).filter(k=>!disabledParts.has(k)),signature(draft,disabledParts)!==signature(visibleParts()));
   return
 }
 const welcome=node('div',null,'welcome');
 const ready=modern&&vehicleOf(active)?.baseline_id;
 welcome.append(glyph('wave'),node('h2','想先聊点什么？'),
    node('p',!modern||ready?'问我风洞数据，或描述你的改装想法。':'查看车型参数，或开始计算原车下压力。'));
 root.append(welcome)
}
function transcript(){
 chatHeading();
 if(!conversation?.messages.length){greeting();return}
 const chat=$('chat'),same=chat.dataset.conversation===cid;
 const stick=!same||chat.scrollHeight-chat.scrollTop-chat.clientHeight<80;
 const previous=chat.scrollTop,region=q('#chat #regionalNote'),pair=region?.closest('.reportMessage')?.dataset.pair;
 const expanded=new Set([...chat.querySelectorAll('details[open]')].map(d=>(d.closest('[data-turn-id]')?.dataset.turnId||'')+'|'+d.querySelector('summary')?.textContent));
 chat.dataset.conversation=cid;chat.replaceChildren();
 if(conversation.archived)chat.append(add(node('div',null,'archiveNotice'),node('span','此对话已归档'),action('恢复对话',async()=>{await changeChat(conversation,{archived:false});transcript();$('sentence').focus()})));
 if(conversation.has_more)chat.append(action('加载更早的消息',async()=>{
    const key=cid,old=chat.scrollHeight,offset=chat.scrollTop,d=await tool('conversation_messages',{conversation_id:cid,before_seq:conversation.before_seq});
    if(cid!==key)return;conversation.messages.unshift(...d.messages);conversation.before_seq=d.before_seq;conversation.has_more=d.has_more;transcript();chat.scrollTop=offset+chat.scrollHeight-old
 }));
 for(const t of conversation.messages){
   const turn=node('div',null,'turn');
   turn.dataset.turnId=t.id||'';
   const pending=['accepted','running'].includes(t.state);
   const speaker=answerTitle(pending?'处理中…':'XunAero',t.engine||model);
   const reply=messageBody(t.reply,t.error);
   if(pending)reply.classList.add('notice');
   turn.append(messageQuestion(t.text),speaker,reply);
   for(const [n,x] of (t.citations||[]).entries())turn.append(action('['+(n+1)+'] '+(x.locator?.heading||x.title),()=>showCitation(x),'sourceLink'));
   if(t.parameters?.length){
      const section=add(node('details'),node('summary','装配参数与来源'));
      for(const parts of t.parameters)for(const [k,fields] of Object.entries(parts)){
        section.append(node('b',templates[k]?.name||k));
        for(let [f,z] of Object.entries(fields)){
           const v=({true:'开',false:'关',left:'左侧',right:'右侧',both:'双侧'})[z.value]??z.value;
           section.append(add(node('div',null,'pair'),node('span',templates[k]?.parameters?.[f]?.label||fieldNames[f]||f),node('span',v+(f.endsWith('mm')?' mm':f.endsWith('deg')?'°':'')+'　'+z.source)))
        }
      }
      turn.append(section)
   }
   if(t.calls?.length){
      const failed=t.calls.filter(c=>c.ok===false).length;
      const detail=add(node('details',null,'toolSteps'),node('summary',t.calls.length+' 次工具调用'+(failed?' · '+failed+' 次未成功':'')));
      for(const c of t.calls){
        const duration=Number.isFinite(c.seconds)?' '+c.seconds+'s':'';
        const line=add(node('div',null,'call'),node('em',c.ok===false?'×':'✓'),node('span',captions[c.tool]||c.tool),node('code',(captions[c.tool]?c.tool:'')+duration));
        if(c.parameters)detail.append(add(node('details',null,'trace'),add(node('summary'),line),node('pre',JSON.stringify({输入:c.parameters,结果:c.result},null,2))));else detail.append(line)
      }
      reply.before(detail)
   }
   agentBridge.trace(turn,t);
   if(t.revision_id){
      turn.append(add(node('div',null,'chattools'),action('查看该版本',async()=>{await selectRevision(t.revision_id,t.plan?.mode==='preview',chatSelection,t.workflow);if(!t.workflow)selectTab('parts')})));
   }
   if(t.reply&&!pending){
     const at=Number.isFinite(t.time)?new Date(1000*t.time):null;
     const tools=add(node('div',null,'replyActions'),copyAnswer(t.reply));
     if(at){const stamp=node('time',at.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}));stamp.title=at.toLocaleString('zh-CN');tools.append(stamp)}
     turn.append(tools)
   }
   chat.append(turn)
 }
 for(const jid of conversation.jobs.slice(-3)){
   const j=jobs.find(k=>k.job_id===jid);if(!j)continue;
   chat.append(jobMessage(j));
   if(j.stage==='completed'&&j.run_id===active&&comparison&&comparison.reference===j.compare_to&&!chat.querySelector('.reportMessage'))chat.append(comparisonMessage('对比结论'));
 }
 if(comparison&&!chat.querySelector('.reportMessage')&&comparison.reference===ref&&(!comparison.candidate||comparison.candidate===active)){
    chat.append(comparisonMessage(conversation.comparison_id===comparison.comparison_id?'对比结论':'当前视图对比'));
 }
 if(conversation.export_url)chat.append(link('打开对比报告 ↗',conversation.export_url));
 if(same){
    const report=chat.querySelector('.reportMessage');
    if(region&&report&&report.dataset.pair===pair)(report.querySelector('.reportPair')||report.querySelector('.speaker')).after(region);
    for(const d of chat.querySelectorAll('details'))if(expanded.has((d.closest('[data-turn-id]')?.dataset.turnId||'')+'|'+d.querySelector('summary')?.textContent))d.open=true
 }
 chat.scrollTop=stick?chat.scrollHeight:previous;
 $('returnLine').hidden=stick||chat.scrollHeight-chat.scrollTop-chat.clientHeight<80
}
let chatBase={},draftFolder='',drafts=new Map(),blankChat=false;
let chatSelection=0;
// Keep drafts in this tab, including an unsent new thread for each run and folder.
function draftKey(){return cid||JSON.stringify([chatBase,draftFolder])}
function leaveDraft(){
 const text=$('sentence').value;
 if(text.trim())drafts.set(draftKey(),text);else drafts.delete(draftKey())
}
function restoreDraft(){
 const key=draftKey();$('sentence').value=drafts.get(key)||'';drafts.delete(key)
}
async function startChat(id=BASE,rid='',folder='',blank=false){
 if(blank)workSession.save();$('saveAgain')?.remove();++chatSelection;leaveDraft();await choosePanel('dialogue');draftFolder=folder;blankChat=blank;externalToken='';
 chatBase=isFleet(id)?{vehicle_id:carFor(id).vehicle_id,revision_id:rid,...(isRun(id)?{run_id:id}:{})}:{run_id:id,revision_id:rid};conversation=null;cid='';localStorage.removeItem('chatId');restoreDraft();transcript()
}
async function ensureChat(){
 if(cid)return cid;
 const ticket=chatSelection;
 const d=await tool('conversation_start',{...chatBase,...(modern?{folder_id:draftFolder}:{})});
 if(ticket!==chatSelection)return null;
 draftFolder='';conversation=d;cid=d.conversation_id;localStorage.setItem('chatId',cid);return cid
}
async function openChat(id){
 workSession.save();const ticket=++chatSelection;++version;
 if($('left').classList.contains('onlyHistory'))await setHistory(false);
 if(modern&&location.search){
    const url=new URL(location.href);
    for(const k of ['run','tab','reference','split','device','proof','study','project','version','chat'])url.searchParams.delete(k);
    window.history.replaceState(window.history.state,'',url)
 }
 try{
 const [d,savedSession]=await Promise.all([tool(modern?'conversation_messages':'conversation_get',{conversation_id:id}),modern?workSession.load(id,ticket):null]);
 if(ticket!==chatSelection)return;
 const previousRef=ref;
 const f=d.assembly_flow;
 let session=savedSession;
 const follow=f&&f.revision_id===d.active_revision_id&&(!session||session.revision===f.revision_id&&session.active===f.assembly_id||
    session.version<d.version&&d.messages.at(-1)?.id===f.turn_id);
 leaveDraft();draftFolder='';blankChat=false;externalToken='';conversation=d;cid=id;restoreDraft();localStorage.setItem('chatId',id);
 await choosePanel('dialogue');
 ref=conversation.comparison_id?.split('--')[0]||jobs.find(j=>j.job_id===conversation.jobs.at(-1))?.compare_to||conversation.baseline||BASE;
 if(follow){
    await showAgentAssembly(f,ticket);
    if(ticket!==chatSelection)return;
    if(session?.revision===f.revision_id&&current){
       session={...session,active,ref,mode,tool:f.stage==='completed'&&unchangedAssembly(current,session.draft,session.disabled)?'analysis':session.tool};
    }else session=null
 }
 if(!follow&&session?.ref&&runs.some(r=>r.run_id===session.ref))ref=session.ref;
 const validSnapshot=session&&runs.some(r=>r.run_id===session.active&&vehicleOf(r.run_id)?.vehicle_id===session.vehicle);
 if(!follow&&session&&!validSnapshot&&!session.revision&&session.active!==session.vehicle){
    workSession.block(id);current=null;comparison=null;result=null;disabledParts.clear();draft={};$('viewer').replaceChildren();transcript();desk.missing(session);return
 }
 if(!follow&&validSnapshot){
    current=null;disabledParts.clear();draft=structuredClone(runs.find(r=>r.run_id===session.active)?.parameters||{});
    mode=session.mode;await display(session.active)
 }
 else if(!follow&&conversation.active_revision_id)await selectRevision(conversation.active_revision_id,conversation.preview_only&&conversation.messages.findLast(t=>t.plan?.mode)?.plan.mode==='preview',ticket);
 else if(!follow){
    const target=d.run_id||d.vehicle_id;
    const sameScene=result&&target===active&&ref===previousRef&&!current&&$('viewer').childElementCount;
    current=null;disabledParts.clear();draft=structuredClone(runs.find(r=>r.run_id===d.run_id)?.parameters||{});
    if(sameScene){
       if(tab==='parts')renderParts()
    }else{mode='cp';await display(target)}
 }
 if(ticket===chatSelection){
    if(!follow||session)await workSession.restore(session,ticket);
    if(ticket===chatSelection){
       transcript();
       if(session?.ref&&session.ref!==ref&&!runs.some(r=>r.run_id===session.ref))showError(Error('参照版本 '+session.ref+' 已缺失，请在分析对象中重新选择。'))
    }
 }
 }finally{workSession.unlock(ticket)}
}
async function newConversation(folder=''){
 if($('left').classList.contains('onlyHistory'))await setHistory(false);
 // Start a new thread in the current run without rebuilding the 3D scene.
 const id=isRun(active)||isFleet(active)?active:current?.baseline||BASE;
 const revision=current?.revision_id||'';
 await startChat(id,revision,folder,true);
 $('sentence').focus({preventScroll:true})
}
$('newChat').onclick=safely(()=>newConversation(historyOpen&&!archived&&!$('chatSearch').value.trim()?folderFilter:''));
$('sentence').onkeydown=e=>{
 if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){
    e.preventDefault();if(!$('submit').disabled)$('prompt').requestSubmit()
 }
};
let chatting=false;
$('prompt').onsubmit=async e=>{
 e.preventDefault();const message=$('sentence').value.trim();if(chatting||!message||conversation?.archived||conversation?.busy)return;
 chatting=true;blankChat=false;chatHeading();
 let requested=cid,accepted=false;
 try{
    requested=await ensureChat();if(!requested||requested!==cid)return;
    if($('sentence').value.trim()===message)$('sentence').value='';sizeComposer();
    // A run link sets the initial view. A reload after sending should reopen the saved thread.
    const url=new URL(location.href);
    if(modern&&url.searchParams.has('run')){
      for(const k of ['run','reference','split','device','proof'])url.searchParams.delete(k);
      window.history.replaceState(window.history.state,'',url);
    }
    const chat=$('chat');if(!conversation.messages.length)chat.replaceChildren();chat.append(messageQuestion(message),node('div','正在保存…','notice'));chat.scrollTop=chat.scrollHeight;
    const rid=crypto.randomUUID(),sentDraft=modern?[signature(draft),signature(draft,disabledParts)]:[];
    const opts=modern?{expected_version:conversation.version,wait:false,external_token:externalToken,...agentBridge.options(message)}:{};
    externalToken='';
    let out=await tool('conversation_send',{conversation_id:requested,text:message,view_id:viewId,request_id:rid,...opts});
    accepted=true;
    if(requested!==cid)return;
    if(out.state==='accepted'||out.state==='running'){
       agentBridge.pending(chat.lastChild,rid,opts);
       for(let n=0;;n++){
           await new Promise(r=>setTimeout(r,Math.min(300+n*100,2200)));
           if(cid!==requested)return;
           const d=await tool('conversation_messages',{conversation_id:requested,limit:40});
           if(!d.busy){out={conversation:d,turn:d.messages.find(t=>t.id===rid)};break}
       }
    }
    if(requested!==cid)return;
    conversation=out.conversation;await refresh();if(requested!==cid)return;
    if(!out.turn.error){
       const p=out.turn.plan||{};
       if(out.turn.workflow){
          const f=out.turn.workflow;
          if(sentDraft[0]===signature(draft)&&sentDraft[1]===signature(draft,disabledParts)){
             await showAgentAssembly(f);if(requested!==cid)return;
          }
       }else if(['add','update','remove','resume','undo','base'].includes(p.action)){
          const rid=conversation.active_revision_id;
          ref=jobs.find(j=>j.job_id===conversation.jobs.at(-1))?.compare_to||conversation.baseline||BASE;
          if(rid)await selectRevision(rid,p.mode==='preview');else{current=null;disabledParts.clear();draft={};mode='cp';await display(conversation.run_id)}
          if(requested!==cid)return;
          selectTab(p.mode==='preview'?'parts':'loads');
       }
       if(conversation.comparison_id&&p.action==='compare'&&!p.rank){
          const cmp=await tool('comparison_get',{comparison_id:conversation.comparison_id});if(requested!==cid)return;ref=cmp.reference;await display(cmp.candidate,false)
       }
    }
    transcript()
 }catch(err){if(requested!==cid&&!accepted&&requested&&!drafts.has(requested))drafts.set(requested,message);if(requested===cid){if(!accepted&&!$('sentence').value)$('sentence').value=message;if(cid&&modern)await syncMessages().catch(()=>{});transcript()}showError(err)}
 finally{chatting=false;externalToken='';chatHeading();if(modern)settleAssembly().catch(showError)}
};


async function refresh(){
 const [a,b]=await Promise.all([tool(modern?'vehicle_list':'case_list'),tool('job_list')]);jobs=b.items;
 if(modern){fleet=a.items;runs=fleet.flatMap(v=>v.runs)}else runs=a.items;
 fillChoices();desk.update();if(modern)resumeStockPlans();if(tab==='jobs')renderJobs();
 speedUI.status()
}
function announce(){
 return post('/api/session',{view_id:viewId,run_id:speedUI.scene()?.ids.at(-1)||active,reference:speedUI.scene()?.ids[0]||ref,mode,split,tab,layers:layers(),camera:windows().at(-1)?.tunnel.camera()||{},ready:windows().length>0}).catch(()=>{})
}
async function receive(cmd){
 const a=cmd.args,reply={view_id:viewId,id:cmd.id,status:'applied'};
 try{
   switch(cmd.action){
     case 'lab':await roadLab.command(a);break;
     case 'case':if(modern&&!runs.some(r=>r.run_id===a.run_id)){await fleetUI.focus(a.run_id);break}if(modern)ref=stockTag(a.run_id);await caseSelect(a.run_id);break;
     case 'pressure':await engineeringUI.select([a.reference,a.candidate],a.difference);break;
     case 'mode':setMode(a.mode);break;
     case 'camera':setCamera(a);break;
     case 'layers':setLayers(a);break;
     case 'station':setStation(a.index);break;
     case 'layout':
        selectTab(a.tab);
        if(a.chat!=null&&a.chat===$('left').inert)$('toggleChat').click();
        if(a.split!==null&&a.tab!=='engineering'){split=a.split;draw()}
        if(a.fullscreen===true&&!document.fullscreenElement)reply.status='user_gesture_required';
        if(!a.fullscreen&&a.fullscreen!==null&&document.fullscreenElement)await document.exitFullscreen();
        break;
     case 'capture':
        if(!windows().length)throw Error('视图加载中');
        reply.image=windows().at(-1).tunnel.capture();break
   }
   if(cmd.action==='case'||cmd.action==='layout'||cmd.action==='pressure')for(let i=0;i<45&&windows().length!==(split?2:1);i++)await new Promise(r=>setTimeout(r,110));
   await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));await announce()
 }catch(err){reply.status='error';reply.error=err.message}
 await post('/api/ack',reply)
}
const paths={
 plus:'M5 12h14M12 5v14',
 compare:'M3 4h18v16H3zM12 4v16',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 reset:'M3 10a9 9 0 1 1 1 7M3 4v6h6',
 fold:'M5 9l7 7 7-7',
 surface:'M3 6l9-4 9 4-9 4z M3 12l9 4 9-4 M3 17l9 4 9-4',mesh:'M3 3h18v18H3z M9 3v18 M15 3v18 M3 9h18 M3 15h18',camera:'M2 6h6l2-3h5l2 3h5v14H2z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',full:'M3 9V3h6 M15 3h6v6 M3 15v6h6 M15 21h6v-6',spin:'M3 8a10 10 0 0 1 17 1M15 9h5V4 M21 16A10 10 0 0 1 4 15 M9 15H4v5'};
for(let b of all('[data-icon]'))b.insertAdjacentHTML('afterbegin','<svg class="ico" viewBox="0 0 24 24"><path d="'+paths[b.dataset.icon]+'"/></svg>');
async function updateJob(j){
 if(end(j)){await refresh();await settleAssembly();desk.done(j);if(tab==='jobs')renderJobs();if(conversation?.jobs.includes(j.job_id)&&!chatting)transcript();return}
 if(j.device_key){await refresh();if(tab==='jobs')renderJobs();return}
 if(j.speed_key){speedUI.change(j);return}
 const chained=!j.assembly_id&&stockPlans.has(j.vehicle_id);
 const relevant=j.vehicle_id?(j.assembly_id?(j.assembly_id===active||j.revision_id===current?.revision_id):carFor(active)?.vehicle_id===j.vehicle_id&&!current):j.revision_id===current?.revision_id||j.assembly_id===current?.assembly_id&&conversation?.jobs.at(-1)===j.job_id;
 await refresh();
 if(chained)return;
 if(!chatting&&(conversation?.jobs.includes(j.job_id)||!cid&&relevant))transcript()
}
async function init(){
 const health=await fetch('/health').then(r=>r.json());model=health.model;initAgent(health);speedUI.install(health);q('[data-tab=fleetLab]').hidden=!health.capabilities.includes('fleet_matrix');if(modern)await refreshFolders();
 agentBridge.init(health);
 if(modern){
   storageOK=health.storage;
   setInterval(async()=>{try{const h=await fetch('/health').then(r=>r.json());storageOK=h.storage; if(!storageOK)txt('topState','原件服务不可用')}catch{txt('topState','工作台连接中断')}},15000)
 }
 templates=garageUI.registry(await tool('template_list'));await refresh();await loadResult(BASE);
 const params=new URLSearchParams(location.search),id=params.get('run'),thread=params.get('chat');
 const saved=/^chat-[a-z0-9_-]{6,48}$/.test(thread||'')?thread:localStorage.getItem('chatId');
 if(id&&runs.some(r=>r.run_id===id)){
    const run=runs.find(r=>r.run_id===id);
    if(modern){
        const params=new URLSearchParams(location.search);
        const selected=params.get('reference');
        ref=runs.some(r=>r.run_id===selected)?selected:run.baseline_id||stockTag(id);
        split=params.get('split')==='1'&&ref!==id;
    }
    await caseSelect(id)
  }
 else if(modern&&id&&isRun(id)){
    // Speed-study runs live in the published directory, outside vehicle_list's baseline selector.
    const record=(await tool('engineering_cases')).items.find(r=>r.run_id===id);
    const stock=record&&vehicleOf(record.vehicle_id)?.baseline_id;
    ref=stock||BASE;await caseSelect(ref);
    if(record)await fleetUI.focus(id);
    else showError(Error('指定算例未发布，已显示默认算例'))
 }
 else if(saved){try{await openChat(saved)}catch{await caseSelect(BASE)}}else await caseSelect(BASE);
 q('[data-tab=engineering]').hidden=!modern;
 const initial=saved&&!id&&cid?null:new URLSearchParams(location.search).get('tab');if(['parts','jobs','speeds','fleetLab','engineering'].includes(initial)&&!q('[data-tab='+initial+']').hidden)selectTab(initial);
 if(initial==='ride'&&modern)await speedUI.workbench({ride:true});
 if(initial==='performance'&&modern)await speedUI.workbench({proof:new URLSearchParams(location.search).get('proof')});
 if(['regions','wake','separation','loads3d','efficiency','balance'].includes(initial)&&modern){
    await regionUI.open(id||active,new URLSearchParams(location.search).get('reference')||'',initial==='regions'?'region':initial)
 }
 if(initial==='drag'&&modern&&!$('cdOpen').hidden&&id===active)$('cdOpen').click();
 if(initial==='parts'&&modern){
    const params=new URLSearchParams(location.search);
    if(params.get('device')==='1')$('deviceOpen')?.click();
    const proof=params.get('proof');
    if(/^proof-[0-9a-f]{14}$/.test(proof||''))devices.report(proof).catch(showError)
 }
 if(initial==='lines'&&modern)desk.openLayers();
 if(initial==='analysis'&&modern)await desk.analysis();
 if(initial==='vehicle')selectTab('vehiclePane');
 if(initial==='projects'&&modern){
   const p=new URLSearchParams(location.search);await desk.projects(p.get('project')?{project_id:p.get('project'),version:Number(p.get('version'))||0}:undefined)
 }
 const stream=new EventSource('/api/events?view_id='+viewId);
 if(modern){agentEvents(stream);agentBridge.events(stream)}
 stream.addEventListener('viewCommand',e=>receive(JSON.parse(e.data)).catch(showError));
 stream.addEventListener('job',e=>updateJob(JSON.parse(e.data)).catch(showError));
 stream.addEventListener('import',()=>refresh());
 stream.onopen=async()=>{await refresh();await settleAssembly();announce();if(modern&&cid&&!chatting&&conversation.busy)await syncMessages();
    const j=jobs.find(j=>j.revision_id===current?.revision_id&&j.job_id===conversation?.jobs.at(-1));
    if(j&&active.startsWith('asm-')&&conversation.messages.at(-1)?.plan?.mode!=='preview')await updateJob(j)
 };
 setInterval(()=>announce(),4500);
 setInterval(()=>{if(document.visibilityState==='visible')refresh().then(settleAssembly).catch(()=>{})},20000)
}
desk.mount();workSession.install();init().catch(showError);
