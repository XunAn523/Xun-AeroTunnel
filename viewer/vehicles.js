'use strict';
let fleet=[];
const stockID='cayman-987-2';
function carFor(id){
 return vehicleOf(id);
}
function isFleet(id){return id?.startsWith('flow-')||fleet.some(v=>v.vehicle_id===id&&!v.profile?.fixed)}
function drawFleet(){
 if(!fleet.length)return;
 const reading=engineeringUI.scene()||fleetUI.scene(),v=carFor(reading?.vehicle_id||active);if(!v){txt('topState','车型待核对');return}const custom=!v.profile?.fixed;
 $('legacyCar').hidden=true;$('fleetControls').hidden=false;
 const menu=$('vehicle');menu.replaceChildren();
 for(const i of fleet)option(menu,i.vehicle_id,i.name);
 menu.value=v.vehicle_id;menu.disabled=saving||!!reading;
 menu.title=reading?'三维区只读预览 · 原对话和当前草稿保持不变':'';
 menu.onchange=()=>{
   const keepEditor=tab==='parts',vid=menu.value;
   pickCar(vid).then(()=>{
     if(keepEditor&&tab!=='parts'&&vehicleOf(active)?.vehicle_id===vid)selectTab('parts');
   }).catch(showError);
 };
 $('compareCars').onclick=()=>compareCars().catch(showError);
 $('importCar').onclick=importCar;
 const job=jobs.find(j=>j.vehicle_id===v.vehicle_id&&!j.assembly_id&&!j.speed_key&&!end(j));
 const solve=$('solveCar');solve.hidden=!!reading||!custom||!!v.baseline_id;solve.disabled=false;
 solve.textContent=job?'查看任务':v.baseline_id?'重新计算':'计算下压力';
 solve.onclick=()=>job?selectTab('jobs'):submitCar(v).catch(showError);
 partsHeader(v);
 q('[data-tab=parts]').textContent='改装装配';
 const credit=$('modelCredit');credit.replaceChildren('模型改自 ');
 const by=v.profile?.credit||v.spec.credit||'本地导入',src=v.profile?.source||v.spec.source;
 credit.append(src?link(by,src):by);
 if(/CC BY/i.test(by))credit.append(' · ',link('许可','https://creativecommons.org/licenses/by/4.0/'))
}
async function pickCar(vid){
 const v=fleet.find(a=>a.vehicle_id===vid);
 if(!v)throw Error('目标车型未登记，请核对车型编号');
 workSession.save();storeDraft();ref=v.baseline_id||BASE;split=false;
 if(v.baseline_id)return caseSelect(v.baseline_id,false);
 current=null;disabledParts.clear();draft={};await display(vid,false);await startChat(vid);selectTab('parts')
}
async function submitCar(v){
 if(v.baseline_id&&computeUI.useStudy())return speedUI.single(v,{},[],'');
 async function launch(){
  $('modal').close();$('solveCar').disabled=true;
  try{
    const j=await tool('vehicle_solve',{vehicle_id:v.vehicle_id,force_recompute:!!v.baseline_id,idempotency_key:crypto.randomUUID()});
    await refresh();
    if(j.stage==='completed')await caseSelect(j.run_id);else selectTab('jobs')
  }finally{drawFleet()}
 }
 if(v.baseline_id)return modal('重新计算整车载荷',node('p',v.name+' 将重新建网并计算 1000 步，已归档结果仍会保留。'),action('提交计算',launch,'black'));
 await launch()
}
const carFields=[
 ['length_mm','车长',3600,5100],['width_mm','车宽（不含后视镜）',1480,2120],['height_mm','车高',1050,1850],
 ['wheelbase_mm','轴距',2100,3180],['overhang_mm','前悬长度',480,1230],['clearance_mm','最小离地间隙',75,245],
 ['front_track_mm','前轮距',1250,1870],['rear_track_mm','后轮距',1250,1870],
 ['diameter_mm','前轮外径',510,815],['tyre_mm','前胎宽',155,355],['rear_diameter_mm','后轮外径（选填）',510,815],['rear_tyre_mm','后胎宽（选填）',155,355]
];
async function compareCars(){
 const ready=fleet.filter(v=>v.baseline_id),base=carFor(ref);
 const waiting=fleet.filter(v=>!v.baseline_id);
 const panel=node('div',null,'batch');
 if(waiting.length){
    panel.append(node('p','待计算的车型会逐台使用同一个求解队列。','minor'));
    const boxes=[];
    for(const v of waiting){
       const job=jobs.find(j=>j.vehicle_id===v.vehicle_id&&!end(j));
       const check=node('input');check.type='checkbox';check.value=v.vehicle_id;check.checked=!job;check.disabled=!!job;
       boxes.push(check);panel.append(add(node('label'),check,node('span',v.name),node('span',job?jobLabel(job):'待计算','minor')))
    }
    const send=action('计算所选车型',async()=>{
      const ids=boxes.filter(b=>b.checked&&!b.disabled).map(b=>b.value);
      if(!ids.length)throw Error('请选择至少一台待计算的车。');
      send.disabled=true;
      try{
        if(ids.length===1)await tool('vehicle_solve',{vehicle_id:ids[0],idempotency_key:crypto.randomUUID()});
        else await tool('vehicle_batch',{vehicle_ids:ids,idempotency_key:crypto.randomUUID()});
        $('modal').close();await refresh();selectTab('jobs')
      }finally{send.disabled=false}
    },'black');
    if(boxes.some(b=>!b.disabled))panel.append(send);
    panel.append(action('任务进度 ↗',()=>{$('modal').close();selectTab('jobs')}));
 }
 if(ready.length<2)return modal('多车对比',node('p','完成至少两台车的独立风洞计算后，即可查看下压力对比。'),panel);
 const menu=node('select');menu.setAttribute('aria-label','多车参照');
 ready.forEach(v=>option(menu,v.baseline_id,v.name));menu.value=base.baseline_id;
 const body=node('div',null,'fleetTable'),hint=node('p','每车选用最新的整车基线，108 km/h、零偏航，取末 100 步均值。正值向下，负值代表净升力。','minor');
 modal('多车对比',add(node('label','参照车型'),menu),body,hint,panel);
 async function update(){
   const tags=[menu.value,...ready.map(v=>v.baseline_id).filter(k=>k!==menu.value)];
   const data={rows:[],reference:tags[0]};
   for(let k=1;k<tags.length;k+=15){
     const group=await tool('vehicle_compare',{run_ids:[tags[0],...tags.slice(k,k+15)]});
     data.rows.push(...group.rows.slice(k===1?0:1))
   }
   if(menu.value!==data.reference)return;
   const t=node('table'),tr=node('tr');
   for(const title of ['车型','下压力 N','并列差值 N','前轴 N','后轴 N','阻力 N','Cd','Cl'])tr.append(node('th',title));
   t.append(add(node('thead'),tr));
   for(const row of data.rows){
    const val=row.values;
    const button=action(row.name,async()=>{$('modal').close();ref=menu.value;split=row.run_id!==ref;await caseSelect(row.run_id)});
    t.append(add(node('tr'),add(node('td'),button),...[fmt(val.down_N),(row.descriptive_delta||row.delta)?signed((row.descriptive_delta||row.delta).down_N):'—',fmt(val.front_down_N),fmt(val.rear_down_N),fmt(val.drag_N),fmt(val.Cd,4),fmt(val.Cl,4)].map(v=>node('td',v))))
   }
   body.replaceChildren(t)
 }
 menu.onchange=()=>update().catch(showError);await update()
}

function importCar(){
 const form=node('form',null,'vehicleForm'),inputs={},grid=node('div',null,'specGrid');
 const note=node('p','请选择完整的四轮乘用车，去掉地面、背景和附件场景。支持单文件 GLB、OBJ、STL，最多 100 MiB。尺寸均为毫米。','minor');
 function field(k,t,type,required=true){
   const e=inputs[k]=node(type==='select'?'select':'input');
   if(type!=='select')e.type=type;
   e.required=required;e.name=k;
   const lab=add(node('label',t),e);grid.append(lab);return e
 }
 const file=field('file','模型文件','file');file.accept='.glb,.obj,.stl';file.parentNode.className='wide';
 const name=field('name','车型名称','text');name.maxLength=56;name.minLength=2;
 for(const [k,t] of [['front','车头朝向'],['up','竖直向上']]){
   const el=field(k,t,'select');
   option(el,'','选择源坐标方向');
   for(const a of ['-X','+X','-Y','+Y','-Z','+Z'])option(el,a,a)
 }
 for(const [k,t,min,max] of carFields){
   const optional=['rear_diameter_mm','rear_tyre_mm'].includes(k);
   const el=field(k,t,'number',!optional);el.min=min;el.max=max;el.step='any';el.placeholder=optional?'默认与前轮相同':min+' – '+max
 }
 field('aliases','车型别名（逗号分隔）','text',false).placeholder='可选，例如车辆代号';
 field('credit','署名与授权（选填）','text',false);
 field('source','来源网址（选填）','url',false).placeholder='https://…';
 const fill=action('填入 GR86 示例参数',()=>{
  const v=fleet.find(x=>x.vehicle_id==='gr86-zn8');
  if(v)for(const [k,s] of Object.entries(v.spec))if(inputs[k])inputs[k].value=s
 });
 const submit=node('button','导入并预览','black'),state=node('p','','warn'),hints=node('div',null,'axisHints');
 let cached=null;
 function params(){
   const spec=Object.fromEntries(Object.entries(inputs).filter(([k,x])=>k!=='file'&&(x.type!=='number'||x.value!=='')).map(([k,x])=>[k,x.type==='number'?x.valueAsNumber:x.value.trim()]));
   if(spec.aliases)spec.aliases=spec.aliases.split(/[,，、]/).map(x=>x.trim()).filter(Boolean);else delete spec.aliases;
   return spec
 }
 async function upload(){
   const f=file.files[0];
   if(!f||f.size>104857600)throw Error('请选择 100 MiB 以内的车模文件。');
   if(cached?.file===f)return cached.id;
   state.textContent='正在上传模型…';
   const u=await fetch('/api/vehicle-upload?name='+encodeURIComponent(f.name),{method:'POST',body:f});
   const a=await u.json();if(!u.ok)throw Error(a.detail||a.error||'上传失败');
   if(file.files[0]!==f)throw Error('文件已切换，请重新检查。');
   cached={file:f,id:a.artifact_id};return cached.id
 }
 const scan=action('识别朝向与轮位',async()=>{
   for(const [k,x] of Object.entries(inputs))if(!['front','up'].includes(k)&&!x.reportValidity())return;
   scan.disabled=submit.disabled=true;hints.replaceChildren();
   try{
     const spec=params(),artifact_id=await upload();
     state.textContent='正在匹配车身比例和四轮接地点…';
     const d=await tool('vehicle_calibrate',{artifact_id,spec});
     if(JSON.stringify(spec)!==JSON.stringify(params())||cached.file!==file.files[0])throw Error('输入已变更，请重新识别');
     state.textContent=d.ambiguous?'车头朝向不唯一，请核对源文件后选择。':'请核对朝向，点击候选项填入。';
     for(const v of d.choices.slice(0,2)){
       const btn=action('车头 '+v.front+' · 向上 '+v.up,()=>{inputs.front.value=v.front;inputs.up.value=v.up;state.textContent='请确认模型朝向与尺寸，然后导入。'});
       hints.append(add(node('div',null,'flFlex'),btn,node('small',v.dimensions_mm.join(' × ')+' mm（含镜） · 四轮最低点 '+v.contacts.map(x=>x??'缺失').join(' / ')+' mm')))
     }
   }catch(e){state.textContent=e.message}finally{scan.disabled=submit.disabled=false}
 });
 submit.type='submit';
 file.onchange=()=>{if(!name.value)name.value=file.files[0]?.name.replace(/\.[^.]+$/,'').slice(0,56)||''};
 form.append(note,grid,hints,state,add(node('div',null,'flFlex'),fill,scan,submit));
 modal('导入车型',form);
 form.onsubmit=async e=>{
   e.preventDefault();
   if(submit.disabled)return;
   submit.disabled=true;
   try{
     const f=file.files[0];if(f.size>104857600)throw Error('该文件超过 100 MiB。');
     if(inputs.front.value[1]===inputs.up.value[1])throw Error('车头与向上轴应相互垂直。');
     const spec=params(),artifact_id=await upload();
     state.textContent='正在校验轮位、封闭车身并计算投影面积…';
     const v=await tool('vehicle_import',{artifact_id,spec});
     await refresh();
     if(form.isConnected&&$('modal').open){$('modal').close();await pickCar(v.vehicle_id);showCalibration(v)}
   }catch(err){state.textContent=err.message||String(err)}finally{submit.disabled=false}
 }
}
'use strict';
// In-progress changes are local to each vehicle. A preview or calculation creates an immutable revision.
const savedParts=new Map(), plannedReference=new Map();
function vehicleOf(id){
 if(id?.startsWith('asm-')||id?.startsWith('job-')){
  const vid=current?.vehicle_id||stockID;
  return fleet.find(v=>v.vehicle_id===vid)
 }
 return fleet.find(v=>v.vehicle_id===id||v.runs.some(r=>r.run_id===id))
}
function stockTag(id=active){return vehicleOf(id)?.baseline_id||BASE}
function hasParts(){return Object.keys(draft).some(k=>!disabledParts.has(k))}
function signature(parts,disabled=[]){
 const off=new Set(disabled);
 return JSON.stringify(Object.keys(parts).sort().filter(k=>!off.has(k)).map(k=>[k,
  Object.keys(templates[k].fields).map(f=>parts[k][f]??templates[k].fields[f][0])]))
}
function visibleParts(){
 return result?.summary?.variant?.parameters||(!isRun(active)&&current?.active)||{}
}
function storeDraft(){
 if(!modern||!Object.keys(draft).length)return;
 const vid=vehicleOf(active)?.vehicle_id;
 const match=signature(draft,disabledParts)===signature(visibleParts());
 if(vid)savedParts.set(vid,{parts:structuredClone(draft),disabled:[...disabledParts],
     target:match?active:null,reference:ref,revision:match?current?.revision_id:null})
}
// Only the candidate frame follows edits. The reference and the persisted
// result remain untouched. Other tabs continue to inspect the saved case.
let liveEdit=null;
const focusPart=document.getElementById('detailPart');
focusPart.onclick=()=>{
 const frame=$('viewer').lastElementChild?.contentWindow;
 const state=frame?.tunnel?.detailCamera(focusPart.dataset.part);
 if(state)setCamera(state);
};
function labelSourceCase(){
 const menu=$('choice'),item=menu.selectedOptions[0];
 if(!item)return;
 const label=item.dataset.label??=item.textContent;
 item.textContent=liveEdit&&!liveEdit.pristine?'基于 '+label:label;
 menu.title=item.textContent;
}
function connectDraft(w=$('viewer').lastElementChild?.contentWindow){
 if(!w?.updateDraft||w!==$('viewer').lastElementChild?.contentWindow)return;
 if(tab==='parts'&&modern){
   const car=vehicleOf(active);
   const fixed=car.profile?.fixed??(car.vehicle_id===stockID);
   w.prepareDraft(fixed?BASE:car.vehicle_id,fixed).catch(()=>{});
 }
 w.updateDraft(liveEdit);
}
function showLiveEdit(request){
 const on=!!request,changed=on!==!!liveEdit||request?.pristine!==liveEdit?.pristine;
 const switched=!!request?.selected!==!!liveEdit?.selected;
 liveEdit=request;
 const key=request?.selected;
 focusPart.hidden=!key;
 if(key&&focusPart.dataset.part!==key){
   focusPart.dataset.part=key;
   focusPart.querySelector('span').textContent='聚焦'+templates[key].name;
   focusPart.title='切换到零件近景，点复位返回整车';
 }
 if(changed){
   labelSourceCase();
   q('main').classList.toggle('editingDraft',on&&!liveEdit.pristine);
   q('.right').classList.toggle('liveEdit',on);q('.right').classList.toggle('cleanAssembly',!!request?.pristine);
   for(const e of all('.modes [data-mode],#flow,#lowFlow,#files,.checkRun')){
     e.disabled=on||(e.dataset.mode==='cp'&&!result);
   }
   q('[data-view=base]').textContent=on?'底盘':'底盘气流';
 }
 if(changed||switched)partsHeader(vehicleOf(active));
 if(changed||on||tab==='parts')connectDraft();
 if(changed)gpuPanel.stripState();
}
function syncDraft(v,changed,keys){
 if(tab!=='parts'||vehicleOf(active)?.vehicle_id!==v.vehicle_id)return;
 const fixed=v.profile?.fixed??(v.vehicle_id===stockID);
 const parts=Object.fromEntries(keys.map(k=>[k,{...partDefaults(k),...draft[k]}]));
 const pick=editingParts.get(v.vehicle_id);
 const selected=keys.includes(pick)?pick:keys[0];
 roadLab.changed();
 stlUI.preview(changed||keys.length?{pristine:!changed,source:fixed?BASE:v.vehicle_id,fixed,name:v.name,parts,selected}:null,v);
}
function partsHeader(v){
 const menu=$('assemblyMode');
 const baseline=v?.baseline_id;
 menu.hidden=!baseline;
 if(!baseline)return;
 const stock=liveEdit?!Object.keys(liveEdit.parts).length:active===baseline;
 for(const btn of menu.querySelectorAll('button')){
   const selected=btn.id==='originalView'?stock:!stock;
   btn.classList.toggle('chosen',selected);btn.setAttribute('aria-pressed',String(selected));
   btn.disabled=saving;
 }
 $('originalView').onclick=()=>showOriginal().catch(showError);
 $('fittedView').onclick=()=>showFitted().catch(showError);
}
async function showOriginal(){
 if(saving)return;
 const v=vehicleOf(active);storeDraft();
 const edit=tab==='parts';workSession.save();
 if(!v.baseline_id){
   draft={};disabledParts.clear();renderParts();return;
 }
 ref=v.baseline_id;
 plannedReference.delete(v.vehicle_id);
 await caseSelect(v.baseline_id,false);
 if(edit)selectTab('parts')
}
async function showFitted(){
 if(saving)return;
 const v=vehicleOf(active);
 if(v.baseline_id&&active!==v.baseline_id){
   if(!hasParts()&&Object.keys(visibleParts()).length){
     draft=structuredClone(visibleParts());disabledParts.clear()
   }
   selectTab('parts');return
 }
 if(hasParts()){selectTab('parts');return}
 const old=savedParts.get(v.vehicle_id);
 if(old){
   draft=structuredClone(old.parts);disabledParts=new Set(old.disabled);
   const ready=v.runs.find(r=>r.run_id===old.target&&r.assembly_id);
   if(ready){
      ref=v.runs.some(r=>r.run_id===old.reference)?old.reference:v.baseline_id;
      current=old.revision?await tool('design_get',{revision_id:old.revision}):null;
      mode='cp';await display(old.target,false);await startChat(old.target,old.revision||'');selectTab('parts');return
   }
   if(old.revision&&old.target?.startsWith('asm-')){
      await selectRevision(old.revision,true);await startChat(v.baseline_id,old.revision);selectTab('parts');return
   }
   selectTab('parts');return
 }
 const latest=v.runs.find(x=>x.assembly_id);
 if(latest){ref=v.baseline_id;await caseSelect(latest.run_id)}
 selectTab('parts')
}
// Local parameter sketch only. The validated geometry is built by configuration_apply.
function sketchPart(root,k,p){
 const ns='http://www.w3.org/2000/svg';
 const svg=document.createElementNS(ns,'svg');
 svg.setAttribute('viewBox','0 0 236 126');svg.setAttribute('aria-hidden','true');
 const point=(x,y,z)=>[118+x*.126-y*.066,85+x*.011+y*.057-z*.146];
 function shape(points,style='',open=false){
    const path=document.createElementNS(ns,'path');
    path.setAttribute('d','M'+points.map(a=>point(...a).map(n=>n.toFixed(2)).join(' ')).join('L')+(open?'':'Z'));
    path.setAttribute('class',style);svg.append(path)
 }
 const rad=d=>d*Math.PI/180;
 let caption='';
 if(k==='rear_wing'){
    const h=p.height_mm,w=p.span_mm/2,c=p.chord_mm/2,s=p.spacing_mm/2,o=p.offset_mm,t=Math.tan(rad(p.geometric_angle_deg));
    const edge=(x,y,z=0)=>[x,y-o,h-y*t+z];
    shape([[-s-105,-115,0],[s+105,-115,0],[s+105,115,0],[-s-105,115,0]],'baseLine');
    for(const x of [-s,s]){
       shape([[x,-37-o,0],[x,37-o,0],edge(x,49),edge(x,-52)],'support');
       shape([[x-26,-42-o,0],[x+26,-42-o,0],[x+26,42-o,0],[x-26,42-o,0]],'support')
    }
    const plate=x=>shape([edge(x,-c,-38),edge(x,c,-38),edge(x,c,42),edge(x,-c,42)],'accent');
    if(p.endplates)plate(-w);
    shape([edge(-w,-c),edge(w,-c),edge(w,c),edge(-w,c)],'surface');
    shape([edge(-w,c),edge(w,c),edge(w,c,-22),edge(-w,c,-22)],'accent');
    if(p.endplates)plate(w);
    shape([edge(-w,-c*.55,4),edge(w,-c*.55,4)],'guide',true);
    caption='翼展 '+p.span_mm+' mm · 攻角 '+p.geometric_angle_deg+'°'
 }else if(k==='rear_diffuser'){
    const w=p.width_mm/2,l=p.length_mm/2,h=Math.tan(rad(p.angle_deg))*p.length_mm;
    const edge=(x,y,z=0)=>[x*1.13,y*1.16,145+(y===l?h:0)+z];
    shape([edge(-w,-l),edge(w,-l),edge(w,l),edge(-w,l)],'surface');
    shape([edge(-w,l),edge(w,l),edge(w,l,-17),edge(-w,l,-17)],'accent');
    for(let i=1;i<=p.fins;i++){
       const x=-w+i*2*w/(p.fins+1);
       shape([edge(x,-l),edge(x,l),edge(x,l,-108),edge(x,-l,-28)],'support')
    }
    caption='斜面抬升 '+fmt(h,1)+' mm · '+p.fins+' 片导流片'
 }else{
    const c=p.chord_mm/2,t=Math.tan(rad(p.angle_deg));
    const offset=(p.position_x_mm??-1891)+1891;
    const edge=(x,y,z=0)=>[x*2.40,(y-offset)*1.72,128+(p.height_mm-375)*.7-y*t*1.9+z];
    shape([edge(-146,-c,-70),edge(146,-c,-70),edge(146,c,-70),edge(-146,c,-70)],'baseLine');
    for(const sign of [-1,1]){
       if(p.side!=='both'&&p.side!==(sign<0?'left':'right'))continue;
       for(let i=0;i<p.count;i++){
          const x=sign*(144+p.extension_mm),z=i*120,a=edge(sign*103,-c,z),b=edge(x,-c*.6,z+10),d=edge(x,c,z+58),e=edge(sign*103,c,z);
          shape([a,b,d,e],'surface');
          shape([e,d,edge(x,c,z+36),edge(sign*103,c,z-18)],'accent')
       }
    }
    caption=({both:'双侧',left:'左侧',right:'右侧'})[p.side]+' · 每侧 '+p.count+' 片 · 外伸 '+p.extension_mm+' mm'
 }
 root.replaceChildren(node('span','参数示意'),svg,node('small',caption))
}
const editingParts=new Map();
const partMarks={
 rear_wing:'M2 8l20-3-3 4-15 2zM8 11v6m8-7v6M5 18l14-2',
 rear_diffuser:'M3 10l15-4 4 7-16 5zM6 14l14-4M8 10l2 6m3-8 2 6m2-7 2 6',
 front_canard:'M3 5q5 7 17 5l-3 4Q7 14 3 5Zm1 8q5 5 14 4l-3 3Q7 19 4 13Z'
};
function partDefaults(k){
 return Object.fromEntries(Object.entries(templates[k].fields).map(([f,b])=>[f,b[0]]))
}
function validConfiguration(){
 for(const input of all('#parts input[type=number]')){
    if(!input.disabled&&!input.checkValidity()){for(let e=input.closest('details');e;e=e.parentElement.closest('details'))e.open=true;input.focus();return false}
 }
 return true
}
function partMark(k){
 const svg=glyph('wing');svg.querySelector('path').setAttribute('d',partMarks[k]||glyphs.wing);
 return svg
}
function fieldControl(k,f,b,values,enabled,v,update){
 const row=node('div',null,'fitField'),name=templates[k].parameters?.[f]?.label||fieldNames[f]||f;
 const label=node('label',name);
 const id='fit-'+k+'-'+f;
 label.htmlFor=id;
 const initial=values[f]??b[0];
 const commit=value=>{values[f]=value;update()};
 if(typeof b[0]!=='number'){
    const control=node('div',null,'fitOptions');
    const options=typeof b[0]==='boolean'?[false,true]:b;
    const titles={true:'安装',false:'不装',both:'双侧',left:'左侧',right:'右侧'};
    for(const value of options){
       const btn=action(titles[value],()=>{
          for(const item of control.children)item.setAttribute('aria-pressed',String(item===btn));
          commit(value)
       });
       btn.setAttribute('aria-pressed',String(value===initial));btn.disabled=!enabled;
       control.append(btn)
    }
    control.dataset.field=f;control.setAttribute('role','group');control.setAttribute('aria-label',name);
    row.classList.add('optionField');row.append(node('span',name),control);return row
 }
 const shift=f==='position_x_mm'&&v.vehicle_id!==stockID?1891:0;
 if(shift)label.textContent='前杠纵向偏移';
 const min=b[1]+shift,max=b[2]+shift;
 const unit=templates[k].parameters?.[f]?.unit??(f.endsWith('_mm')?'mm':f.endsWith('_deg')?'°':'片');
 const number=node('input'),slider=node('input');
 number.id=id;number.type='number';number.dataset.field=f;
 number.step=['fins','count'].includes(f)?1:'any';number.required=true;
 slider.type='range';slider.step=unit==='°'?0.1:1;slider.dataset.slider=f;
 slider.setAttribute('aria-label',label.textContent+'滑块');
 const display=n=>String(+(n+shift).toFixed(4));
 for(const input of [number,slider]){
    input.min=min;input.max=max;input.value=display(initial);input.disabled=!enabled;
    input.title=label.textContent+' · '+min+' ～ '+max+' '+unit
 }
 const bounds=node('small',min+' – '+max,'fitLimits');
 bounds.id=id+'-limits';number.setAttribute('aria-describedby',bounds.id);
 function paint(){
    slider.style.setProperty('--pos',((slider.valueAsNumber-min)/(max-min)*100)+'%');
    slider.setAttribute('aria-valuetext',number.value+' '+unit)
 }
 number.oninput=()=>{
    const ok=number.checkValidity();
    row.classList.toggle('invalid',!ok);
    number.setAttribute('aria-invalid',String(!ok));
    if(ok){
       slider.value=number.value;paint();commit(+(number.valueAsNumber-shift).toFixed(4))
    }else update()
 };
 slider.oninput=()=>{number.value=slider.value;number.oninput()};
 number.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();if(number.checkValidity())number.blur()}};
 paint();
 label.append(node('span',' '+unit,'fitUnit'));
 const entry=add(node('div',null,'fitEntry'),number);
 const top=add(node('div',null,'fieldTop'),label,bounds,entry);
 row.append(top,slider);
 return row
}
const zoneNames=['车头','车侧','底盘','车尾','待定位'];
function partZone(key,p={}){
 const kind=garageUI.base(key);
 if(kind==='front_canard')return '车头';
 if(kind==='rear_wing')return '车尾';
 if(kind==='rear_diffuser')return '底盘';
 return ({front:'车头',rear:'车尾',deck:'车尾',left:'车侧',right:'车侧',roof:'车侧',floor:'底盘'})[p.mount_zone]||'待定位'
}
function revealPart(k){
 const v=vehicleOf(active);if(!v||!validConfiguration())return;
 editingParts.set(v.vehicle_id,k);
 const m=garageUI.state(v);m.closed?.delete(k);m.folds?.delete(partZone(k,draft[k]));
 renderParts();
 q('#parts .editing')?.scrollIntoView({block:'nearest'});
 if(liveEdit)focusPart.click()
}
function editConfiguration(v){
 const root=$('parts'),prior=root.querySelector('.zoneBody')?.scrollTop||0,vid=v.vehicle_id,m=garageUI.state(v);
 m.closed??=new Set();m.folds??=new Set();root.className='pane assemblyEditor';
 const keys=[...Object.keys(templates),...Object.keys(draft).filter(k=>k.includes('__'))];
 const included=k=>k in draft&&!disabledParts.has(k);
 const activeKeys=keys.filter(included);
 const selected=keys.includes(editingParts.get(vid))?editingParts.get(vid):activeKeys[0]||keys[0];
 editingParts.set(vid,selected);
 const header=garageUI.toolbar(v);
 const stl=action('＋ 自定义 STL',()=>stlUI.library(v,'custom_stl'));stl.id='stlOpen';
 const move=action('迁移与检查',()=>transferDialog(v));move.id='fitTransfer';
 const status=node('span',null,'draftState');status.role='status';
 const list=node('div',null,'zoneStack'),footer=node('div',null,'kitFooter');
 const refMenu=node('select');refMenu.id='fitRef';refMenu.ariaLabel='装配对比参照';
 if(!v.baseline_id){option(refMenu,'','原车基线 · 待计算');refMenu.disabled=true}
 const choices=[...v.runs].sort((x,y)=>Number(y.run_id===v.baseline_id)-Number(x.run_id===v.baseline_id));
 for(const r of choices)option(refMenu,r.run_id,r.run_id===v.baseline_id?'原车基线':r.name.replace(v.name+' · ','')+' / '+r.run_id.slice(-4));
 const planned=plannedReference.get(vid)||ref;
 refMenu.value=choices.some(r=>r.run_id===planned)?planned:(v.baseline_id||'');
 refMenu.onchange=()=>{plannedReference.set(vid,refMenu.value);workSession.schedule()};
 function control(label,id,fn){const b=action(label,fn);b.id=id;return b}
 const preview=control('校验装配','fitPreview',()=>manualFit('preview'));
 const sweep=control('多车速','fitSweep',()=>speedUI.fromDraft());
 const calc=control('计算并对比','fitRun',desk.preflight);
 const mesh=control('仅建网','fitMesh',()=>desk.confirmHere('仅建网','确认按当前组合生成网格？',()=>manual('mesh')));
 const restore=action('还原修改',()=>{garageUI.checkpoint(v);draft=structuredClone(visibleParts());disabledParts.clear();renderParts()});
 function update(){
   const invalid=q('#parts .invalid input[type=number]'),changed=signature(draft,disabledParts)!==signature(visibleParts());
   status.textContent=invalid?'请修正数值 · '+invalid.min+' 至 '+invalid.max:changed?'草稿 · 待计算':result?'已载入历史结果':'几何预览';
   status.classList.toggle('changed',changed||!!invalid);restore.hidden=!changed&&!invalid;
   preview.disabled=mesh.disabled=saving||!!invalid||!activeKeys.length||!v.baseline_id;
   sweep.disabled=calc.disabled=saving||!!invalid;
   if(!invalid)syncDraft(v,changed,activeKeys);
   desk.partNote(v,activeKeys,changed,invalid);
   desk.update();workSession.schedule()
 }
 function toggle(k){
    if(!validConfiguration())return;
    if(garageUI.custom(k)&&!draft[k])return stlUI.library(v,k);
    garageUI.checkpoint(v);
    if(included(k))disabledParts.add(k);
    else{draft[k]??=partDefaults(k);disabledParts.delete(k);m.closed.delete(k)}
    editingParts.set(vid,k);renderParts()
 }
 for(const zone of zoneNames){
    const items=keys.filter(k=>partZone(k,draft[k])===zone);
    // Imports without an assigned position use this section only after they exist.
    if(zone==='待定位'&&!items.some(k=>k in draft))continue;
    const group=node('details',null,'partGroup');group.dataset.zone=zone;
    const count=items.filter(included).length;
    group.open=!m.folds.has(zone)&&(count>0||m.expanded?.has(zone)||!activeKeys.length&&zone==='车头');
    group.ontoggle=()=>{
       if(!group.isConnected)return;
       if(group.open){m.folds.delete(zone);(m.expanded??=new Set()).add(zone)}
       else{m.folds.add(zone);m.expanded?.delete(zone)}
    };
    group.append(add(node('summary'),node('b',zone),node('small',count?String(count):'')));
    if(!items.length)group.append(action('导入自定义件',()=>stlUI.library(v,'custom_stl')));
    for(const k of items){
       const on=included(k),exists=k in draft,locked=exists&&m.locked.has(k),label=garageUI.label(v,k);
       const div=node('div',null,'zoneItem'+(k===selected?' editing':'')+(exists?' partRow':''));
       div.dataset.part=k;
       const check=action(on?'✓':'',()=>toggle(k),'zoneCheck');check.dataset.add=k;check.role='checkbox';check.ariaChecked=String(on);check.ariaLabel='启用'+label;check.disabled=!!locked;
       const pick=action(label,()=>{
         if(!validConfiguration())return;
         if(!exists)return toggle(k);
         if(k===selected&&!m.closed.has(k))m.closed.add(k);else m.closed.delete(k);
         editingParts.set(vid,k);renderParts();
         if(liveEdit&&!m.closed.has(k))focusPart.click()
       },'zoneName');
       pick.dataset.edit=k;pick.title=label;pick.ariaExpanded=String(exists&&!m.closed.has(k));
       const side=({both:'左右',left:'左侧',right:'右侧'})[draft[k]?.side];
       if(side)pick.append(node('span',' · '+side));
       const title=add(node('div',null,'zoneTitle'),check,pick);
       if(exists){
          const manage=action(locked?'已锁定':'···',()=>{editingParts.set(vid,k);return garageUI.manage(v,k)});
          manage.ariaLabel='管理 '+label;if(k===selected)manage.id='instanceManage';title.append(manage)
       }
       div.append(title);group.append(div);
       if(!exists||m.closed.has(k))continue;
       const fields=node('div',null,'zoneFields'),values=draft[k];
       for(const event of ['pointerdown','focusin'])fields.addEventListener(event,e=>{
         if(!e.target.closest('input,select,button'))return;
         editingParts.set(vid,k);
         for(const el of all('#parts .zoneItem'))el.classList.toggle('editing',el===div);
         garageUI.checkpoint(v)
       },true);
       if(garageUI.custom(k)&&on)fields.append(stlUI.controls(values,()=>{update();if(partZone(k,values)!==zone)renderParts()}));
       const advanced=add(node('details',null,'partFine'),node('summary',zone==='车头'?'安装与间隙':garageUI.base(k)==='rear_wing'?'支架与端板':'安装与细节'));
       for(const [field,bounds] of Object.entries(templates[k].fields)){
          if(garageUI.custom(k)&&typeof bounds[0]!=='number')continue;
          const secondary=['x_offset_mm','x_mm','dx_mm','longitudinal_mm','count','count_per_side','side','mount_side','endplates','mounts','supports','plates','post_count','z_mm'].includes(field)
            ||(fields.children.length>=(zone==='车头'?3:4)&&!garageUI.custom(k));
          (secondary?advanced:fields).append(fieldControl(k,field,bounds,values,on,v,update))
       }
       const reset=action('重置',()=>{
          garageUI.checkpoint(v);
          if(garageUI.custom(k)){for(const [f,b] of Object.entries(templates[k].fields))if(typeof b[0]==='number')values[f]=b[0]}
          else draft[k]=partDefaults(k);
          renderParts()
       });
       const remove=action('移除',()=>desk.confirmHere('移除零件',label+' 将从草稿中移除，可撤销。',()=>{garageUI.checkpoint(v);m.locked.delete(k);delete m.labels[k];delete draft[k];disabledParts.delete(k);renderParts()}));
       fields.append(advanced);
       advanced.append(add(node('div',null,'zoneOps'),node('small',!on?'已停用':locked?'已锁定':'已启用'),reset,remove));
       if(locked)for(const e of fields.querySelectorAll('button,select,input'))e.disabled=true;
       div.append(fields)
    }
    list.append(group)
 }
 const buttons=add(node('div',null,'zoneButtons'),restore,preview,move,sweep,calc);
 if(vid===stockID)buttons.append(mesh);
 if(!Object.keys(draft).length&&savedParts.has(vid))buttons.append(action('恢复上次组合',showFitted));
 footer.append(Object.assign(node('output'),{id:'rapidSummary',hidden:true}),add(node('label','参照方案'),refMenu),status,buttons);
 footer.querySelector('.zoneButtons').append(header.querySelector('#deviceOpen'));
 list.prepend(roadLab.mount(v),gpuPanel.fit(v));
 const scroll=add(node('div',null,'zoneBody'),list,footer);
 root.replaceChildren(add(node('div',null,'zoneTop'),header),scroll);
 $('partTools').replaceChildren(stl);
 scroll.scrollTop=prior;
 if(saving)for(const e of root.querySelectorAll('button,select,input'))e.disabled=true;
 update()
}
// Pending baseline dependencies are owned by the server, including after a refresh.
const stockPlans=new Map();
function resumeStockPlans(){
 stockPlans.clear();
 for(const j of jobs)if(j.followup?.state==='waiting')stockPlans.set(j.vehicle_id,j.followup);
}
async function manualFit(kind){
 if(saving||!validConfiguration())return;
 const v=vehicleOf(active),vid=v.vehicle_id;
 const reference=tab==='parts'&&$('fitRef')?$('fitRef').value:v.baseline_id;
 const parts=structuredClone(draft),disabled=[...disabledParts];
 const preview=kind==='preview';
 if(stockPlans.has(vid)){selectTab('jobs');return}
 if(!preview&&v.baseline_id&&computeUI.useStudy()){
   storeDraft();return speedUI.single(v,parts,disabled,reference);
 }
 if(!v.baseline_id&&!hasParts())return submitCar(v);
 storeDraft();saving=true;partsHeader(v);renderParts();
 txt('topState','正在核验装配…');
 try{
    if(!v.baseline_id){
      if(preview)return;
      await tool('vehicle_solve',{vehicle_id:vid,idempotency_key:crypto.randomUUID(),followup:{parts,disabled}});
      selectTab('jobs');await refresh();return;
    }
    const d=await tool('configuration_apply',{vehicle_id:vid,parts,disabled,reference,preview,idempotency_key:crypto.randomUUID()});
    await refresh();
    if(vehicleOf(active)?.vehicle_id!==vid)return;
    await openFittedResult(d,v,reference,parts,disabled,preview);
 }finally{
   saving=false;drawFleet();if(tab==='parts')renderParts();
   const j=jobs.find(j=>!end(j));txt('topState',j?jobLabel(j):'工程试算')
 }
}
async function openFittedResult(d,v,reference,parts,disabled,preview){
  ref=d.compare_to||reference;
  plannedReference.delete(v.vehicle_id);
  if(!d.revision_id){
     await caseSelect(d.run_id);
     draft=parts;disabledParts=new Set(disabled);
     if(!comparison)modal('原车载荷',node('p',d.conclusion),node('p','已复用本车完成的基线。','minor'));
     return
  }
  if(d.stage==='completed'){
     current=await tool('design_get',{revision_id:d.revision_id});
     draft=structuredClone(current.parts);disabledParts=new Set(current.disabled);
     mode='cp';await display(d.run_id,false);await startChat(d.run_id,d.revision_id);selectTab('loads');
     if(!comparison)modal('计算结论',node('p',d.conclusion||'当前选择与参照相同，载荷差为零。'));
  }else{
     current=await tool('design_get',{revision_id:d.revision_id});
     draft=structuredClone(current.parts);disabledParts=new Set(current.disabled);
     split=false;await display(d.assembly_id);await startChat(v.baseline_id,d.revision_id);
     selectTab(preview?'parts':'jobs')
  }
}
function conclusion(){
 const el=$('conclusion');
 el.hidden=!comparison;
 if(!comparison)return;
 const c=comparison;
 el.textContent='查看结论 ↗';
 el.title=c.explanation;
 el.onclick=()=>modal('计算结论',node('p',c.candidate_name+' 相对 '+c.reference_name,'minor'),
    node('p',c.explanation),
    node('p','108 km/h　·　0° 偏航　·　第 901–1000 步均值','minor'),
    ...Object.entries(labels).map(([k,t])=>add(node('div',null,'pair'),node('span',t),node('b',fmt(c.A[k],k.length===2?4:2)+' → '+fmt(c.B[k],k.length===2?4:2)+(k.length===2?'':' N')))),
    link('查看完整对比报告 ↗','/comparison/'+c.comparison_id+'/report.html'))
}

function showCalibration(v){
 const g=v.geometry,m=g.actual_m||{},wrap=node('section',null,'fitCalibration');
 const mm=x=>x==null?'—':fmt(x*1000,1);
 const row=(t,x)=>wrap.append(add(node('div',null,'pair'),node('span',t),node('b',x)));
 wrap.append(node('p',v.name+' · 车身 '+(g.stl_sha256?.body||'').slice(0,12),'minor'));
 row('车长 × 车宽 × 车高 mm',[m.length,m.width,m.height].map(mm).join(' × '));
 row('轴距 / 底盘间隙 mm',mm(g.wheelbase_m)+' / '+mm(m.clearance));
 for(const [axle,label] of [['fl','前轴'],['rl','后轴']]){
   const wheel=g.wheels?.[axle];if(!wheel)continue;
   row(label+' 外径 / 胎宽 / 轮距 mm',[wheel.radius_m*2,wheel.width_m,Math.abs(wheel.center_m[1])*2].map(mm).join(' / '))
 }
 row('参考面积',fmt(g.area_m2,5)+' m²');
 if(v.spec.front)row('车头 / 向上',v.spec.front+' / '+v.spec.up);
 if(g.calibration){
   const c=g.calibration;
   const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
   svg.setAttribute('viewBox','-3100 -1950 6200 2150');
   const trace=(points,color)=>{
     const line=document.createElementNS(svg.namespaceURI,'polyline');
     line.setAttribute('fill','none');line.setAttribute('stroke',color);line.setAttribute('stroke-width',18);
     line.setAttribute('points',points.map(([x,z])=>[x,-z].join(',')).join(' '));svg.append(line)
   };
   trace([[-3100,0],[3100,0]],'#adb8be');
   for(const [points,color] of [[c.original,'#ba5c23'],[c.sealed,'#126589']]){
      for(const idx of [1,2])trace(points.map(r=>[r[0],r[idx]]),color)
   }
   wrap.append(svg,node('p','橙线为对齐后的源模型（含轮胎），蓝线为封闭车壳侧投影。已移除 '+c.discarded_components+' 个独立壳体。','minor'))
 }else wrap.append(node('p','历史模型保留原有几何，未记录处理前的轮廓。','minor'));
 const car=fleet.find(x=>x.vehicle_id===v.vehicle_id);
 if(car&&v.vehicle_id!==stockID)wrap.append(action(car.baseline_id?'重新计算原车':'计算原车',()=>submitCar(car)));
 wrap.append(garageUI.profile(v));modal('车型校准记录',wrap)
}

async function transferDialog(v){
 if(!validConfiguration())return;
 const wrap=node('div',null,'fitTransferDialog'),src=node('select'),dst=node('select');
 src.ariaLabel='来源装配';dst.ariaLabel='目标车型';
 const captured=structuredClone(draft),off=[...disabledParts];
 if(hasParts())option(src,'draft',v.name+' · 当前草稿');
 for(const car of fleet)option(dst,car.vehicle_id,car.name);
 dst.value=v.vehicle_id;
 const status=node('p','读取已发布的改装方案…','minor'),checks=node('div');
 const applyDraft=action('载入目标车草稿',async()=>{
    if(!validated||!validated.valid||validated.vehicle_id!==dst.value)return;
    const result=validated;
    $('modal').close();
    if(vehicleOf(active).vehicle_id!==result.vehicle_id)await pickCar(result.vehicle_id);
    if(vehicleOf(active).vehicle_id!==result.vehicle_id)return;
    draft=structuredClone(result.parts);disabledParts=new Set(result.disabled);
    editingParts.set(result.vehicle_id,Object.keys(draft).find(k=>!disabledParts.has(k)));
    plannedReference.set(result.vehicle_id,vehicleOf(active).baseline_id||'');
    selectTab('parts');storeDraft()
 },'black');
 let validated=null;
 const inspect=action('检查安装位置',async()=>{
   if(!src.value)return;
   clear();inspect.disabled=src.disabled=dst.disabled=true;
   status.textContent='正在目标车上重新定位并检查实体、离地和轮胎间隙…';
   try{
      const args=src.value==='draft'?{parts:captured,disabled:off}:{source_run:src.value};
      const d=await tool('assembly_transfer',{vehicle_id:dst.value,...args});
      if(!wrap.isConnected)return;
      validated=d;
      if(!d.valid){status.className='warn';status.textContent=d.error;return}
      status.textContent='几何检查通过。载入后只更新草稿，原车和历史结果保留。';
      for(const [kind,c] of Object.entries(d.checks)){
        const p=templates[kind],m=d.mounts[kind];
        const x=m.quarter_chord_m?.[0]??m.test_points?.[0]?.[0]??m.ramp_x?.[0]??m.origin_m?.[0];
        checks.append(node('b',p.name+' · '+p.zone),
          node('p','安装 X '+fmt(x*1000,1)+' mm　离地 '+fmt(c.ground_clearance_m*1000,1)+' mm　轮胎间隙下界 '+fmt(Math.min(...Object.values(c.wheel_aabb_lower_bound_m))*1000,1)+' mm','minor'))
      }
      applyDraft.disabled=false
   }catch(e){status.textContent=e.message;status.className='warn'}finally{inspect.disabled=src.disabled=dst.disabled=false}
 });
 function clear(){validated=null;applyDraft.disabled=true;checks.replaceChildren();status.className='minor';status.textContent='保留尺寸与角度，按目标车重新定位。仅检查几何，不会提交仿真。'}
 src.onchange=dst.onchange=clear;
 wrap.append(node('b','来源装配'),src,node('b','目标车型'),dst,status,checks,add(node('div',null,'flFlex'),inspect,applyDraft));
 modal('方案迁移与安装检查',wrap);inspect.disabled=applyDraft.disabled=true;
 const list=await tool('case_list');
 for(const row of list.items.filter(r=>r.assembly_id))option(src,row.run_id,row.name+' · '+row.speed_kmh+' km/h · '+row.run_id.slice(-6));
 clear();
 if(!src.value){status.textContent='请先在装配区选择零件。';return}
 inspect.disabled=false
}
