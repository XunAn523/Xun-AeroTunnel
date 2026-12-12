const centerUI=(()=>{
 let page=0,data,stamp=0,busy=false,error='',opened='',filter={text:'',car:'',state:''};
 const states={running:'运行中',queued:'排队',paused:'暂停',blocked:'受阻',failed:'异常',done:'完成',cancelled:'已取消'};
 const time=s=>s==null?'—':s<60?s+' 秒':s<3600?Math.floor(s/60)+' 分 '+s%60+' 秒':Math.floor(s/3600)+' 时 '+Math.floor(s/60)%60+' 分';
 const active=()=>modern&&tab==='jobs'&&!$('logBody');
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
     const pct=v=>v==null?'—':Math.round(v)+'%';
     for(const k of ['running','queued','paused','blocked','failed','done','cancelled']){
       if(c[k]||['running','queued','done'].includes(k))stats.append(node('span',states[k]+' '+(c[k]||0),k))
     }
     stats.append(node('div',null,'space'),node('span','CPU '+pct(h.cpu)+'　内存 '+(h.ram?.used??'—')+' GB　GPU '+pct(h.gpu?.percent)+'　显存 '+(h.gpu?.used??'—')+' MB'));
     if(h.schedule.reason)stats.append(node('strong',h.schedule.reason,'warn'))
   }else stats.textContent='正在读取队列…';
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
   const pages=Math.ceil(list.length/12);
   page=Math.min(page,Math.max(0,pages-1));
   if(pages>1){
     const prev=action('‹',()=>{page--;renderJobs()}),next=action('›',()=>{page++;renderJobs()});
     prev.disabled=page===0;next.disabled=page>=pages-1;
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
   const more=action((opened===j.job_id?'▾ ':'▸ ')+t.backend.toUpperCase()+' · '+time(t.elapsed_s??t.age_s),()=>{opened=opened===j.job_id?'':j.job_id;renderJobs();load(true)},'tcMore');
   more.title='展开阶段耗时、依赖与批次';more.setAttribute('aria-expanded',String(opened===j.job_id));line.prepend(more);
   if(j.stage==='queued'){
     line.querySelector('.jobPhase').firstChild.textContent=t.reason||('#'+t.position+(t.priority?' 优先':' 排队'));
     if(!j.cancel)line.append(action(t.queue_hold?'继续':'暂停',()=>change(j,t.queue_hold?'resume':'hold')),action(t.priority?'普通':'优先',()=>change(j,t.priority?'normal':'promote')))
   }
   if(j.stage==='completed'&&j.run_id&&!j.device_key)line.append(action('收敛',()=>devices.replay(j.run_id),'tcStability'));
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
