const centerUI=(()=>{
 let page=0,data,stamp=0,busy=false,error='',opened='',filter={text:'',car:'',state:''};
 const states={running:'运行中',queued:'排队',paused:'暂停',blocked:'受阻',failed:'异常',done:'完成',cancelled:'已取消'};
 const time=s=>s==null?'—':s<60?s+' 秒':s<3600?Math.floor(s/60)+' 分 '+s%60+' 秒':Math.floor(s/3600)+' 时 '+Math.floor(s/60)%60+' 分';
 const active=()=>modern&&tab==='jobs';
 function hardware(h){
   const box=$('taskHardware');if(!box)return;
   const usage=(label,v,text)=>{
     const bar=node('meter');bar.min=0;bar.max=100;bar.ariaLabel=label;
     bar.value=Number.isFinite(v)?v:0;bar.hidden=!Number.isFinite(v);
     return add(node('div',null,'tcUsage'),node('span',label),bar,node('b',text??(Number.isFinite(v)?Math.round(v)+'%':'—')))
   };
   const memory=(label,v,unit)=>usage(label,v?.total>0?v.used*100/v.total:null,
     v?.used!=null?v.used+' / '+(v.total??'—')+' '+unit:'—');
   box.replaceChildren(usage('CPU',h.cpu),memory('内存',h.ram,'GB'),node('span',h.gpu?.name||'GPU 状态不可用','tcDevice'),
      usage('GPU',h.gpu?.percent),memory('显存',h.gpu,'MB'));
   if(h.gpu?.temp!=null||h.gpu?.power!=null)box.append(node('small',[h.gpu.temp!=null?h.gpu.temp+' °C':'',h.gpu.power!=null?Math.round(h.gpu.power)+' W':''].filter(Boolean).join('　·　')))
 }
 function summary(list){
   const buckets=new Map(),cur=new Map(data.items.map(t=>[t.job_id,t]));
   const routes={fresh:0,reuse:0,cached:0};
   for(const job of list){
     const t=cur.get(job.job_id);if(!t)continue;
     if(Object.hasOwn(routes,t.mesh_route))routes[t.mesh_route]++;
     const b=buckets.get(t.vehicle_id)||[t.vehicle,0,0,0,0,0];b[1]++;
     b[({running:2,queued:3,done:4})[t.state]||5]++;buckets.set(t.vehicle_id,b)
   }
   const report=desk.readout(['车型','任务','运行','排队','完成','其他'],[...buckets.values()],'网格与结果',[
     ['独立建网',routes.fresh],['复用网格',routes.reuse],['命中结果',routes.cached]
   ]);
   desk.summaryFor('jobs',report)
 }
 async function load(force=false){
   if(busy||!active()||(!force&&Date.now()-stamp<4500))return;
   busy=true;const target=opened;
   try{data=await tool('task_center',{detail_id:opened,limit:500});error=''}catch(e){error=e.message}
   finally{stamp=Date.now();busy=false;if(active()){renderJobs();if(target!==opened)load(true)}}
 }
 setInterval(()=>load(),5000);
 function mount(root){
   if(!modern)return root;
   if(!$('tcList')){
     const head=node('div',null,'tcHead'),car=node('select'),text=node('input'),state=node('select');
     text.type='search';text.id='tcText';text.placeholder='搜索任务、方案或批次';text.value=filter.text;
     car.id='tcCar';state.id='tcState';
     [text,car,state].forEach(el=>el.setAttribute('aria-label',el.placeholder||(el===car?'按车型筛选':'按任务状态筛选')));
     option(state,'','全部状态');for(const [k,v] of Object.entries(states))option(state,k,v);state.value=filter.state;
     const change=()=>{page=0;filter={text:text.value,car:car.value,state:state.value};root.scrollTop=0;renderJobs()};
     text.oninput=car.onchange=state.onchange=change;
     const stats=node('div',null,'tcStats');stats.id='tcStats';
     head.append(add(node('div',null,'tcBar'),text,car,state,action('刷新',()=>load(true))),stats);
     const list=node('div');list.id='tcList';root.replaceChildren(head,list)
   }
   const car=$('tcCar'),meta=new Map(data?.items.map(r=>[r.vehicle_id,r.vehicle])||[]);
   if(meta.size!==car.options.length-1){
     car.replaceChildren();option(car,'','全部车型');for(const [id,v] of meta)option(car,id,v);car.value=filter.car
   }
   const stats=$('tcStats');stats.replaceChildren();
   const h=data?.hardware,c=data?.counts||{};
   if(h){
     hardware(h);
     $('taskCounts')?.replaceChildren(desk.facts(Object.entries(states).filter(([k])=>c[k]||['running','queued','done'].includes(k)).map(([k,v])=>[v,c[k]||0])));
     if(h.schedule?.reason)stats.append(node('strong',h.schedule.reason,'warn'))
   }else if(!data)stats.textContent='正在读取队列…';
   if(error)stats.append(node('span',error,'warn'));
   load();return $('tcList')
 }
 function entries(sorted){
   if(!modern||!data)return sorted;
   const byId=new Map(sorted.map(j=>[j.job_id,j])),out=[];
   for(const t of data.items){
     const j=byId.get(t.job_id);byId.delete(t.job_id);
     if(!j||filter.car&&filter.car!==t.vehicle_id||filter.state&&filter.state!==t.state)continue;
     if(![t.vehicle,j.name,j.job_id,j.run_id,j.study_id,j.backend,j.assembly_id].join(' ').toLowerCase().includes(filter.text.trim().toLowerCase()))continue;
     out.push(j)
   }
   const list=out;
   for(const j of byId.values())if(!filter.text&&!filter.car&&!filter.state)list.push(j);
   summary(list);
   $('tcStats').append(node('span','匹配 '+list.length+' / '+data.items.length+' 条'),node('div',null,'space'));
   const pages=Math.ceil(list.length/12);
   page=Math.min(page,Math.max(0,pages-1));
   if(pages>1){
     const prev=action('‹',()=>{page--;renderJobs()}),next=action('›',()=>{page++;renderJobs()});
     prev.ariaLabel='上一页';next.ariaLabel='下一页';prev.disabled=page===0;next.disabled=page>=pages-1;
     $('tcStats').append(prev,node('span',(page+1)+' / '+pages),next)
   }
   return list.slice(page*12,page*12+12)
 }
 async function change(j,kind,batch=false){
   await tool(batch?'study_control':'job_control',{[batch?'study_id':'job_id']:batch?j.study_id:j.job_id,action:kind,idempotency_key:crypto.randomUUID()});
   await refresh();await load(true)
 }
 function details(line,j){
   const t=data?.items.find(t=>t.job_id===j.job_id);
   if(!t)return;
   const label=line.querySelector('.jobName'),car=t.vehicle||'未关联车型';
   const actual=j.name||(j.run_id?runs.find(r=>r.run_id===j.run_id)?.name:'')||'';
   const scheme=actual.startsWith(car)?actual.slice(car.length).replace(/^\s*·\s*/,''):actual;
   const desc=[scheme||(actual?(j.run_id&&fleet.find(v=>v.vehicle_id===t.vehicle_id)?.baseline_id===j.run_id?'原车':'整车试算'):label.textContent),j.cached?'复用':'',Number.isFinite(j.kmh10)&&!scheme.includes('km/h')?j.kmh10/10+' km/h':''].filter(Boolean).join(' · ');
   label.replaceChildren(node('b',car),node('small',desc));label.title=car+' · '+desc+' · '+j.job_id;
   const more=action((opened===j.job_id?'▾ ':'▸ ')+t.backend.toUpperCase()+' · '+time(t.elapsed_s??t.age_s),()=>{opened=opened===j.job_id?'':j.job_id;renderJobs();load(true)},'tcMore');
   more.title='展开阶段耗时、依赖与批次';more.setAttribute('aria-expanded',String(opened===j.job_id));line.prepend(more);
   if(j.stage==='queued'){
     line.querySelector('.jobPhase').firstChild.textContent=t.reason||('#'+t.position+(t.priority?' 优先':' 排队'));
     if(!j.cancel)line.append(action(t.queue_hold?'继续':'暂停',()=>change(j,t.queue_hold?'resume':'hold')),action(t.priority?'普通':'优先',()=>change(j,t.priority?'normal':'promote')))
   }
   if(j.stage==='completed'&&j.run_id&&!j.device_key)line.append(action('收敛',()=>devices.replay(j.run_id),'tcStability'));
   const ops=node('div',null,'tcActions');
   ops.append(...line.querySelectorAll('button:not(.tcMore,.jobPhase)'));
   line.append(ops);
   if(opened!==j.job_id)return;
   const sub=node('div',null,'tcDetail');
   const info=[t.vehicle,({cached:'命中结果',reuse:'复用网格',fresh:'独立建网'})[t.mesh_route],j.job_id,j.study_id,j.base_point&&'初始基线 '+j.base_point,j.mesh_source&&'网格 '+j.mesh_source,new Date(j.created*1000).toLocaleString(),t.elapsed_s!=null?'执行 '+time(t.elapsed_s):'总历时 '+time(t.age_s),t.estimate_s?'同车同后端执行中位数 '+time(t.estimate_s)+'（'+t.history_count+' 项，范围 '+t.estimate_range_s.map(time).join(' ～ ')+'）':''];
   sub.append(node('div',info.filter(Boolean).join('　·　')));
   if(j.study_id&&j.stage==='queued')sub.append(action(j.speed_paused?'恢复批次':'暂停批次',()=>change(j,j.speed_paused?'resume':'pause',true)));
   if(t.wait_estimate_s>0)sub.append(node('span','预计排队 '+time(t.wait_estimate_s)+'（按历史耗时估算）'));
   if(t.estimate_s&&t.state==='running')sub.append(node('span',t.estimate_s>t.elapsed_s?'预计剩余 '+time(t.estimate_s-t.elapsed_s):'已超过历史中位耗时'));
   for(const ph of t.timeline)sub.append(action(ph.label+' '+time(ph.seconds),()=>logs(j,'phase:'+ph.stage)));
   line.after(sub)
 }
 return {mount,entries,details}
})();
