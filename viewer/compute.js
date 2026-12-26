'use strict';
// A selector for future solves. Jobs persist the engine chosen at submission.
const computeUI=(()=>{
 const button=document.getElementById('computeButton'),panel=document.getElementById('computePanel');
 const select=panel.querySelector('#computeChoice'),key='xa.pressureBackend';
 const find=id=>document.getElementById(id);
 const write=(id,value)=>find(id).textContent=value;
 const names={auto:'智能调度',cpu:'CPU · GAMG',ogl:'GPU · OGL',petsc:'GPU · PETSc4FOAM',amgx:'GPU · AmgX'};
 const series={cpu:[],gpu:[]};
 let options=['auto','cpu'],state=null,waiting=false,selected='auto',last=0,ready=false;
 try{const saved=localStorage.getItem(key);if(Object.hasOwn(names,saved))selected=saved}catch{}
 const label=b=>names[b]||names.cpu;
 function plot(id,v){
    const values=series[id];values.push(Number.isFinite(v)?v:null);if(values.length>30)values.shift();
    let path='',prev=false;
    values.forEach((x,i)=>{
      if(x!==null)path+=(prev?'L':'M')+((30-values.length+i)*5)+' '+(34-0.32*x).toFixed(1)+' ';
      prev=x!==null;
    });
    find(id+'Trace').setAttribute('d',path);
 }
 function text(v,unit=''){return Number.isFinite(v)?Math.round(v)+unit:'—'}
 function change(v){
    selected=v;
    try{localStorage.setItem(key,v)}catch{}
    sync();window.dispatchEvent(new Event('xa-compute-change'))
 }
 function sync(){
   for(const menu of document.querySelectorAll('[data-compute-pick]')){
     if(!menu.options.length)for(const [k,n] of Object.entries(names))menu.add(new Option(n,k));
     for(const opt of menu.options){
       opt.disabled=!options.includes(opt.value);
       opt.textContent=names[opt.value]+(opt.disabled?' · 未就绪':'')
     }
     menu.value=selected;menu.onchange=()=>change(menu.value);
   }
   const valid=options.includes(selected);
   button.classList.toggle('offline',!valid);
   write('computeTag',valid?(selected==='auto'?'智能':selected==='cpu'?'CPU':label(selected)):'GPU 未就绪');
   const run=find('fitRun');
   if(run&&!run.dataset.srcLabel)run.dataset.srcLabel=run.textContent;
   if(run&&run.dataset.srcLabel!=='查看任务')run.textContent=run.dataset.srcLabel+(selected==='auto'||selected==='cpu'?'':' · GPU');
   write('computeNote',!ready?'正在检测本机求解器…':!valid?'所选后端不可用，请改选 CPU。':selected==='auto'?'推荐 '+label(state?.schedule?.auto)+' · '+(state?.schedule?.why||'按车型与可用资源选择。'):options.length===2?'GPU 后端未通过本机对照测试或暂不可用。':'GPU 仅求解压力方程。网格和其余方程使用 CPU。');
 }
 function position(){}
 function refresh(){poll();dataset();refresh6()}
 function show(){if(!panel.hidden)return desk.hideCompute();desk.showCompute()}
 function picker(){
    const menu=document.createElement('select');
    menu.dataset.computePick='';menu.setAttribute('aria-label','本次求解后端');
    queueMicrotask(sync);return menu
 }
 let resultKey='';
 function compare(rows=[]){
   const hash=JSON.stringify(rows);
   if(hash===resultKey)return;
   resultKey=hash;
   find('computeBench').hidden=!rows.length;
   const table=find('computeTable');table.replaceChildren();
   if(!rows.length)return;
   const modern=rows.some(x=>x.steps===10);
   const menu=find('benchScope'),prior=menu.value;
   const cases=rows.filter(r=>r.steps===10&&r.backend==='cpu');
   const confirm=rows.some(r=>r.steps===100);
   write('benchTitle',modern?'本机实测 · '+cases.length+' 个算例':'本机实测 · 90 km/h');
   menu.hidden=!modern;menu.replaceChildren(new Option('全部车型 · 10 步均值','all'));
   if(confirm)menu.add(new Option('100 步复核 · 原车 90 km/h','long'));
   const parts={front_canard:'前风刃',rear_wing:'尾翼',rear_diffuser:'扩散器',stock:'原车'};
   for(const x of cases){
     const kit=x.parts.split('+').map(k=>parts[k]||k).join(' + ');
     menu.add(new Option([x.model,x.kmh+' km/h',kit,x.run].join(' · '),x.run))
   }
   if([...menu.options].some(x=>x.value===prior))menu.value=prior;
   menu.onchange=()=>{
     const scope=menu.value,detail=modern&&!['all','long'].includes(scope);
     const values=!modern?rows:rows.filter(x=>scope==='long'?x.steps===100:x.steps===10&&(!detail||x.run===scope));
     table.replaceChildren();
     const add=(str,css='',tag='span')=>{
       const cell=document.createElement(tag);cell.textContent=str;cell.className=css;table.append(cell)
     };
     for(const car of new Set(values.map(x=>x.vehicle))){
       const group=values.filter(x=>x.vehicle===car);
       const n=group.filter(x=>x.backend==='cpu').length;
       add(group[0].model+' · '+n+' 组','benchModel','b');
       for(const h of ['后端','耗时 s','加速比','偏差 N'])add(h,h==='后端'?'benchFirst':'','b');
       const scores=[];
       for(const key of ['cpu','amgx','ogl','petsc']){
         const runs=group.filter(x=>x.backend===key);
         if(runs.length!==n||!n)continue;
         scores.push({key,time:runs.reduce((a,x)=>a+x.seconds,0)/n,
           delta:Math.max(...runs.map(x=>x.max_delta_N)),ok:runs.every(x=>x.passed!==false&&x.steps_passed!==false)})
       }
       const best=Math.min(...scores.filter(x=>x.ok).map(x=>x.time));
       for(const {key,time,delta,ok} of scores){
         add(key==='cpu'?'GAMG':names[key].split(' · ')[1],'benchFirst');
         add(time.toFixed(2),ok&&time===best?'quickest':'');
         add((scores[0].time/time).toFixed(2)+'×');
         add(key==='cpu'?'基准':delta.toFixed(3)+(ok?'':' *'))
       }
       if(detail||scope==='long'){
         for(const h of ['差值 N','风阻','前轴','后轴'])add(h,h==='差值 N'?'benchFirst':'','b');
         for(const r of group.filter(r=>r.backend!=='cpu')){
           add(names[r.backend].split(' · ')[1],'benchFirst');
           for(const k of ['drag','front','rear'])add(r['delta_'+k+'_N'].toFixed(3))
         }
       }
     }
     const count=modern&&scope!=='long'?10:100;
     write('benchMethod','同场续算 '+count+' 步，含启动。加速比为 CPU 与该后端的平均耗时之比。偏差取各组平均风阻、前后轴载荷相对 CPU 的最大绝对差。'+(values.some(x=>x.steps_passed===false||x.passed===false)?' * 超出容差，暂停自动选用。':''))
   };
   menu.onchange()
 }
 let pendingPolicy=false,saving=false,policyRevision=0;
 const inputs=['execMesh','execMPI','execCUDA','execOverlap'];
 for(const id of inputs)find(id).onchange=()=>{
   pendingPolicy=true;find('execSave').disabled=false;write('execNotice','更改尚未应用')
 };
 find('execSave').onclick=async()=>{
   if(saving)return;
   saving=true;find('execSave').disabled=true;
   inputs.forEach(k=>find(k).disabled=true);
   try{
     const saved=await tool('compute_tune',{parallel_mesh:find('execMesh').value==='parallel',mpi:find('execMPI').value,
       cuda:find('execCUDA').value,overlap:find('execOverlap').value==='on'});
     ++policyRevision;
     if(state?.execution)state.execution.settings=saved;
     pendingPolicy=false;write('execNotice','已保存。新批次将按当前设置预检。');
     await poll();window.dispatchEvent(new Event('xa-compute-change'))
   }catch(e){write('execNotice',e.message);find('execSave').disabled=false}
   finally{saving=false;inputs.forEach(k=>find(k).disabled=false)}
 };
 function execution(s){
   const p=s.execution;
   find('execPolicy').hidden=!p;
   if(!p)return;
   if(!pendingPolicy&&!saving){
     const a=p.settings;
     const v=[a.parallel_mesh?'parallel':'serial',a.mpi,a.cuda,a.overlap?'on':'off'];
     inputs.forEach((k,i)=>{if(document.activeElement!==find(k))find(k).value=v[i]});
   }
   write('execBadge','CPU '+p.cpu.ranks+' · AmgX '+(p.amgx.async?'异步':'同步'));
   const x=p.measurements;
   const detail=find('execDetail');
   const report=x?[
     ['同车型 · '+x.count+' 组均值','10 步用时 (s)'],
     ['CPU · 12 → '+x.ranks+' 进程',x.baseline.toFixed(2)+' → '+x.tuned.toFixed(2)],
     ['AmgX · 同步 → 异步',x.amgx.toFixed(2)+' → '+x.pipeline.toFixed(2)]
   ]:[['此车型暂无对照','自动沿用基线']];
   if(x&&!x.cpu_ok)report.push(['候选 MPI','未通过复核']);
   if(x&&!x.async_ok)report.push(['异步 AmgX','暂不可用']);
   if(p.meshes?.total)report.push(['并行网格 · '+p.meshes.total+' 套中位数',p.meshes.serial_s.toFixed(1)+' → '+p.meshes.parallel_s.toFixed(1)+' s']);
   if(x?.confirm?.tuned){
     report.push(['百步 CPU · 12 → '+x.ranks,x.confirm.baseline.seconds.toFixed(1)+' → '+x.confirm.tuned.seconds.toFixed(1)+' s'])
   }
   if(p.batch?.count)report.push(['批次回放 · '+p.batch.count+' 组',p.batch.sequential.toFixed(1)+' → '+p.batch.overlap.toFixed(1)+' s']);
   const fingerprint=JSON.stringify(report);
   if(detail.dataset.key!==fingerprint){
     detail.dataset.key=fingerprint;
     detail.replaceChildren(...report.flatMap(r=>r.map((v,i)=>{
       const el=document.createElement(i?'b':'span');el.textContent=v;return el
     })))
   }
   const list=find('execStages');list.hidden=!s.tasks?.length;
   const next=JSON.stringify(s.tasks);
   if(list.dataset.current===next)return;
   list.dataset.current=next;list.replaceChildren();
   for(const t of s.tasks||[]){
     const b=document.createElement('button');b.type='button';
     b.textContent=({prep:'准备',solver:'求解',report:'报告'}[t.lane]||'执行')+' · '+t.name+' · '+(t.wait||(t.stage==='solving'?t.step+' 步':typeof jobLabel==='function'?jobLabel(t):t.stage));
     b.onclick=async()=>{try{const j=await tool('job_get',{job_id:t.job_id});desk.hideCompute();await logs(j)}catch(e){showError(e)}};
     list.append(b)
   }
 }
 function render(s){
    const gpu=s.gpu,ram=s.ram,t=s.task;
    const before=options.join(',');
    options=['auto',...s.options];state=s;ready=true;compare(s.comparison);execution(s);
    const dispatch=s.schedule||{};if(typeof desk!=='undefined')desk.statusUpdate(t,dispatch);
    write('aiRoute',dispatch.inference==='cuda'?'GPU · CUDA':'CPU');
    write('renderBudget',(dispatch.render_fps||60)+' fps');
    write('queueDepth',String(dispatch.queued||0)+(dispatch.next?' · 下一个 '+dispatch.next.toUpperCase():''));
    write('queueWait',dispatch.reason?'等待资源 · '+dispatch.reason:'');
    find('queueWait').hidden=!dispatch.reason;
    for(const f of document.querySelectorAll('#viewer iframe'))f.contentWindow?.tunnel?.budget?.(dispatch.render_fps||60);
    if(!panel.hidden&&find('datasetPanel').open&&Date.now()-dsTime>10000)dataset();
    if(last!==s.sampled_at){plot('cpu',s.cpu);plot('gpu',gpu?.percent);last=s.sampled_at}
    write('computeState',t?(t.stage==='solving'?'求解中':'任务运行中'):'空闲');
    write('computeLive',text(s.cpu,'%')+' / '+text(gpu?.percent,'%'));
    write('cpuNow',text(s.cpu,'%'));write('gpuNow',text(gpu?.percent,'%'));
    write('cpuMem',ram?ram.used+' / '+ram.total+' GiB':'—');
    write('gpuMem',gpu?.total&&gpu.used!=null?(gpu.used/1024).toFixed(1)+' / '+(gpu.total/1024).toFixed(1)+' GiB':'—');
    write('deviceName',gpu?.name?.replace('NVIDIA GeForce ','')||'未检测到 NVIDIA GPU');
    write('thermals',text(gpu?.temp,'°C')+'  ·  '+text(gpu?.power,' W'));
    write('runningTask',t?(t.name||t.job_id):'当前没有运行中的任务');
    write('runningEngine',t?(t.stage==='solving'?label(t.backend)+' · '+t.mpi_ranks+' 进程':(typeof jobLabel==='function'?jobLabel(t):t.stage)):'—');
    write('runningRate',t?.stage==='solving'?t.step+' / '+(t.steps||1000)+' 步'+(t.rate!=null?'  ·  '+t.rate.toFixed(2)+' 步/s':''):'');
    find('computeJobs').disabled=!t;
    button.title='性能监控 · 整机 CPU / GPU 占用率 · 新任务使用 '+label(selected);
    sync();
    if(before!==options.join(','))window.dispatchEvent(new Event('xa-compute-change'));
    if(!panel.hidden)position()
 }
 async function poll(){
   if(waiting||document.hidden)return;
   waiting=true;
   const revision=policyRevision;
   try{
     let car='';
     try{car=vehicleOf(active)?.vehicle_id||''}catch{}
     const r=await fetch('/api/compute'+(car?'?vehicle_id='+encodeURIComponent(car):''),{cache:'no-store',signal:AbortSignal.timeout(6500)});
     if(!r.ok)throw Error();
     const body=await r.json();
     if(revision===policyRevision)render(body);
     else queueMicrotask(poll)
   }catch{
     options=['auto','cpu'];ready=false;state=null;sync();
     for(const id of ['computeLive','cpuNow','gpuNow','runningEngine','runningRate','cpuMem','gpuMem','thermals'])write(id,'—');
     write('computeState','离线');write('runningTask','无法读取工作台状态');write('computeNote','监控连接中断，正在重试。');
     find('computeJobs').disabled=true
   }finally{waiting=false}
 }
 let dsTime=0;
 async function exportSample(el,version,type,file){
   if(el.disabled)return;
   el.disabled=true;
   try{
     const response=await fetch('/api/dataset/'+version+'/'+type+'/table',{cache:'no-store'});
     if(!response.ok)throw Error();
     const d=await response.json(),buf=new TextEncoder().encode('\uFEFF'+d.csv);
     const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buf)),b=>b.toString(16).padStart(2,'0')).join('');
     if(d.manifest.sha256!==hash||d.manifest.snapshot!==version||d.manifest.mode!==type)throw Error();
     const csv=file==='csv',a=document.createElement('a');
     a.href=URL.createObjectURL(new Blob([csv?buf:JSON.stringify(d.manifest,null,2)],{type:csv?'text/csv;charset=utf-8':'application/json'}));
     a.download='xa-'+version+'-'+type+'.'+file;
     a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
   }catch{write('dsState','导出失败，请检查本地存储和版本后重试。')}
   finally{el.disabled=false}
 }
 async function dataset(){
   dsTime=Date.now();
   try{
     const r=await fetch('/api/dataset',{cache:'no-store',signal:AbortSignal.timeout(6000)});
     if(!r.ok)throw Error();
     const d=await r.json();
     if(!d.version){write('dsState','等待队列空闲后生成首个版本');return}
     write('sampleCount',d.rows+' 组');
     write('dsStats','合格 '+d.eligible+'　待复核 '+d.warnings+'　排除 '+d.excluded);
     const cars=find('dsCars');cars.replaceChildren();
     for(const [id,count] of Object.entries(d.vehicles)){
       const row=document.createElement('div'),n=document.createElement('b');
       let name=id;try{name=fleet.find(v=>v.vehicle_id===id)?.name||id}catch{}
       row.append(document.createTextNode(name));n.textContent=String(count);row.append(n);cars.append(row)
     }
     write('dsState','版本 '+d.version.slice(0,8)+' · '+new Date(d.generated*1000).toLocaleString('zh-CN',{hour12:false}));
     for(const [id,type] of [['strictZip','strict'],['reviewZip','research'],['dsManifest','research']]){
       const link=find(id),e=d.exports[type];
       link.hidden=!e.count;link.title=type==='strict'?'只含放行样本':'研究集含待复核的算例';
       link.onclick=()=>exportSample(link,d.version,type,id==='dsManifest'?'json':'csv')
     }
   }catch{write('dsState','训练数据暂不可用，等待重试。')}
   if(!panel.hidden)position()
 }
 find('datasetPanel').ontoggle=()=>{if(!panel.hidden){position();if(find('datasetPanel').open)dataset()}};
 const phaseNames={pending:'待处理',restart_ready:'等待续算',wall_repair:'贴壁复核',preparing:'准备几何',ready:'等待建网',meshing:'网格与检查',meshed:'等待求解',solving:'求解中',solved:'等待复核',checking:'核验与归档',accepted:'数值合格',rejected:'隔离',running:'运行中',paused:'已暂停',idle:'尚未开始',completed:'已结束',cancelled:'已取消'};
 const ruleNames={checkMesh_fv:'有限体积网格',checkMesh_allGeometry:'扩展几何',residual_pass:'残差',loads:'载荷',filter_correction:'速度修正',drag_positive:'风阻方向',flux:'流量平衡',force_balance:'力与力矩'};
 const issues=v=>v.map(x=>ruleNames[x]||x).join('、')||'无';
 const p6=find('campaignPanel');
 let selectedTag='',busy6=false,active6=null,revision6='',carIDs='';
 async function trainingAPI(name,args={}){
   const resp=await fetch('/api/tool/'+name,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)});
   const data=await resp.json();if(!resp.ok)throw Error(data.error||'读取失败');return data
 }
 function label6(i){
   const names={rear_wing:'翼',front_canard:'风刃',rear_diffuser:'扩散'};
   const parts=Object.keys(i.parts).map(k=>names[k]).join('+')||'原车';
   return [i.replacement_for?'补点':i.attempts?.length?'复试':'',phaseNames[i.stage],i.name.replace(/^Porsche |^Toyota /,'').split(' (')[0],i.kmh,parts,i.parts.rear_wing?i.parts.rear_wing.geometric_angle_deg+'°':'',i.source?'':'采样'].filter(Boolean).join(' ')
 }
 function models6(d){
   const key=JSON.stringify([d.version,d.models]);if(revision6===key)return;revision6=key;
   const root=find('p6Models');root.replaceChildren();
   if(!d.models?.length){root.textContent='同一车型和零件组合至少需要 3 组独立样本才能交叉验证。';return}
   for(const m of d.models){
     const el=document.createElement('div');
     el.textContent=m.name+' · '+m.groups+' 组 · '+(m.approved?'允许区间插值 · '+(m.release||'').slice(0,8):'仅验证')+'\n系数 MAE（阻力 / 前升力 / 后升力）\n'+m.mae.map(x=>x.toFixed(4)).join(' / ');root.append(el);
     if(!m.approved)continue;
     const axis=m.axes[0],bounds=m.bounds[axis];
     const input=document.createElement('input');input.type='number';input.min=bounds[0];input.max=bounds[1];input.step='0.1';input.value=((bounds[0]+bounds[1])/2).toFixed(1);
     const line=document.createElement('label'),go=document.createElement('button'),out=document.createElement('div');
     const [partName,fieldName]=axis.split('.');
     const meta=templates[partName]?.parameters?.[fieldName];
     line.textContent=axis==='kmh'?'车速 km/h':(templates[partName]?.name||partName)+' '+(meta?.label||fieldName)+' '+(meta?.unit||'');line.append(input);
     go.textContent='区间估计';go.onclick=async()=>{
       if(!input.value||!input.reportValidity())return;
       const parts=structuredClone(m.parts),v=Number(input.value);
       if(axis!=='kmh'){const [part,field]=axis.split('.');parts[part][field]=v}
       try{
         const r=await trainingAPI('surrogate_predict',{vehicle_id:m.vehicle_id,version:m.release||'',parts,speed_kmh:axis==='kmh'?v:m.bounds.kmh[0]});
         const x=r.loads_N;
         out.textContent='代理估计 · 风阻 '+x.drag_N.toFixed(1)+' N，前轴 '+x.front_down_N.toFixed(1)+' N，后轴 '+x.rear_down_N.toFixed(1)+' N。下压力为正。'
       }catch(e){out.textContent=e.message}
     };
     el.append(line,go,out)
   }
 }
 async function refresh6(){
   if(!p6.open||!!panel.hidden||busy6)return;
   busy6=true;
   try{
     const d=await trainingAPI('training_get');active6=d;
     const ongoing=['running','paused'].includes(d.state),current=d.items.find(x=>['preparing','meshing','solving','checking'].includes(x.stage))||d.items.find(x=>!['accepted','rejected'].includes(x.stage));
     write('p6Count',(d.done||0)+' / '+d.size);
     write('p6Overview',phaseNames[d.state]+'　数值合格 '+(d.accepted||0)+'　隔离 '+((d.done||0)-(d.accepted||0)));
     const bar=find('p6Bar');bar.max=d.size||1;bar.value=(d.done||0)+(current?.step||0)/(current?.steps||1);
     write('p6Now',d.error||(ongoing&&current?label6(current)+(current.stage==='solving'?' · '+current.step+'/'+current.steps+' 步':current.activity?' · '+current.activity:''):'历史 '+(d.historical||0)+' 组 · 新增 '+(d.size-(d.historical||0))+' 组'));
     const list=find('p6List'),key=d.items.map(i=>i.tag+i.stage).join();
     if(list.dataset.key!==key){
       list.dataset.key=key;list.replaceChildren(new Option('跟随当前工况',''),...d.items.map(i=>new Option(label6(i),i.tag)));
       if(!d.items.some(i=>i.tag===selectedTag))selectedTag='';
       list.value=selectedTag
     }
     const tag=selectedTag||current?.tag||d.items[0]?.tag;
     find('p6Pause').hidden=find('p6Stop').hidden=!ongoing;
     write('p6Pause',d.state==='paused'?'继续':'阶段结束后暂停');
     find('p6Go').disabled=ongoing;find('p6Download').hidden=!d.version;
     models6(d);
     const cars=typeof fleet==='undefined'?[]:fleet;
     const ids=cars.map(x=>x.vehicle_id).join();
     if(carIDs!==ids){carIDs=ids;find('p6Car').replaceChildren(new Option('全部已注册车型',''),...cars.map(x=>new Option(x.name,x.vehicle_id)));find('p6Car').value=find('vehicle').value||cars[0]?.vehicle_id||''}
     if(tag){
       const row=await trainingAPI('training_get',{tag}),m=row.quality;
       const lines=[row.source?'原算例 '+row.source+' · '+issues(row.original.reasons):'新增样本 '+row.tag];
       if(row.replacement_for)lines.push('同区间补点 · 原隔离样本 '+row.replacement_for);
       for(const a of row.attempts||[])lines.push('历史 '+a.steps+' 步隔离 · '+issues(a.issues)+' · '+a.tag);
       if(m){
         lines.push('复算 · '+(m.eligible?'数值检查通过':issues(m.reasons)));
         lines.push('压力残差 '+m.median_residuals.p.toExponential(2)+' · '+m.cells.toLocaleString()+' 单元');
         const v=m.stats;
         lines.push('风阻 '+v.drag_N.mean.toFixed(1)+' N · 前轴 '+v.front_down_N.mean.toFixed(1)+' N · 后轴 '+v.rear_down_N.mean.toFixed(1)+' N')
       }
       if(row.error)lines.push(row.error.slice(-200));
       write('p6Quality',lines.join('\n'));write('p6Log',row.log||'尚无计算日志');
       const log=find('p6Log');log.scrollTop=log.scrollHeight
     }else{write('p6Quality','');write('p6Log','尚无计算日志')}
     position()
   }catch(e){write('p6Error',e.message)}
   finally{busy6=false}
 }
 async function change6(name,args){
    try{write('p6Error','');await trainingAPI(name,args);await refresh6()}catch(e){write('p6Error',e.message)}
 }
 p6.ontoggle=()=>{position();refresh6()};
 find('p6List').onchange=e=>{selectedTag=e.target.value;refresh6()};
 find('p6Go').onclick=async()=>{
   const car=find('p6Car').value,speeds=find('p6Speed').value.trim().split(/[,，\s]+/).map(Number);
   const args={vehicles:car?[car]:fleet.map(x=>x.vehicle_id),kind:find('p6Design').value,count:Number(find('p6N').value),speeds,include_history:find('p6Old').checked};
   try{
     const p=await trainingAPI('training_plan',args);
     desk.confirmHere('确认采样计划',p.names.join('、')+' · '+p.speeds_kmh.join(' / ')+' km/h\n共 '+p.size+' 组，复用 '+p.reused+'，新算 '+p.new+'，不自动补点。',()=>change6('training_submit',{...args,plan_id:p.plan_id}))
   }catch(e){write('p6Error',e.message)}
 };
 find('p6Pause').onclick=()=>change6('training_control',{action:active6?.state==='paused'?'resume':'pause'});
 find('p6Stop').onclick=()=>{desk.confirmHere('取消未开始的采样和复算','正在运行的阶段会正常结束。',()=>change6('training_control',{action:'cancel'}))};
 find('p6Download').onclick=async()=>{
   try{
     const version=active6.version,r=await fetch('/api/training/'+version);if(!r.ok)throw Error('训练集导出失败');
     const blob=await r.blob();if(!blob.size)throw Error('训练集为空');
     const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='p6-'+version+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
   }catch(e){write('p6Error',e.message)}
 };
 setInterval(refresh6,3500);
 function backend(){
    if(!options.includes(selected))throw Error('GPU 求解器不可用，请在性能监控中切回 CPU');
    return selected
 }
 find('computeBench').ontoggle=()=>{if(!panel.hidden)position()};
 button.onclick=show;panel.ontoggle=()=>button.setAttribute('aria-expanded',String(!panel.hidden));
 find('computeClose').onclick=()=>desk.hideCompute();
 find('computeJobs').onclick=async()=>{
    const task=state?.task;
    if(task?.training){selectedTag=task.job_id;p6.open=true;find('p6Logs').open=true;await refresh6();find('p6Logs').scrollIntoView({block:'nearest'});return}
    desk.hideCompute();if(!task)return;
    try{await logs(await tool('job_get',{job_id:task.job_id}))}catch(err){showError(err)}
 };
 window.addEventListener('resize',()=>{if(!panel.hidden)position()});
 document.addEventListener('visibilitychange',poll);
 setInterval(poll,3000);sync();poll();
 const useStudy=()=>{
    const engine=backend(),policy=state?.execution;
    if(!['auto','cpu'].includes(engine))return true;
    if(!speedUI.enabled())return false;
    if(engine==='auto'&&state?.schedule?.auto&&state.schedule.auto!=='cpu')return true;
    return !!policy&&(policy.settings.parallel_mesh||policy.cpu.ranks!==12||policy.cpu.bind!=='default')
 };
 return {refresh,backend,label,picker,sync,useStudy,budget:()=>state?.schedule?.render_fps||60}
})();