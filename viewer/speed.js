'use strict';
// Keep the current draft separate from a frozen study and the result currently inspected.
const speedUI=(()=>{
 let canControl=false,deltaMode=false,available=false,live=null,reading=null,readNo=0,followingLog=true,focusLog='',ping=0;
 let batch=null,scene=null,savedScene=null,epoch=0,pending='',preview=0,busy=false,forceNew=false;
 const terminal=['failed','interrupted','cancelled'];
 const selected=()=>vehicleOf(active);
 const liveJob=()=>jobs.find(x=>!end(x)&&x.stage!=='queued')||jobs.find(x=>!end(x)&&!x.speed_paused);
 function install(h){
   window.addEventListener('xa-compute-change',()=>{if(tab==='speeds'&&!batch)$('sweepSpeeds')?.oninput?.()});
   canControl=h.capabilities?.includes('study_control');
   available=modern&&!!h.capabilities?.includes('study_submit');
   q('[data-tab=speeds]').hidden=!available;
   pending=new URLSearchParams(location.search).get('study')||'';
   if(!h.capabilities?.includes('job_progress'))return;
   setInterval(()=>{if(document.hidden)return;
     if(reading&&!$('logSlot').hidden)readLog().catch(()=>{});
     if(liveJob())poll().catch(()=>{});
     if(tab==='speeds'&&batch&&batch.points.some(p=>!end(p)))reload().catch(()=>{});
   },2800)
 }
 function bar(now,total,cls=''){
    const track=node('div',null,'jobTrack '+cls),meter=node('i');
    meter.style.width=100*Math.min(1,Math.max(0,now/(total||1)))+'%';
    track.setAttribute('role','progressbar');track.setAttribute('aria-valuenow',now);
    track.setAttribute('aria-valuemin','0');track.setAttribute('aria-valuemax',total);
    return add(track,meter)
 }
 function phrase(p){
    if(!p)return '';
    const count=p.stage==='solving'?p.step+'/'+(p.steps||1000):p.index+'/'+p.total;
    return p.label+' '+count
 }
 function mark(j){
   const p=live?.job_id===j.job_id&&live.stage===j.stage?live:null;
   const b=action(p?phrase(p):j.speed_paused&&j.stage==='queued'?'已暂停':jobLabel(j),()=>logs(j),'jobPhase');
   if(j.stage==='solving')b.append(bar(p?.step??j.step,j.total_steps||1000));
   else if(!end(j))b.append(bar(p?Math.max(0,p.index-1):0,p?.total||1));
   b.title='点击查看阶段与日志';return b
 }
 function status(){
    const job=liveJob(),button=q('.checkRun'),p=job&&live?.job_id===job.job_id&&live.stage===job.stage?live:null;
    desk.statusUpdate(job,null,p);
    const title=job?(job.name||job.job_id)+' · 点击查看日志':scene?'当前速度点的质量检查':'试算检查';
    button.title=title;button.setAttribute('aria-label',title);button.classList.toggle('running',!!job);
    const text=job?p?phrase(p):jobLabel(job):!storageOK?'原件服务不可用':'工程试算';
    txt('topState',text);$('topState').dataset.compact=job?.stage==='solving'?job.step+'/'+(job.total_steps||1000):p?p.index+'/'+p.total:text;
    if(job)button.disabled=false;
    const n=job?.stage==='solving'?(p?.step??job.step)/(job.total_steps||1000):p?Math.max(0,p.index-1)/p.total:0;
    button.style.setProperty('--done',n*100+'%');
    const t=q('[data-tab=jobs]');
    t.style.setProperty('--done',n*100+'%');t.classList.toggle('running',!!job);
    t.title=job?text:'计算任务';
    if(job&&!p)poll().catch(()=>{});
    if(!job&&liveEdit)button.disabled=true
 }
 async function poll(){
    const j=liveJob();if(!j||Date.now()-ping<1300)return;ping=Date.now();
    const progress=await tool('job_progress',{job_id:j.job_id});
    if(j.job_id!==liveJob()?.job_id)return;
    live=progress;status();
    for(const box of all('.jobMessage[data-job="'+j.job_id+'"]')){const label=box.querySelector('.jobHeading span');if(label)label.textContent=phrase(progress);const strip=box.querySelector('.progress');if(strip){strip.classList.remove('pending');strip.firstChild.style.width=100*(j.stage==='solving'?progress.step/(progress.steps||1000):Math.max(0,progress.index-1)/progress.total)+'%'}}const b=$('jobs').querySelector('[data-job="'+j.job_id+'"] .jobPhase');
    if(b)b.replaceWith(mark(j))
 }
 function change(j){
    let i=jobs.findIndex(x=>x.job_id===j.job_id);
    if(i<0)jobs.unshift(j);else jobs[i]=j;
    status();
    if(tab==='jobs')tasks();
    if(tab==='speeds'&&batch?.points.some(p=>p.job_id===j.job_id)){
       const point=batch.points.find(p=>p.job_id===j.job_id);
       if(point.detached)return;
       if(end(j))reload().catch(showError);
       else{point.stage=j.stage;point.step=j.step;updateCount()}
    }
 }
 function tasks(){

   const root=centerUI.mount($('jobs'));
   root.replaceChildren();
   for(const [vid,plan] of stockPlans){
     const name=fleet.find(v=>v.vehicle_id===vid)?.name||vid;
     root.append(node('p',name+(plan.submitting?' 正在提交改装方案…':' 正在计算原车，完成后将自动提交改装方案。计划已保存，可关闭页面。'),'minor'))
   }
   if(!jobs.length)root.append(node('p','暂无计算任务。','minor'));
   const rank=j=>end(j)?2:j.stage==='queued'?1:0;
   const shown=centerUI.entries([...jobs].sort((a,b)=>rank(a)-rank(b)||(rank(a)===1?a.created-b.created:0)));
   if(jobs.length&&!shown.length)root.append(node('p','没有匹配的任务','minor'));
   for(const j of shown){
     const line=add(node('div',null,'listline'),mark(j),node('span',j.name||(j.cached?'已归档':j.mode==='mesh'?'仅建网':'整车试算'),'jobName'),node('span',j.run_id||j.job_id,'mono minor'),node('div',null,'space'));
     line.dataset.job=j.job_id;
     if(j.device_key){if(j.stage==='completed')line.append(action('试验结果',()=>devices.report(j.job_id)))}
     else if(j.speed_key)line.append(action('曲线',()=>openStudy(j)));
     else if(j.stage==='completed')line.append(action('查看',async()=>{ref=j.compare_to||j.baseline||(modern?stockTag(j.run_id):BASE);await caseSelect(j.run_id)}));
     if(j.assembly_id&&!end(j)&&j.revision_id)line.append(action('预览装配',async()=>{ref=j.compare_to||BASE;await selectRevision(j.revision_id,true);await startChat(j.baseline||BASE,j.revision_id);selectTab('parts')}));
     if(j.stage==='mesh_ready')line.append(action('查看网格',async()=>{current=await tool('design_get',{revision_id:j.revision_id});draft=structuredClone(current.parts);disabledParts=new Set(current.disabled);await startChat(BASE,j.revision_id);await display(j.job_id);selectTab('parts')}));
     line.append(action('日志',()=>logs(j)));
     if(!end(j))line.append(action(j.cancel?'取消中':'取消',async()=>{await tool('job_cancel',{job_id:j.job_id});await refresh()}));
     if(terminal.includes(j.stage))line.append(action('重试',()=>retry(j.job_id)));
     root.append(line);centerUI.details(line,j);if(j.followup?.error)root.append(node('p','后续装配 · '+j.followup.error,'warn jobError'));if(j.error)root.append(node('p',j.error,'warn jobError'))
   }
 }
 async function retry(job_id){
    await tool('job_retry',{job_id,idempotency_key:crypto.randomUUID()});await refresh();
    if(batch&&tab==='speeds')await reload()
 }
 async function openLog(j,stage=''){
   reading=j.job_id;focusLog=stage;followingLog=true;
   const m=node('select');m.id='logSelect';m.setAttribute('aria-label','日志文件');
   const pre=node('pre');pre.id='logBody';pre.tabIndex=0;
   const label=node('b',j.name||j.job_id);label.title=j.job_id;
   const play=action('暂停跟随',()=>{followingLog=!followingLog;play.textContent=followingLog?'暂停跟随':'继续跟随';if(followingLog)return readLog(true)});
   const back=action('‹ 任务',()=>{reading=null;selectTab('jobs')});
   const home=action('从头看',()=>{followingLog=false;play.textContent='继续跟随';return readLog(true,0)});
   const next=action('下一段',()=>{followingLog=false;play.textContent='继续跟随';return readLog(true,Number(pre.dataset.offset||0))});next.id='nextLog';
   const header=add(node('div',null,'jobHead'),back,label,m,home,next,play);
   const progress=node('div',null,'jobProgress');progress.id='logProgress';
   desk.showData('logSlot');
   $('logSlot').replaceChildren(add(node('div',null,'jobLog'),header,progress,pre));
   const pause=()=>{followingLog=false;play.textContent='回到最新'};
   pre.addEventListener('wheel',e=>{if(e.deltaY<0)pause()});
   pre.addEventListener('scroll',()=>{if(followingLog&&pre.scrollHeight-pre.scrollTop-pre.clientHeight>6)pause()});
   const error=action('定位错误',()=>{
      const offset=pre.textContent.search(/FOAM FATAL|error\b|traceback|failed|失败|错误/i);
      if(offset<0){error.textContent='本段未找到错误';return}
      pause();const range=document.createRange();range.setStart(pre.firstChild,offset);range.setEnd(pre.firstChild,Math.min(pre.textContent.length,offset+90));
      const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
      pre.scrollTop+=range.getBoundingClientRect().top-pre.getBoundingClientRect().top-24
   });error.id='findError';header.append(error);
   m.onchange=()=>{focusLog=m.value;followingLog=true;play.textContent='暂停跟随';readLog(true).catch(showError)};
   return readLog(true)
 }
 async function readLog(force=false,cursor=-1){
   if(!reading||$('logSlot').hidden||!force&&!followingLog)return;
   const id=++readNo;
   const phase=focusLog.startsWith('phase:')?focusLog.slice(6):'';
   const l=await tool('job_log',{job_id:reading,stage:phase?'':focusLog,cursor});
   if(id!==readNo||!reading||$('logSlot').hidden)return;
   const pre=$('logBody'),menu=$('logSelect'),p=l.progress;
   const targets={checking:['checking'],assembling:['assembling'],meshing:['log.snappyHexMesh','log.blockMesh','mesh','meshing'],clone_mesh:['speed_clone','clone_mesh'],mesh_check:['repair','mesh_check','log.checkMesh'],quality:['log.quality','quality'],solving:['log.simpleFoam','log.potentialFoam','log.decomposePar','solve','solving','speed_run']};
   if(phase){
     focusLog=(targets[phase]||[phase]).find(k=>l.stages.includes(k))||(l.stages.includes('timeline')?'timeline':'');
     if(focusLog)return readLog(true)
   }
   const signature=JSON.stringify(l.stages);
   if(menu.dataset.options!==signature){
     menu.dataset.options=signature;menu.replaceChildren();option(menu,'','自动跟随阶段');
     for(const name of l.stages)option(menu,name,(l.titles?.[name]&&l.titles[name]!==name?l.titles[name]+' · ':'')+name);
     menu.value=focusLog
   }
   const line=$('logProgress');line.replaceChildren();
   if(p){
     const detail=[p.hint,p.cells?p.cells.toLocaleString()+' 单元':'',p.residual_p?'p 残差 '+p.residual_p:''].filter(Boolean);
     const n=p.elapsed_s,clock=Math.floor(n/60)+'m '+n%60+'s';
     const summary=add(node('div',null,'jobFacts'),node('b',phrase(p)),node('span',detail.join('　')),node('span',clock,'mono'),node('code',l.stage||'等待日志'));
     if(p.stability){
        const st=p.stability,b=action(st.complete?'窗口诊断 · '+st.issues.length+' 提示':st.issues.join(' '),()=>devices.live(st),'tcMore');
        summary.append(b)
     }
     const flow=node('div',null,'jobSteps');
     for(const [i,s] of p.phases.entries()){
        const key=(targets[s.stage]||[s.stage]).find(k=>l.stages.includes(k))||(i<p.index&&l.stages.includes('timeline')?'timeline':'');
        const b=action(s.label,()=>{menu.value=key;menu.onchange()});
        b.disabled=!key;b.className=i+1===p.index?'current':i+1<p.index?'done':'';
        b.title=key||'此阶段没有独立的日志文件';flow.append(b)
     }
     line.append(summary,flow,bar(p.stage==='solving'?p.step:Math.max(0,p.index-Number(!['completed','mesh_ready'].includes(p.stage))),p.stage==='solving'?(p.steps||1000):p.total))
   }
   $('nextLog').disabled=l.cursor>=l.size;pre.dataset.offset=l.cursor;
   $('findError').textContent='定位错误';pre.textContent=l.text||'等待程序输出…';pre.scrollTop=cursor<0?pre.scrollHeight:0
 }
 async function quality(other){
   if(liveJob())return logs(liveJob()).catch(showError);
   if(!scene)return other();
   const m=(await loadResult(scene.ids.at(-1))).summary;
   modal('工况质量',node('p',scene.labels[scene.ids.at(-1)]),node('p',fmt(m.speed_mps,3)+' m/s · '+fmt(m.dynamic_pressure_Pa)+' Pa · '+m.cells.toLocaleString()+' 个单元'),
      node('p','网格检查 '+(m.checkMesh_fv?'通过':'未通过')+'　扩展几何 '+(m.checkMesh_allGeometry?'通过':'有警告')+'　残差 '+(m.residual_pass?'通过':'未达标')),node('p','第 901–1000 步均值，仅供方案筛选。','minor'))
 }

 let requested='',fetching=false,selectedTick=0,selectedIndex=0;
 const names=[['front_down_N','前轴下压力'],['rear_down_N','后轴下压力'],['drag_N','风阻']];
 const keyFor=vid=>'xunaero.speeds.'+vid;
 const byIndex=(i,tick)=>batch?.points.find(p=>p.index===i&&p.kmh10===tick);
 function resetView(restore=true){
   if(!savedScene)return;
   scene=null;
   if(fleetUI.scene()){fleetUI.clear();drawFleet()}
   const prev=savedScene;savedScene=null;
   split=prev.split;$('files').disabled=prev.files;
   q('.right').classList.remove('studyView');
   $('dual').disabled=prev.dual;
   $('flow').disabled=prev.flow;$('lowFlow').disabled=prev.low;
   txt('foot',prev.foot);txt('loadPeek',prev.peek);
   if(restore){setMode(prev.mode);draw()}
 }
 function tabChanged(before,t){
   if(['speeds','fleetLab'].includes(before)&&before!==t){++epoch;resetView()}
   if(before!==t){reading=null;++readNo}
   if(t==='speeds'&&available)init().catch(showError)
 }
 async function openStudy(j){
   if(selected()?.vehicle_id!==j.vehicle_id)await pickCar(j.vehicle_id);
   pending=j.study_id;selectTab('speeds')
 }
 function selectMenu(id,aria){
    const s=node('select');s.id=id;s.setAttribute('aria-label',aria);return s
 }
 function field(id,value,label){
   const input=node('input');input.id=id;input.value=value;input.setAttribute('aria-label',label);return input
 }
 async function init(){
   const vid=selected().vehicle_id,seq=++epoch;
   const next=pending||(!forceNew&&requested);pending='';requested='';
   const start=forceNew;forceNew=false;resetView();batch=null;
   desk.speedView('batch');const root=$('speeds');root.replaceChildren(node('p','正在读取车速工况…','minor'));
   const list=(await tool('study_list',{vehicle_id:vid})).items;
   if(seq!==epoch||tab!=='speeds')return;
   const menu=selectMenu('studyHistory','历史车速批次');option(menu,'','新建计算');
   for(const s of list){
      const v=s.speeds_kmh;
      option(menu,s.study_id,(s.backend&&s.backend!=='cpu'?s.backend.toUpperCase()+' · ':'CPU · ')+s.name+' · '+v[0]+(v.length>1?'–'+v.at(-1):'')+' km/h · '+s.study_id.slice(-4))
   }
   const newButton=action('＋ 新计算',()=>{menu.value='';configure()});newButton.id='newStudy';
   const ctrl=add(node('div',null,'sweepHead'),action('性能工作台',()=>workbench(),'perfOpen'),menu,newButton);
   const extra=node('div',null,'sweepActions');extra.id='sweepActions';
   ctrl.append(extra);
   const board=node('div');board.id='sweepBoard';root.replaceChildren(ctrl,board);root.scrollTop=0;
   menu.onchange=()=>{if(menu.value)showBatch(menu.value).catch(showError);else configure()};
   if(!start&&next&&list.some(s=>s.study_id===next)){menu.value=next;return showBatch(next)}
   if(!start&&list.length){
      const b=await tool('study_get',{study_id:list[0].study_id});
      if(seq!==epoch||tab!=='speeds'||batch||$('sweepBoard').children.length)return;
      if(signature(draft,disabledParts)===signature(b.parts,b.disabled)){menu.value=b.study_id;return showBatch(b.study_id,b)}
   }
   configure()
 }
 function parseSpeeds(raw){
   const values=raw.trim().split(/[,，、\s;；]+/).map(s=>/^\d{1,3}(?:\.\d)?$/.test(s)?Number(s):NaN);
   if(values.some(k=>!(k>=20&&k<=240)))throw Error('请输入 20–240 km/h，最多一位小数，用逗号或空格分隔');
   const sorted=[...new Set(values)].sort((a,b)=>a-b);
   if(sorted.length>60)throw Error('每批最多 60 个不同车速');return sorted
 }
 function configure(){
   ++epoch;resetView();batch=null;requested='';$('newStudy').hidden=true;
   const v=selected(),vid=v.vehicle_id,board=$('sweepBoard'),root=node('div',null,'speedForm');
   board.replaceChildren(root);$('sweepActions').replaceChildren(node('span','零偏航 · 移动地面','minor'));
   const candidate=Object.keys(draft).filter(k=>!disabledParts.has(k)).map(k=>templates[garageUI.base(k)].name).join(' + ')||'原车';
   const c=add(node('div',null,'sweepLine'),node('span','当前方案'),node('b',candidate),action('编辑装配',()=>selectTab('parts')));
   const refSelect=selectMenu('sweepRef','同车型参照');
   option(refSelect,'','原车');
   for(const r of v.runs.filter(r=>r.assembly_id))option(refSelect,r.run_id,r.name.replace(v.name+' · ','')+' / '+r.run_id.slice(-4));
   const refId=plannedReference.get(vid)||'';
   if([...refSelect.options].some(o=>o.value===refId))refSelect.value=refId;
   c.append(node('span','参照','refLabel'),refSelect);
   const speeds=field('sweepSpeeds',localStorage.getItem(keyFor(vid))||'60, 90, 108, 120, 150','车速 km/h');
   const range=node('div',null,'rangeMaker');range.hidden=true;
   const start=field('speedStart',60,'起始车速'),stop=field('speedStop',180,'结束车速'),step=field('speedStep',30,'车速间隔');
   const help=node('span',null,'minor');help.id='sweepEstimate';help.setAttribute('aria-live','polite');
   add(range,'从',start,'至',stop,'每',step,'km/h',action('生成序列',()=>{
     const [a,b,d]=[start,stop,step].map(el=>Number(el.value)*10);
     if(![a,b,d].every(Number.isInteger)||a<200||b>2400||a>b||d<1||Math.floor((b-a)/d)>=60)throw Error('范围为 20–240，间隔至少 0.1，最多 60 点');
     const vals=[];for(let i=a;i<=b;i+=d)vals.push(i/10);
     speeds.value=vals.join(', ');range.hidden=true;series.setAttribute('aria-expanded','false');estimate()
   }));
   const series=action('等间距',()=>{range.hidden=!range.hidden;series.setAttribute('aria-expanded',String(!range.hidden))});
   series.setAttribute('aria-expanded','false');
   const row=add(node('div',null,'sweepLine speedEntry'),node('span','车速 km/h'),series,speeds);
   const submit=action('计算预检',()=>{
     if(submit.disabled||!root.isConnected)return;
     const args=config();
     desk.confirmHere('批次计算预检 · 未提交',[v.name,candidate,'对照 '+refSelect.selectedOptions[0].textContent,
       args.speeds_kmh.join('、')+' km/h','零偏航',computeUI.label(args.backend),help.textContent].join(' · '),launch)
   },'black');submit.id='submitSweep';
   const cmd=add(node('div',null,'sweepCmd'),help,submit);
   const desc=node('div','输入一个车速可单独求解，多个车速用逗号分隔。每个新工况独立求解 1,000 步，网格准备和报告可与其他工况的求解重叠。','minor');
   speeds.placeholder='多个车速用逗号分隔';speeds.title=desc.textContent;
   root.append(c,row,range,add(node('label',null,'studySolver'),'求解器',computeUI.picker()),cmd,add(node('details'),node('summary','输入与求解说明'),desc));
   const config=()=>({backend:computeUI.backend(),vehicle_id:vid,speeds_kmh:parseSpeeds(speeds.value),parts:structuredClone(draft),disabled:[...disabledParts],reference:refSelect.value});
   let timer,approved='',executionId='';
   function estimate(){
     const n=++preview;submit.disabled=true;help.textContent='正在检查可用结果…';help.className='minor';
     rows.replaceChildren(node('p','正在检查工况…'));clearTimeout(timer);
     timer=setTimeout(async()=>{
       try{
         const payload=config(),s=await tool('study_plan',payload);
         if(n!==preview||!root.isConnected)return;
         approved=JSON.stringify(payload);executionId=s.execution_id||'';
         const counts=s.counts;
         help.textContent=s.speeds_kmh.length+' 个车速 · '+s.total+' 个工况　新算 '+counts.new+'　复用 '+counts.cached+'　共用任务 '+counts.shared;
         const routes={new:'待计算',cached:'可复用',shared:'共享任务'};
         const pointMap=new Map(s.points.map(p=>[p.index+'/'+p.kmh10,p]));
         const matrix=s.series.map((item,i)=>{
            const role=i===s.candidate_index&&i===s.reference_index?'A / B':i===s.candidate_index?'B':i===s.reference_index?'A':'基线';
            const label=node('span',role+'　'+item.name);label.title=item.name;
            return [label,...s.speeds_kmh.map(kmh=>{
               const pt=pointMap.get(i+'/'+Math.round(kmh*10));
               const cell=node('span',routes[pt?.origin]||pt?.origin||'—',pt?.origin==='cached'?'readoutGood':'');
               cell.title=pt?.run_id||pt?.job_id||'';return cell
            })]
         });
         rows.replaceChildren(desk.readout(['方案 / km/h',...s.speeds_kmh],matrix,'工况预检 · 未提交',
           [['计划工况',s.total],['待计算',counts.new],['可复用',counts.cached],['共享任务',counts.shared]]));
         if(payload.backend==='auto'&&s.backend)help.textContent+=' · 智能选用 '+computeUI.label(s.backend);
         if(s.execution_text)help.textContent+=' · '+s.execution_text;
         if(s.series.length===3)help.textContent+='（含原车）';
         submit.textContent=counts.new?'计算预检':'复用预检';submit.disabled=busy
       }catch(err){if(n===preview){help.className='warn';help.textContent=rows.textContent=err.message}}
     },180)
   }
   async function launch(){
     const args=config();if(approved!==JSON.stringify(args)||busy)return estimate();
     busy=true;submit.disabled=true;submit.textContent='提交中…';
     try{
       const study=await tool('study_submit',{...args,execution_id:executionId,idempotency_key:crypto.randomUUID()});
       localStorage.setItem(keyFor(vid),study.speeds_kmh.join(', '));await refresh();
       if(root.isConnected&&tab==='speeds'){pending=study.study_id;await init()}
     }finally{busy=false;if(root.isConnected)estimate()}
   }
   const rows=node('div',null,'plannedRows');
   desk.speedView('new',[root],rows);
   speeds.oninput=refSelect.onchange=estimate;root.addEventListener('change',estimate);estimate()
 }
 async function showBatch(id,data){
    const n=++epoch;resetView();batch=null;
    const b=data||await tool('study_get',{study_id:id});
    if(n!==epoch||tab!=='speeds'||b.vehicle_id!==selected().vehicle_id)return;
    desk.speedView('batch');requested=id;batch=b;deltaMode=false;$('newStudy').hidden=false;selectedTick=0;selectedIndex=b.candidate_index;
    const details=action('工况表',()=>{const table=$('sweepTable');table.hidden=!table.hidden;details.textContent=table.hidden?'工况表':'收起表格';if(!table.hidden)$('speeds').scrollTop=table.offsetTop});
    const csv=action('导出 CSV',download);csv.id='studyCSV';
    const count=node('b');count.id='studyCount';
    const tools=node('span',null,'batchControls');tools.id='batchControls';
    const delta=action('差值 Δ',()=>{deltaMode=!deltaMode;delta.classList.toggle('active',deltaMode);delta.textContent=deltaMode?'显示 A/B':'差值 Δ';paint()});
    delta.id='deltaPlots';delta.hidden=b.candidate_index===b.reference_index;
    $('sweepActions').replaceChildren(count,tools,delta,details,csv,action('报告',exportReport));
    const board=$('sweepBoard'),strip=node('div',null,'sweepKey');
    strip.id='sweepKey';
    const plots=node('div',null,'sweepPlots');plots.id='sweepPlots';
    const table=node('div');table.id='sweepTable';table.hidden=true;
    const inspect=node('div');inspect.id='pointReadout';
    const warning=node('div',null,'minor');warning.id='speedNote';
    board.replaceChildren(strip,plots,inspect,warning,table);
    paint();
    const ready=visibleIndices().flatMap(i=>b.points.filter(p=>p.index===i&&p.values)).at(-1);
    if(ready)await inspectPoint(ready)
 }
 async function operate(action,job_id=''){
    if(!canControl)throw Error('请刷新工作台后操作');
    const id=batch.study_id;
    const run=async()=>{
       await tool('study_control',{study_id:id,action,job_id,idempotency_key:crypto.randomUUID()});
       if($('modal').open)$('modal').close();
       if(batch?.study_id===id){const b=await tool('study_get',{study_id:id});if(batch?.study_id===id&&tab==='speeds'){batch=b;paint()}}
       await refresh()
    };
    if(action==='cancel'&&!job_id)return modal('取消本批未完成的工况',node('p','已完成结果将保留。其他批次仍需要的任务会继续运行。'),action('确认取消',run,'black'));
    return run()
 }
 async function reload(){
    if(fetching||!batch)return;
    const n=epoch;fetching=true;
    try{
       const b=await tool('study_get',{study_id:batch.study_id});
       if(n!==epoch||tab!=='speeds')return;
       const changed=batch.paused!==b.paused||batch.points.some((p,i)=>p.stage!==b.points[i].stage||!!p.values!==!!b.points[i].values||p.job_id!==b.points[i].job_id);
       batch=b;
       if(changed){paint();if(!selectedTick){
         const p=b.points.find(p=>p.values&&p.index===b.candidate_index)||b.points.find(p=>p.values);
         if(p)await inspectPoint(p)
       }}else updateCount()
    }finally{fetching=false}
 }
 const visibleIndices=()=>[...new Set([batch.reference_index,batch.candidate_index])];
 function updateCount(){
    if(!batch||!$('studyCount'))return;
    const current=batch.points.find(p=>!end(p)&&p.stage!=='queued')||batch.points.find(p=>!end(p));
    const n=batch.points.filter(p=>p.values).length,failed=batch.points.filter(p=>terminal.includes(p.stage)).length;
    txt('studyCount',n+'/'+batch.total+' 已完成'+(failed?' · '+failed+' 异常':''));
    const tools=$('batchControls');
    if(tools&&canControl){
      const mode=[!!current,!!failed,!!batch.paused].join();
      if(tools.dataset.mode!==mode){
        tools.dataset.mode=mode;tools.replaceChildren();
        if(current)tools.append(action(batch.paused?'继续派发':'暂停派发',()=>operate(batch.paused?'resume':'pause')),action('取消批次',()=>operate('cancel')));
        if(failed)tools.append(action('补算异常',()=>operate('retry')))
      }
    }
    const s=$('sweepKey');s.replaceChildren();
    for(const [k,i] of visibleIndices().entries()){
       const b=node('b',(visibleIndices().length>1?(k?'B  ':'A  '):'')+batch.series[i].name,'series'+k);
       b.title=JSON.stringify(batch.series[i].parts,null,2);s.append(b)
    }
    s.append(node('span',deltaMode?'Δ B − A · N / km/h':'N  /  km/h','mono minor'));
    if(current&&current.paused)s.append(node('span','已暂停派发','warn'));
    else if(current)s.append(action(current.kmh10/10+' km/h · '+jobLabel(current)+'  ›',()=>pointLog(current),'watchPoint'));
    else if(failed)s.append(action('查看异常',()=>{$('sweepTable').hidden=false;$('speeds').scrollTop=$('sweepTable').offsetTop},'watchPoint'));
    else s.append(node('span','末 100 步均值','minor'));
    for(const p of batch.points){
       const el=$('pt-'+p.index+'-'+p.kmh10);
       if(el)el.textContent=p.paused?'暂停':jobLabel(p)
    }
 }
 async function pointLog(p){
    if(!p.job_id)return;
    const j=jobs.find(j=>j.job_id===p.job_id)||await tool('job_get',{job_id:p.job_id});
    return logs(j)
 }

 function plot(key,title){
   const box=node('div',null,'speedGraph');
   const head=add(node('div'),node('b',title),node('span','N','minor mono'));
   const svg=(k,attrs={},s)=>{
     const e=document.createElementNS('http://www.w3.org/2000/svg',k);
     for(const [a,v] of Object.entries(attrs))e.setAttribute(a,v);
     if(s!==undefined)e.textContent=s;return e
   };
   const g=svg('svg',{viewBox:'0 0 308 122',role:'group','aria-label':title+'与车速'});
   box.append(head,g);
   const speeds=batch.speeds_kmh.map(s=>Math.round(s*10)),inds=visibleIndices();
   if(deltaMode)inds.shift();
   const valueAt=p=>deltaMode?batch.pairs?.find(x=>Math.round(x.speed_kmh*10)===p.kmh10)?.delta?.[key]:p.values?.[key];
   const ys=batch.points.filter(p=>inds.includes(p.index)).map(valueAt).filter(Number.isFinite);
   if(!ys.length){g.append(svg('text',{x:154,y:60,'text-anchor':'middle'},'等待首个工况完成'));return box}
   const ymax=Math.max(...ys),ymin=Math.min(...ys);
   const spread=Math.max(ymax-ymin,Math.abs(ymax)*.06,2);
   const lo=ymin-spread*.18,hi=ymax+spread*.18;
   const x=t=>speeds.length===1?170:49+240*(t-speeds[0])/(speeds.at(-1)-speeds[0]);
   const y=v=>11+84*(hi-v)/(hi-lo);
   for(let i=0;i<=3;i++){
      const value=lo+i*(hi-lo)/3,py=y(value);
      g.append(svg('line',{x1:45,x2:294,y1:py,y2:py,class:'grid'}),svg('text',{x:39,y:py+3,'text-anchor':'end'},fmt(value,spread<10?1:0)))
   }
   if(lo<0&&hi>0)g.append(svg('line',{x1:45,x2:294,y1:y(0),y2:y(0),class:'zero'}));
   let last=-Infinity;
   for(const tick of speeds){
     if(tick!==speeds.at(-1)&&(x(tick)-last<38||x(speeds.at(-1))-x(tick)<37))continue;
     g.append(svg('text',{x:x(tick),y:115,'text-anchor':'middle'},tick/10));last=x(tick)
   }
   for(const [k,i] of inds.entries()){
     let d='',connected=false;
     for(const tick of speeds){
       const p=byIndex(i,tick);
       if(!Number.isFinite(valueAt(p))){connected=false;continue}
       d+=(connected?'L':'M')+x(tick)+' '+y(valueAt(p))+' ';connected=true
     }
     g.append(svg('path',{d,class:'trace series'+k}))
   }
   const cursor=svg('line',{class:'marker',y1:5,y2:97,x1:0,x2:0,opacity:0});g.append(cursor);
   for(const [k,i] of inds.entries()){
     for(const t of speeds){
       const p=byIndex(i,t);if(!Number.isFinite(valueAt(p)))continue;
       const value=valueAt(p);
       const label=(deltaMode?'Δ B − A':batch.series[i].name)+' · '+t/10+' km/h · '+fmt(value)+' N';
       const mark=svg('circle',{cx:x(t),cy:y(value),r:3.6,tabindex:'0',role:'button','aria-label':label,'data-tick':t,'data-index':i,class:'dot series'+k});
       mark.append(svg('title',{},label+' · 点击查看三维压力场'));
       mark.onclick=()=>inspectPoint(p).catch(showError);
       mark.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();mark.onclick()}};
       mark.onmouseenter=mark.onfocus=()=>readout(p);
       mark.onmouseleave=mark.onblur=()=>readout(byIndex(selectedIndex,selectedTick));
       g.append(mark)
     }
   }
   return box
 }
 function readout(p){
    if(!p?.values||!batch)return;
    const x=byIndex(batch.reference_index,p.kmh10),y=byIndex(batch.candidate_index,p.kmh10);
    const root=$('pointReadout');root.replaceChildren();
    const choose=selectMenu('inspectSpeed','查看工况三维压力场');
    for(const point of batch.points.filter(q=>q.values)){
       option(choose,point.index+'-'+point.kmh10,point.kmh10/10+' km/h · '+batch.series[point.index].name)
    }
    choose.value=p.index+'-'+p.kmh10;
    choose.onchange=()=>{const [i,t]=choose.value.split('-').map(Number);inspectPoint(byIndex(i,t)).catch(showError)};
    root.append(choose);
    for(const [k,name] of names){
       const both=x?.values&&y?.values&&x!==y;
       const span=add(node('span'),node('small',name),node('b',fmt(p.values[k])+' N','mono'));
       if(both)span.append(node('small','Δ '+signed(y.values[k]-x.values[k]),'mono'));
       root.append(span)
    }
    for(const g of all('#sweepPlots svg')){
      const mark=g.querySelector('circle[data-tick="'+p.kmh10+'"]');if(!mark)continue;
      const line=g.querySelector('.marker'),cx=mark.getAttribute('cx');
      for(const attr of ['x1','x2'])line.setAttribute(attr,cx);line.setAttribute('opacity','1');
      for(const dot of g.querySelectorAll('circle'))dot.classList.toggle('picked',+dot.dataset.tick===p.kmh10&&+dot.dataset.index===p.index)
    }
    if(p.job_id)root.append(action('日志',()=>pointLog(p)));
    const ok=x?.values&&y?.values&&x!==y;
    const text=ok?'Δ 为 B − A，总下压力 '+signed(y.values.down_N-x.values.down_N)+' N。':'';
    txt('speedNote',text+'下压力正值向下，负值为升力。'+(p.warning||ok&&(x.warning||y.warning)?' 当前工况存在网格或收敛警告，限方案筛选。':'')+' 点选曲线查看三维压力场。')
 }
 async function inspectPoint(p){
    if(!p?.values||tab!=='speeds')return;
    const ref=byIndex(batch.reference_index,p.kmh10);
    const pair=ref?.values&&p.index===batch.candidate_index&&ref!==p;
    selectedTick=p.kmh10;selectedIndex=p.index;
    const ids=pair?[ref.run_id,p.run_id]:[p.run_id],labels={};
    for(const item of pair?[ref,p]:[p]){
       labels[item.run_id]=(pair?(item===p?'B · ':'A · '):'')+batch.series[item.index].name+' · '+item.kmh10/10+' km/h'
    }
    readout(p);
    showScene(ids,labels,p.run_id,p.kmh10/10,batch.series[p.index].name);
 }
 function showScene(ids,labels,tag,speed,name,dual=false){
    const pair=ids.length===2;
    if(!savedScene)savedScene={split,mode,dual:$('dual').disabled,files:$('files').disabled,flow:$('flow').disabled,low:$('lowFlow').disabled,foot:$('foot').textContent,peek:$('loadPeek').textContent};
    scene={labels,ids};if(dual)split=pair;
    q('.right').classList.add('studyView');
    $('files').disabled=false;$('dual').disabled=!pair;$('flow').disabled=$('lowFlow').disabled=false;
    txt('foot','OpenFOAM v2412　/　'+tag+'　 ·　 '+speed+' km/h　 ·　 0°　 ·　 第 901–1000 步均值');
    txt('loadPeek',speed+' km/h · '+name);
    setMode('cp');draw();desk.swapScene()
 }
 function paint(){
   updateCount();
   $('sweepPlots').replaceChildren(...names.map(([key,label])=>plot(key,label)));
   const table=node('table'),thead=node('thead'),tbody=node('tbody');
   table.append(thead,tbody);
   thead.append(add(node('tr'),...['km/h','方案','前轴 N','后轴 N','风阻 N','整车 Cd','CdA m²','状态','操作'].map(s=>node('th',s))));
   for(const p of batch.points){
      const state=node('td',jobLabel(p));state.id='pt-'+p.index+'-'+p.kmh10;
      const tools=node('td');
      const row=add(node('tr'),node('td',p.kmh10/10),node('td',batch.series[p.index].name),...names.map(([k])=>node('td',fmt(p.values?.[k]))),node('td',fmt(p.values?.Cd,5)),node('td',fmt(p.values?.CdA,5)),state,tools);
      if(p.values)tools.append(action('阻力',()=>dragUI.open(p.run_id,byIndex(batch.reference_index,p.kmh10)?.run_id||'')));
      if(p.values)tools.append(action('三维',async()=>{await inspectPoint(p);$('speeds').scrollTop=0}));
      if(p.job_id)tools.append(action('日志',()=>pointLog(p)));
      if(terminal.includes(p.stage)){tools.append(action('重试',()=>canControl?operate('retry',p.job_id):retry(p.job_id)));state.title=p.error||''}
      if(!end(p))tools.append(action('取消',async()=>{if(canControl)return operate('cancel',p.job_id);await tool('job_cancel',{job_id:p.job_id});await reload()}));
      if(p.warning)state.className='warn';
      tbody.append(row)
   }
   $('sweepTable').replaceChildren(table);
   if(selectedTick)readout(byIndex(selectedIndex,selectedTick));
   else txt('speedNote','工况完成后自动绘制曲线。上方保留原视图，未完成或失败的工况不连线。')
 }
 function saveFile(content,ext,type){
    const a=node('a');
    a.href=URL.createObjectURL(new Blob([content],{type}));a.download=batch.study_id+'.'+ext;a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),6000)
 }
 function exportReport(){
    // Self-contained charts and table. Use textContent for every user-supplied value.
    const doc=document.implementation.createHTMLDocument('XunAeroTunnel · '+batch.name);
    const style=doc.createElement('style');
    style.textContent='body{margin:32px auto;max-width:1160px;font:14px/1.6 system-ui;color:#223043}h1{font-size:23px}small{color:#63717b}.sweepPlots{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:22px 0}.speedGraph>div{display:flex;gap:10px}svg{display:block;width:100%;overflow:visible}.grid{stroke:#e4e7ec}.trace{stroke:currentColor;stroke-width:2;fill:none}.dot{stroke:currentColor;fill:white;stroke-width:2}.series0{color:#3f617c}.series1,.speedGraph svg:not(:has(.series1)) .series0{color:#b35519}.zero{stroke:#7e888f;stroke-dasharray:4 3}text{font:11px monospace;fill:#657381}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:6px;border-bottom:1px solid #d9dfe4;text-align:right}td:last-child{font:12px monospace}pre{white-space:pre-wrap}tr{break-inside:avoid}@media(max-width:720px){.sweepPlots{display:block}body{margin:14px}}';
    const meta=doc.createElement('meta');meta.setAttribute('charset','utf-8');doc.head.prepend(meta);doc.head.append(style);
    doc.body.append(node('small','XunAeroTunnel   /   '+batch.study_id+'   /   '+computeUI.label(batch.backend)),node('h1',batch.name+' · '+(deltaMode?'同速差值 B − A':'车速与气动载荷')),
      node('p','零偏航，移动地面。下压力正值向下，负值为升力。末 100 步均值，单位 N，横轴 km/h。仅供方案筛选。'));
    for(const [k,i] of visibleIndices().entries()){
       const label=(visibleIndices().length===1?'':k?'B  ':'A  ')+batch.series[i].name;
       doc.body.append(node('b',label+'　','series'+(visibleIndices().length===1?1:k)))
    }
    const charts=$('sweepPlots').cloneNode(true);
    for(const e of charts.querySelectorAll('.marker'))e.remove();
    doc.body.append(charts);
    const table=node('table');
    table.append(add(node('tr'),...['km/h','方案','前轴','后轴','总下压力','风阻','Cd','CdA m²','检查','算例'].map(t=>node('th',t))));
    for(const p of batch.points){
       const values=['front_down_N','rear_down_N','down_N','drag_N'].map(k=>fmt(p.values?.[k]));
       const cells=[p.kmh10/10,batch.series[p.index].name,...values,fmt(p.values?.Cd,5),fmt(p.values?.CdA,5),p.values?p.warning?'警告':'通过':jobLabel(p),p.run_id||'—'];
       table.append(add(node('tr'),...cells.map(v=>node('td',v))))
    }
    doc.body.append(table);
    for(const pair of batch.pairs||[])if(pair.note)doc.body.append(node('p',pair.speed_kmh+' km/h · B − A　'+pair.note));
    doc.body.append(node('h3','装配参数与版本'));
    for(const series of batch.series)doc.body.append(node('pre',series.name+' · '+(series.asset||'原车')+'\n'+JSON.stringify(series.parts,null,2)));
    saveFile('<!doctype html>'+doc.documentElement.outerHTML,'html','text/html;charset=utf-8')
 }
 function download(){
    const cols=['front_down_N','rear_down_N','drag_N','down_N','Cd','Cl','pitch_Nm','CdA'];
    const rows=[['vehicle','speed_kmh','yaw_deg','setup','setup_key','role','origin','stage','run_id','quality',...cols,'delta_front_N','delta_rear_N','delta_drag_N','delta_Cd','delta_CdA','backend']];
    for(const p of batch.points){
       const base=byIndex(batch.reference_index,p.kmh10);
       const role=[p.index===batch.candidate_index?'B':'',p.index===batch.reference_index?'A':''].join('')||'stock';
       rows.push([batch.vehicle_id,p.kmh10/10,0,batch.series[p.index].name,batch.series[p.index].key,role,p.origin,p.stage,p.run_id,p.values?p.warning?'warning':'checked':'',
         ...cols.map(k=>p.values?.[k]),...[...names,['Cd'],['CdA']].map(([k])=>p.values&&base?.values?p.values[k]-base.values[k]:''),batch.backend||'cpu'])
    }
    const csv=rows.map(r=>r.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
    saveFile('\ufeff'+csv,'csv','text/csv;charset=utf-8')
 }
 async function single(v,parts,disabled,reference){
    if(busy)return;
    const args={vehicle_id:v.vehicle_id,speeds_kmh:[108],parts,disabled,reference:reference||'',backend:computeUI.backend()};
    const plan=await tool('study_plan',args);
    const token=crypto.randomUUID();
    const button=action(plan.counts.new?'提交计算':'查看结果',async()=>{
        if(busy)return;
        if(computeUI.backend()!==args.backend)throw Error('求解器已更改，请重新检查方案');
        busy=true;button.disabled=true;
        try{
           const study=await tool('study_submit',{...args,execution_id:plan.execution_id,idempotency_key:token});
           $('modal').close();await refresh();await openStudy(study)
        }finally{busy=false;button.disabled=false}
    },'black');
    modal('单车速对比 · '+(args.backend==='auto'?'智能 / ':'')+computeUI.label(plan.backend||args.backend),
        node('p',v.name+' · 108 km/h · 0°'+(plan.execution_text?' · '+plan.execution_text:'')),
        node('p',plan.series.map(s=>s.name).join(' / ')),
        node('p','新算 '+plan.counts.new+'　复用 '+plan.counts.cached+'　队列共用 '+plan.counts.shared+'。新工况独立求解 1,000 步。'),
        node('p',plan.backend==='cpu'?(plan.scheduling?.reason||'使用 CPU 基准'):'GPU 后端仍在试验中，结果请与 CPU 基准复核。','minor'),button)
 }
 async function workbench(opts={}){
   if(tab!=='speeds')selectTab('speeds');
   ++epoch;++preview;requested='';pending='';resetView();batch=null;
   return performanceUI.mount(opts)
 }
 return {workbench,single,showScene,install,change,quality,tasks,openLog,openStudy,status,tabChanged,init,resetView,enabled:()=>available,scene:()=>scene,
   fromDraft:()=>{forceNew=true;selectTab('speeds')}}
})();