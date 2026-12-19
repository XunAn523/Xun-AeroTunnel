const reviewUI=(()=>{
 let enabled=false,current=null,serial=0,archived=false,heads=[],savedScroll=0,expanded=false;
 const byId=(d,id)=>d?.runs?.[id];
 const num=(v,d=2)=>v==null?'—':Number(v).toFixed(d);
 const sign=v=>v==null?'—':(v>0?'+':'')+num(v);
 const values=[['front_down_N','前轴'],['rear_down_N','后轴'],['down_N','总下压力'],['drag_N','风阻']];
 function table(cols,rows){
   const t=node('table',null,'revTable');
   t.append(add(node('thead'),add(node('tr'),...cols.map(s=>node('th',s)))));
   const body=node('tbody');t.append(body);
   for(const row of rows)body.append(add(node('tr'),...row.map(v=>v instanceof Node?add(node('td'),v):node('td',v))));
   return t
 }
 function diagnosis(d,full=false){
   const root=node('section',null,'qaDetail');
   if(!d||d.reason){root.textContent=d?.reason||'没有可用参照';return root}
   const t=table(['载荷 / N','901–950','951–1000','末 100 步','方向','稳定性 A / B'],Object.values(d.metrics).map(x=>[
    x.label,sign(x.halves[0]),sign(x.halves[1]),sign(x.delta),node('span',x.judgement,x.judgement!=='两段同向'?'warn':''),x.loads_pass.map(v=>v?'通过':'警告').join(' / ')]));
   root.append(t,node('p','Δ = B − A，正下压力向下。迭代分段用于检查方向，不能代替独立试验。','minor'));
   if(Object.values(d.metrics).some(x=>x.trend))root.append(devices.windowTable(d));
   if(full)root.prepend(node('p',d.conclusion));evidence(d,root);return root
 }
 function evidence(d,root){
   const details=add(node('details'),node('summary','A / B 均值、检查项与任务日志'));
   const pair=x=>x?.length?x.map(v=>num(v)).join(' / '):'—';
   details.append(table(['载荷 / N','A 两段均值','B 两段均值','末 100 步 A / B'],Object.values(d.metrics).map(x=>[
     x.label,pair(x.means?.[0]),pair(x.means?.[1]),pair(x.absolute)])));
   for(const [i,s] of (d.sources||[]).entries()){
      const a=s.checks||{},flag=v=>v==null?'未知':v?'通过':'未通过';
      const box=node('div',null,'revRow');
      box.append(node('b',(i?'B　':'A　')+s.run_id),node('span','网格 '+flag(a.checkMesh_fv)+'　扩展几何 '+flag(a.checkMesh_allGeometry)+'　残差 '+flag(a.residual_pass)));
      box.append(action('收敛回放',()=>devices.replay(s.run_id)));
      for(const id of s.job_ids||[]){
         const j=jobs.find(j=>j.job_id===id);
         if(j)box.append(action('日志 '+id.slice(-6),()=>{$('modal').close();return logs(j)}))
      }
      details.append(box,node('code','清单 SHA-256　'+s.manifest))
   }
   root.append(details)
 }
 function why(d){
    if(!d)return node('span');
    return action(d.reason?'比较限制':d.notices.length?'诊断 · '+d.notices.length+' 项提示':'分段诊断',()=>modal('载荷质量诊断',diagnosis(d,true),node('p',d.reference+'　→　'+d.candidate,'minor'),action('查看压力与来源',()=>{$('modal').close();return engineeringUI.select([d.reference,d.candidate])})),'qaWhy')
 }
 const main=()=>q('#fleetLab .flMain');
 const options=(pairs,val,handle,label)=>{
    const s=node('select');s.setAttribute('aria-label',label);
    for(const [k,v] of pairs)option(s,k,v);s.value=val;
    s.onchange=()=>Promise.resolve(handle(s.value)).catch(showError);return s
 };
 const launch=(args={example:true,mode:'previous'})=>{enabled=true;return fetchData(args)};
 async function fetchData(args,preserve=false){
    const n=++serial;
    const prev=current;
    const archiveFilter=archived;
    if(main())main().replaceChildren(node('p','正在核对各车型参照与已有数据…','engNote'));
    try{
      const [raw,all]=await Promise.all([args.project_id?tool('project_snapshot_get',args):tool('study_review',{selection:args}),tool('project_snapshot_list',{archived})]);
      if(n!==serial||!enabled)return;
      heads=all.items;
      if(preserve&&prev)Object.assign(raw,{name:prev.name,notes:prev.notes,project_id:prev.project_id,version:prev.version,latest:prev.latest,archived:prev.archived,dirty:true});
      const view=raw.selection.view??={};
      if(view.pairs){
         const keys=new Set(raw.rows.map(r=>r.reference+'|'+r.candidate));
         for(const k of Object.keys(view.pairs))if(!keys.has(k))delete view.pairs[k]
      }
      if(!preserve){expanded=!!view.absolute;archived=raw.project_id?!!raw.archived:archiveFilter}
      if(archived!==archiveFilter)heads=(await tool('project_snapshot_list',{archived})).items;
      if(n!==serial||!enabled)return;
      current=raw;current.name??=args.example?'前风刃 · 逐级复盘':'多车型方案复盘';current.notes??='';savedScroll=0;
      render()
    }catch(e){if(n===serial&&main())main().replaceChildren(node('p',e.message,'warn'),action('返回方案对比',leave))}
 }
 function leave(){enabled=false;serial++;return selectTab('fleetLab')}
 function restore(){if(enabled&&current){render();return true}return false}
 function settings(){
    const d=current,box=node('div',null,'revisionForm'),name=node('input'),note=node('textarea');
    name.maxLength=72;name.id='revName';name.value=d.name;note.id='revNotes';note.rows=4;note.value=d.notes;note.maxLength=5000;
    box.append(node('label','项目名称'),name,node('label','复盘备注与重点区域'),note);
    async function save(asNew){
       const params={name:name.value,notes:note.value,selection:d.selection,idempotency_key:crypto.randomUUID()};
       params.selection.view.absolute=expanded;
       if(!asNew){params.project_id=d.project_id;params.expected_version=d.version}
       const h=await tool('project_snapshot_save',params);
       $('modal').close();archived=false;return fetchData({project_id:h.project_id})
    }
    if(d.project_id&&d.version===d.latest&&!d.archived&&!d.unavailable?.length)box.append(action('保存为下一版',()=>save(false),'black'));
    if(!d.unavailable?.length)box.append(action(d.project_id?'另存项目':'保存项目',()=>save(true),'black'));else box.append(node('p','原件存在变化。可查阅历史，待核验后再保存。','warn'));
    if(d.project_id&&d.version===d.latest)box.append(action(d.archived?'恢复项目':'归档项目',async()=>{
       await tool('project_snapshot_archive',{project_id:d.project_id,expected_version:d.version,archived:!d.archived,idempotency_key:crypto.randomUUID()});
       $('modal').close();archived=!d.archived;await fetchData({project_id:d.project_id})
    }));
    modal('工程项目 · 固定算例与参照',box,node('p','保存不会提交任务。旧版本保留原始数值、清单标识和诊断规则。','minor'))
 }
 function references(){
   const s=structuredClone(current.selection),box=node('div',null,'revisionForm');
   const list=current.rows;
   for(const [vid,ids] of Object.entries(s.schemes)){
      const rows=list.filter(r=>r.vehicle_id===vid);
      const keys=[...new Set(['stock',s.references[vid],...ids])];
      const labels=keys.map(k=>[k,k==='stock'?'原车':(rows.find(r=>r.scheme_id===k)?.scheme||Object.values(current.runs).find(x=>x.scheme_id===k)?.scheme||'参照')+' · '+k.slice(0,8)]);
      box.append(node('b',rows[0]?.vehicle||vid),options(labels,s.references[vid],k=>{s.references[vid]=k},vid+' 参照'))
   }
   box.append(action('应用逐车参照',()=>{$('modal').close();s.mode='fixed';return fetchData(s,true)},'black'));
   modal('逐车指定参照',box)
 }
 function ordering(){
    const d=current,s=structuredClone(d.selection),box=node('div',null,'revisionForm');
    function draw(){
      box.replaceChildren();
      for(const [v,list] of Object.entries(s.schemes)){
        box.append(node('b',d.rows.find(r=>r.vehicle_id===v)?.vehicle||v));
        for(const [i,k] of list.entries()){
          const r=d.rows.find(r=>r.vehicle_id===v&&r.scheme_id===k);
          const tr=add(node('div',null,'revRow'),node('span',(i+1)+'　'+r.scheme+' · '+k.slice(0,6)),node('div',null,'space'));
          for(const [x,n] of [['↑',-1],['↓',1]])if(list[i+n])tr.append(action(x,()=>{[list[i+n],list[i]]=[k,list[i+n]];draw()}));
          box.append(tr)
        }
      }
      box.append(action('按此顺序逐级对比',()=>{$('modal').close();s.mode='previous';return fetchData(s,true)},'black'))
    }
    draw();modal('每辆车单独排序，第一项为起点',box)
 }
 function render(){
   const m=main(),d=current;if(!m||!d||!enabled)return;
   const bar=node('div',null,'revRow'),switches=node('div',null,'revRow revSwitch');
   const pick=options([['','临时复盘'],...heads.map(h=>[h.project_id,h.name+' · v'+h.version])],d.project_id||'',id=>id?fetchData({project_id:id}):launch(),'工程项目');
   pick.id='revPick';if(pick.selectedIndex<0)pick.selectedIndex=0;
   bar.append(action('‹ 对比',leave),pick);
   if(d.project_id)bar.append(options(Array.from({length:d.latest},(_,i)=>[i+1,'v'+(i+1)]),d.version,n=>fetchData({project_id:d.project_id,version:+n}),'项目版本'));
   bar.append(action(archived?'全部项目':'归档',async()=>{archived=!archived;heads=(await tool('project_snapshot_list',{archived})).items;render()}),
     node('div',null,'space'),
     action('保存 / 管理',settings,'revPrimary'));
   const mode=options([['previous','逐级对比'],['stock','全部对原车'],['fixed','指定参照']],d.selection.mode,v=>fetchData({...d.selection,mode:v},true),'复盘参照');
   const stats=[['已有结果',d.available],['缺项',d.missing],['可对比',d.comparable]];
   $('projectFacts')?.replaceChildren(desk.facts(stats));
   const exports=$('projectFiles');exports?.replaceChildren();
   switches.append(mode,action('逐车指定',references),action('排序',ordering),action(expanded?'显示增量':'显示绝对值',()=>{expanded=!expanded;render()}),
     node('b',d.available+' 已有 · '+d.missing+' 缺项 · '+d.comparable+' 可对比'),node('div',null,'space'));
   if(d.project_id){
     for(const format of ['html','csv','json']){
       const button=action(format==='html'?'工程报告':format.toUpperCase(),async()=>{
        const file=await tool('project_report',{project_id:d.project_id,version:d.version,format});
        const link=node('a');link.href=file.url;link.download=file.name;link.click()
       });
       button.disabled=!!d.dirty;(exports||switches).append(button)
     }
   }
   const scroller=node('div',null,'revScroll');scroller.id='revScroll';
   const columns=['车型 / 方案','km/h','参照',...values.map(v=>(expanded?'':'Δ')+v[1].replace('总下压力','总下压')+' N'),'状态','证据'];
   const body=[],groups=new Map();
   const rank=r=>r.state==='可比较'?0:r.diagnostic?1:r.candidate?2:3;
   for(const row of [...d.rows].sort((a,b)=>rank(a)-rank(b))){
     const a=byId(d,row.reference),b=byId(d,row.candidate),diag=row.diagnostic,delta=diag?.delta;
     const available=a&&b&&a!==b&&!d.unavailable?.some(x=>x===a.run_id||x===b.run_id);
     const state=d.unavailable?.some(x=>x===row.reference||x===row.candidate)?'历史留存':row.state==='可比较'?(diag?.notices.length?'诊断提示':'趋势参考'):row.state;
     const title=action(row.vehicle.split(' (')[0]+' · '+row.scheme+(d.rows.some(t=>t.vehicle_id===row.vehicle_id&&t.scheme===row.scheme&&t.scheme_id!==row.scheme_id)?' / '+row.scheme_id.slice(0,6):''),()=>{
        const box=node('section',null,'qaDetail');
        box.append(node('p',row.vehicle+' · '+row.speed_kmh+' km/h · '+row.state),node('p','A　'+(row.reference||'—')+'　B　'+(row.candidate||'—'),'minor'),
          table(['指标','参照 A','候选 B','Δ'],[...values,['Cd','Cd'],['CdA','CdA m²'],['power_W','功率 W']].map(([k,label])=>[label,num(a?.values[k],4),num(b?.values[k],4),sign(delta?.[k])])),
          node('p',row.changes.join(' · ')||'无可比的参数变化'),node('p','仅描述整套装配的变化，无法分离单件独立受力。','minor'));
        if(diag)box.append(diagnosis(diag,true));
        if(!a||!b){
          const note=node('p','缺项不插值，不代用其他速度结果。','minor');
          box.append(note,action('只读估算缺项',async()=>{
             const v=row.vehicle_id;
             const plan=await tool('fleet_matrix',{vehicle_ids:[v],schemes:{[v]:[row.scheme_id]},references:{[v]:row.reference_scheme},speeds_kmh:[row.speed_kmh],preview_budget:true});
             const x=plan.budget;
             note.textContent='当前目录 · 按 CPU 预检，含必要基线。新算 '+x.new+' 项，队列共享 '+x.shared+' 项，缓存 '+x.cached+' 项。未提交计算。'
          }))
        }
        if(b)box.append(node('p',b.quality+' · '+b.profile_id+' · '+b.backend,'warn'),node('code',b.manifest));
        modal('方案复盘 · 证据',box)
     },'revLink');
     const short=title.textContent.slice(row.vehicle.split(' (')[0].length+3);
     title.replaceChildren(node('b',row.vehicle.split(' (')[0]),node('span',short));
     title.title=row.vehicle+' · '+short+' · '+row.scheme_id;
     const car=groups.get(row.vehicle_id)||{name:row.vehicle,plans:new Set(),speeds:new Set(),results:0,missing:0,comparable:0};
     car.plans.add(row.scheme_id);car.speeds.add(row.speed_kmh);
     if(row.candidate)car.results++;else car.missing++;
     if(row.state==='可比较')car.comparable++;
     groups.set(row.vehicle_id,car);
     const pair=d.selection.view?.pairs?.[row.reference+'|'+row.candidate];
     const inspect=available?action(pair?'已固定 ↗':'A/B ↗',()=>{savedScroll=scroller.scrollTop;return engineeringUI.select([a.run_id,b.run_id],!!pair?.diff,pair)}):node('span','—');
     body.push([title,row.speed_kmh,a?.scheme||'—',...values.map(([k])=>expanded?num(b?.values[k]):sign(delta?.[k])),
       diag?action(state,()=>title.click(),diag.notices.length?'revPrompt':'revLink'):node('span',state),inspect])
   }
   const grid=table(columns,body);
   for(const tr of grid.tBodies[0].rows)for(const [i,c] of [...tr.cells].entries())c.dataset.label=columns[i];
   scroller.append(grid);scroller.onscroll=()=>{savedScroll=scroller.scrollTop};
   const footer=node('div',null,'revFoot');
   if(d.project_id){
      const params=new URLSearchParams({tab:'projects',project:d.project_id,version:String(d.version)});
      history.replaceState(null,'','?'+params);
   }else if(new URLSearchParams(location.search).has('project'))history.replaceState(null,'','?tab=projects');
   footer.append(node('b',d.name+(d.archived?' · 已归档':'')+(d.dirty?' · 未保存':'')),node('span',expanded?'候选实算值':'Δ B − A · 点击方案查看分段与参数'),node('span','有警告，仅供趋势分析','warn'));
   if(d.unavailable?.length)footer.append(node('span',d.unavailable.length+' 份来源变化，仅供历史查阅','warn'));
   if(d.new_runs?.length)footer.append(action('发现 '+d.new_runs.length+' 份新结果 · 预览',async()=>{
      const next=await tool('study_review',{selection:{...d.selection,pins:[]}});
      const id=r=>[r.vehicle_id,r.scheme_id,r.speed_kmh].join('/');
      const after=new Map(next.rows.map(r=>[id(r),r]));
      const changes=d.rows.filter(r=>{const t=after.get(id(r));return t&&(t.reference!==r.reference||t.candidate!==r.candidate)});
      const box=node('div',null,'qaDetail');
      for(const row of changes){
         const t=after.get(id(row));
         box.append(node('b',row.vehicle+' · '+row.scheme+' · '+row.speed_kmh+' km/h'),
            node('p','参照 '+(row.reference||'空')+' → '+(t.reference||'空')+'　候选 '+(row.candidate||'空')+' → '+(t.candidate||'空')),
            node('p',t.diagnostic?.conclusion||t.state))
      }
      if(changes.length)box.append(action('载入新版草稿',()=>{$('modal').close();return fetchData(next.selection,true)},'black'));
      else box.append(node('p','当前默认选择与固定版本相同，其他可选记录 '+d.new_runs.join('、')));
      modal('对照新结果 · 保存前不会改变旧版本',box)
   }));
   if(d.notes)footer.append(node('span',d.notes));
   m.replaceChildren(bar,switches,scroller,footer);scroller.scrollTop=savedScroll;
   const recap=[...groups.values()].map(g=>[g.name,g.plans.size,g.speeds.size,g.results,g.missing,g.comparable]);
   desk.summaryFor('projects',desk.readout(['车型','方案','车速数','已有','缺项','可对比'],recap,d.name,[
      ['版本',d.project_id?'v'+d.version:'临时复盘'],['参照方式',mode.selectedOptions[0]?.textContent],['显示值',expanded?'候选实算值':'Δ B − A']
   ]))
 }
 function canPin(ids){
    return enabled&&current?.rows.some(r=>r.reference===ids[0]&&r.candidate===ids[1])
 }
 async function pin(ids,view){
   if(!canPin(ids))throw Error('请从项目复盘打开一组 A/B 视图');
   const d=current,key=ids.join('|'),pairs=d.selection.view.pairs??={};
   if(!pairs[key]&&Object.keys(pairs).length>=24)throw Error('一个项目版本最多固定 24 组视图');
   const wins=all('#viewer iframe');
   if(wins.length!==2||wins.some((f,i)=>f.dataset.id!==ids[i]||!f.contentWindow?.tunnel))throw Error('请等待两侧视图加载完成');
   const cameras=wins.map(f=>f.contentWindow.tunnel.camera());
   const images=await Promise.all(wins.map(async f=>(await post('/api/review-capture',{image:f.contentWindow.tunnel.capture()})).artifact_id));
   pairs[key]={...view,cameras,images};d.dirty=true;
   if(current===d&&tab==='engineering')return selectTab('fleetLab')
 }
 return {restore,launch,detach(){enabled=false;++serial},diagnosis,why,canPin,pin,active:()=>enabled}
})();
