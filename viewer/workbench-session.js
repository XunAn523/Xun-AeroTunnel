'use strict';
// Per-chat engineering state, separately versioned from messages. No credentials or message bodies.
const workSession=(()=>{
 let timer,restoring=0,region=null,pending=null,blocked='';
 const memory=new Map(),saved=new Map();
 const key=id=>'xa.workspace.'+id;
 const endpoint=id=>'/api/workbench/'+encodeURIComponent(id);
 function capture(){
   const v=vehicleOf(active);if(!v)return;
   const conditions=tab==='speeds'?{ride:$('rideToggle')?.getAttribute('aria-pressed')==='true'}:{};
   for(const el of all('#speeds input,#speeds select,#studyForm input,#studyForm select,#studyForm textarea,#parts .devPane input,#parts .devPane select')){
      if((el.closest('#speeds,#studyForm')&&tab!=='speeds')||!el.id||el.type==='file'||el.type==='password'||el.id==='sweepKey'||!el.checkValidity())continue;
      conditions[el.id]=el.type==='checkbox'?el.checked:el.value
   }
   const m=garageUI.state(v),s=region?.state;
   return {active,ref,...desk.snapshot(),vehicle:v.vehicle_id,revision:current?.revision_id||'',version:conversation?.version,
      camera:preset?{preset,spin}:windows().at(-1)?.tunnel.camera()||camera||{preset:'home',spin},split,mode,layers:layers(),draft:structuredClone(draft),disabled:[...disabledParts],
      selected:editingParts.get(v.vehicle_id),conditions,assemblyRef:plannedReference.get(v.vehicle_id)||'',
      partsState:{labels:m.labels,closed:[...m.closed||[]],folds:[...m.folds||[]],locked:[...m.locked]},
      rig:s?{a:region.a,b:region.b,az:s.az,el:s.el,scale:s.scale,key:s.key,metric:s.metric,local:s.local,controls:Object.fromEntries(all('#rgFilters select:not(#analysisField),#rgCamera').filter(x=>x.id).map(x=>[x.id,x.value]))}:null}
 }
 function schedule(){if(!cid||restoring||!modern)return;clearTimeout(timer);timer=setTimeout(save,450)}
 function save(){
    clearTimeout(timer);
    if(!modern||!cid||blocked===cid||restoring||!desk.ready()||!conversation)return;
    const obj=capture();if(!obj)return;
    const id=cid,text=JSON.stringify(obj);
    if(saved.get(id)===text)return;
    obj.stamp=Date.now();memory.set(id,obj);
    try{localStorage.setItem(key(id),JSON.stringify(obj))}catch{}
    saved.set(id,text);
    fetch(endpoint(id),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj),keepalive:true})
       .then(r=>{if(!r.ok)throw Error();if(cid===id)$('saveAgain')?.remove()}).catch(()=>{
         if(memory.get(id)!==obj)return;
         saved.delete(id);
         if(cid===id&&!$('saveAgain')){
             const retry=action('草稿仅在本机 · 重试',()=>{retry.remove();save()});
             retry.id='saveAgain';$('chatSurface').insertBefore(retry,$('dialogue'))
         }
       })
 }
 async function load(id,ticket){
    $('saveAgain')?.remove();blocked='';restoring=ticket;clearTimeout(timer);
    let local=memory.get(id);
    try{local??=JSON.parse(localStorage.getItem(key(id))||'null')}catch{}
    try{const r=await fetch(endpoint(id));if(r.ok){const remote=await r.json();if(remote.stamp>(local?.stamp||0))local=remote}}catch{}
    return local
 }
 function unlock(ticket){if(restoring===ticket)restoring=0}
 function setup(s){
    const v=vehicleOf(active);if(!v||s.vehicle!==v.vehicle_id)return false;
    if(Object.keys(s.draft).some(k=>!Object.hasOwn(templates,garageUI.base(k))))return false;
    const m=garageUI.state(v),p=s.partsState||{};
    m.labels=p.labels||{};m.locked=new Set(p.locked);m.closed=new Set(p.closed);m.folds=new Set(p.folds);m.undo=[];m.redo=[];
    editingParts.set(v.vehicle_id,s.selected);
    if(s.assemblyRef)plannedReference.set(v.vehicle_id,s.assemblyRef);else plannedReference.delete(v.vehicle_id);
    draft=structuredClone(s.draft);disabledParts=new Set(s.disabled);
    split=!!s.split&&active!==ref;mode=result&&s.mode==='cp'?'cp':'mesh';camera=s.camera;
    if(split!==$('viewer').classList.contains('split'))draw();
    setMode(mode);if(s.camera)setCamera(s.camera);
    setLayers(s.layers||{});
    return true
 }
 async function restore(s,ticket){
    if(ticket!==chatSelection)return;
    if(!s||!setup(s)){
       selectTab('loads');
       if(s)showError(Error('会话的车型或装配版本已不可用，请在车型与历史版本中重新选择。'));
       return
    }
    pending=s.view?s.rig:null;
    if(s.tool==='analysis'&&s.view&&s.view!=='loading'&&s.rig)await regionUI.open(s.rig.b,s.rig.a||'__single',s.view);
    else if(s.tool==='analysis')selectTab('loads');
    else if(s.tool==='vehicle')selectTab('vehiclePane');
    else if(s.tool==='speeds'&&s.conditions?.pfMode)await speedUI.workbench({ride:s.conditions.ride,restore:s.conditions});
    else if(s.tool==='speeds'&&s.conditions?.sweepSpeeds)speedUI.fromDraft();
    else if(s.tool==='speeds'&&s.conditions?.studyHistory)await speedUI.openStudy({vehicle_id:s.vehicle,study_id:s.conditions.studyHistory});
    else if(s.tool==='projects')await desk.projects();
    else if(['parts','jobs','speeds','fleetLab'].includes(s.tool))await selectTab(s.tool);
    if(ticket!==chatSelection)return;
    if(s.data==='logSlot'&&s.job&&jobs.find(j=>j.job_id===s.job))await desk.showLog(jobs.find(j=>j.job_id===s.job));
    else if(all('#dataMenu button').some(b=>b.dataset.data===s.data))desk.showData(s.data,false);
    if(!s.conditions?.pfMode&&Object.keys(s.conditions||{}).length){
       let tries=0;
       const apply=()=>{
          if(ticket!==chatSelection||tab!=='speeds'&&tab!=='parts')return;
          if(!(s.conditions.sweepSpeeds?$('sweepSpeeds'):Object.keys(s.conditions).some(k=>$(k)))&&++tries<20)return setTimeout(apply,130);
          for(const [k,v] of Object.entries(s.conditions)){
             const el=$(k);if(k==='studyHistory'||!el?.closest('#speeds,#studyForm,#parts .devPane')||!el.matches('input,select')||el.type==='file')continue;
             if(el.type==='checkbox')el.checked=v;else el.value=v;
             el.dispatchEvent(new Event('input',{bubbles:true}))
          }
          if(s.conditions.sweepSpeeds)$('sweepSpeeds')?.oninput?.();
       };apply()
    }
 }
 function regionState(d){
    const s=pending;pending=null;if(!s||s.b!==d.candidate.run_id)return;
    return {az:s.az,el:s.el,scale:s.scale,key:s.key,controls:s.controls}
 }
 function install(){
    for(const type of ['change','pointerup','input','click'])document.addEventListener(type,schedule,true);
    window.addEventListener('pagehide',save)
 }
 return {block(id){blocked=id},schedule,save,install,load,restore,unlock,regionState,trackRegion(state,d){region={state,a:d.reference?.run_id||'',b:d.candidate.run_id}},clearRegion(s){if(s===region?.state)region=null}}
})();
