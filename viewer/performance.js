'use strict';
const performanceUI=(()=>{
 const cols=[['down_N','整车下压力','N'],['front_down_N','前轴下压力','N'],['rear_down_N','后轴下压力','N'],
   ['drag_N','风阻','N'],['balance_pct','前轴空力占比','%'],['drag_W','阻力功率','kW'],['Cd','整车纵向 Cd',''],['CdA','纵向 CdA','m²']];
 const lateral=[['side_N','侧向力','N'],['drag_wind_N','沿来流阻力','N'],['yaw_Nm','偏航力矩','N·m'],['roll_Nm','侧倾力矩','N·m'],['Cd_wind','风轴 Cd',''],['CdA_wind','风轴 CdA','m²']];
 const posture=[['front_mm','前轴压缩','mm'],['rear_mm','后轴压缩','mm'],['pitch_deg','合成俯仰','°'],['yaw_deg','来流偏航','°'],['height_mm','车高变化','mm'],['q_Pa','动压','Pa']];
 const labels={stock:'无风道',off:'停机',extract:'主抽吸',curtain:'气幕',both:'联动'};
 const hasDevice=v=>v?.device!=null;
 const exact=p=>p.kind==='cfd'||p.kind==='proof';
 const fmt=(n,k,sign=false)=>n==null?'—':(sign&&n>0?'+':'')+(k.endsWith('_W')?n/1000:n).toFixed(k.startsWith('Cd')?5:k.endsWith('_W')?3:2);
 function menu(id,label,items){
   const s=node('select');s.id=id;s.ariaLabel=label;s.title=label;
   for(const [k,v] of items)option(s,k,v);return s
 }
 function ticks(raw,max){
   const arr=raw.trim().split(/[,，、;；\s]+/);
   if(arr.some(s=>!/^\d{1,3}(\.\d)?$/.test(s)||+s>max))throw Error('请输入 0–'+max+' km/h，最多一位小数，用逗号或空格分隔');
   const v=[...new Set(arr.map(Number))].sort((a,b)=>a-b);
   if(v.length>60)throw Error('每批最多 60 个车速');return v
 }
 function exportRows(data){
   const fields=[...cols.map(c=>c[0]),'pitch_Nm','fluid_W','electric_W',...lateral.map(c=>c[0])];
   const poseFields=[...posture.map(c=>c[0]),'min_body_mm','min_duct_mm','crosswind_ms','wind_ms','front_delta_mm','rear_delta_mm'];
   const rows=[['vehicle','kmh','role','scheme','source','anchor_kmh','ids','warning','config_group','reason',...fields,'ref_area_m2','density_kg_m3','dynamic_pressure_Pa','pose_source',...poseFields]];
   for(const r of data.rows){
     for(const [i,k] of ['a','b'].entries()){
       const p=r[k];
       rows.push([data.vehicle_id,r.speed_kmh,k.toUpperCase(),data.labels[i],p.label,p.anchors.join('|'),p.source_ids.join('|'),p.warning,p.group,p.limit||r.reason,...fields.map(f=>p.values?.[f]),p.area_m2,p.density_kg_m3,p.q_Pa,p.pose?(p.values?'CFD':'input'):'',...poseFields.map(f=>p.pose?.[f])])
     }
     if(r.delta)rows.push([data.vehicle_id,r.speed_kmh,'B-A','差值',r.a.label+' / '+r.b.label,'','',r.a.warning||r.b.warning,'','',...fields.map(f=>r.delta[f]),'','','','',...poseFields.map(f=>r.a.pose?.[f]!=null&&r.b.pose?.[f]!=null?r.b.pose[f]-r.a.pose[f]:null)])
   }
   const quote=x=>'"'+String(x??'').replaceAll('"','""')+'"';
   const link=node('a');link.download='performance-'+data.vehicle_id+'.csv';
   link.href=URL.createObjectURL(new Blob(['\ufeff'+rows.map(row=>row.map(quote).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 function drawChart(desc,data,container,select,focus){
   const [key,title,unit]=desc,rows=data.rows,last=rows.at(-1).speed_kmh||1;
   const board=node('div',null,'pfPlot'),read=node('b');
   board.dataset.metric=key;
   const label=action(title+(unit?' · '+unit:''),()=>focus(key));
   label.title='单独查看或返回同组曲线';label.setAttribute('aria-pressed','false');
   const readA=node('span',null,'pfa'),readB=node('span',null,'pfb');
   read.append(readA,readB);
   board.append(add(node('div',null,'pfLine'),label,read));container.append(board);
   const svg=(tag,attr,t)=>{
     const e=document.createElementNS('http://www.w3.org/2000/svg',tag);
     Object.entries(attr).forEach(([k,v])=>e.setAttribute(k,v));if(t!=null)e.textContent=t;return e
   };
   const g=svg('svg',{viewBox:'0 0 340 132',role:'img','aria-label':title+'随车速变化，横轴为 km/h'});
   const isPose=posture.some(c=>key===c[0]);
   const value=p=>isPose?p?.pose?.[key]:p?.values?.[key];
   const ts=rows.flatMap(r=>[value(r.a),value(r.b)]).filter(Number.isFinite);
   if(!ts.length){
     board.append(node('div',key==='balance_pct'&&rows.some(r=>r.b.values)?'存在升力或总下压力过小':'缺少可用工况','pfEmpty'));
     return ()=>{}
   }
   const low=Math.min(...ts),high=Math.max(...ts),coef=key.startsWith('Cd');
   const pad=coef?Math.max(.00015,(high-low)*.12):0;
   let lo=coef?low-pad:Math.min(0,low),hi=coef?high+pad:Math.max(0,high);
   if(lo===hi){lo-=1;hi+=1}
   const x=v=>60+261*v/last,y=v=>10+(hi-v)*94/(hi-lo);
   // Pick a readable interval. Keep the zero gridline, even near an end of the range.
   const unitFactor=key.endsWith('_W')?1000:1;
   const raw=(hi-lo)/3.6,base=10**Math.floor(Math.log10(raw));
   const step=base*([1,2,2.5,5,10].find(n=>n*base>=raw)||10);
   const digits=Math.max(0,Math.min(6,1-Math.floor(Math.log10(step/unitFactor))));
   for(let i=Math.ceil(lo/step-1e-9);i<=Math.floor(hi/step+1e-9);i++){
      const v=i*step;
      g.append(svg('line',{x1:60,x2:321,y1:y(v),y2:y(v),class:i?'pfGrid':'pfZero'}),
        svg('text',{x:54,y:y(v)+4,'text-anchor':'end'},+(v/unitFactor).toFixed(digits)))
   }
   for(let i=0;i<=4;i++){
      const tick=last*i/4;
      g.append(svg('line',{x1:x(tick),x2:x(tick),y1:10,y2:104,class:'pfGuide'}),
         svg('text',{x:x(tick),y:125,'text-anchor':'middle'},+tick.toFixed(1)))
   }
   const mark=svg('line',{y1:6,y2:108,class:'pfMark'});g.append(mark);
   const probes=[],anchors=new Set();
   for(const k of ['a','b']){
     const layer=svg('g',{class:'pf'+k});g.append(layer);
     let prev,segments='';
     for(const r of rows){
        const p=r[k],v=value(p);
        if(!Number.isFinite(v)){prev=null;continue}
        const s=x(r.speed_kmh)+','+y(v);
        const continuous=prev&&(isPose||p.group===prev.group)&&(p.kind!=='square'||prev.kind!=='square'||p.source_ids[0]===prev.source_ids[0]);
        segments+=(continuous?'L':'M')+s;prev=p
     }
     if(segments)layer.append(svg('path',{d:segments,fill:'none','stroke-width':1.9,'stroke-dasharray':'5 3'}));
     for(const r of rows){
       const p=r[k],v=value(p);if(!Number.isFinite(v)||!exact(p))continue;
       const dot=svg('circle',{cx:x(r.speed_kmh),cy:y(v),r:k==='a'?4.2:2.9});
       dot.append(svg('title',{},p.label+' · '+r.speed_kmh+' km/h · '+fmt(v,key)+' '+unit));layer.append(dot);
       anchors.add(r.speed_kmh)
     }
     const probe=svg('circle',{r:3.2,fill:'var(--paper)','stroke-width':1.8});
     layer.append(probe);probes.push(probe)
   }
   board.append(g);
   const move=e=>{
      const matrix=g.getScreenCTM();if(!matrix)return;
      const px=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse()).x;
      let speed=(px-60)/261*last,dist=4;
      for(const v of anchors)if(Math.abs(px-x(v))<dist){dist=Math.abs(px-x(v));speed=v}
      select(speed)
   };
   g.onpointerdown=e=>{g.setPointerCapture(e.pointerId);move(e)};
   g.onpointermove=e=>{if(g.hasPointerCapture(e.pointerId)&&e.buttons===1)move(e)};
   return r=>{
     mark.setAttribute('x1',x(r.speed_kmh));mark.setAttribute('x2',x(r.speed_kmh));
     for(const [i,p] of [r.a,r.b].entries()){
       const v=value(p),probe=probes[i];
       probe.style.display=Number.isFinite(v)&&!exact(p)?'':'none';
       if(Number.isFinite(v)){probe.setAttribute('cx',x(r.speed_kmh));probe.setAttribute('cy',y(v))}
       const text=(i?'B ':'A ')+fmt(v,key);
       (i?readB:readA).textContent=text
     }
   }
 }
 async function mount(opts={}){
   const root=$('speeds'),vid=vehicleOf(active).vehicle_id,page=node('div',null,'pfPage');
   desk.speedView('batch');root.replaceChildren(page);root.scrollTop=0;
   const valid=()=>tab==='speeds'&&page.isConnected&&vehicleOf(active)?.vehicle_id===vid;
   page.textContent='加载可用算例…';
   const meta=await tool('performance_options',{vehicle_id:vid});
   if(!valid())return;
   const copyDraft=structuredClone(draft),off=[...disabledParts];
   const fit=Object.keys(copyDraft).filter(k=>!off.includes(k)).map(k=>templates[garageUI.base(k)]?.name||k);
   let state=opts.device||{};
   if(!opts.device)try{state=JSON.parse(localStorage.getItem('xunaero.device.'+vid))||{}}catch{}
   const allRuns=meta.runs.map(x=>[x.id,x.name+' · '+x.id.slice(-4)]);
   const planMenu=menu('pfKit','目标方案',[['draft','当前草稿 · '+(fit.join(' + ')||'原车')],['stock','原车'],...allRuns]);
   const refMenu=menu('pfRef','参照方案',[['','原车'],...allRuns.filter(([id])=>meta.runs.find(x=>x.id===id).referenceable)]);
   const modeMenu=menu('pfMode','试验类型',[['road','常规风洞'],['active','联合风道'],...meta.proofs.map(x=>[x.id,x.name]),...meta.batches.map(x=>[x.batch_id,'批次 '+x.batch_id.slice(-5)+' · '+x.config.speeds_kmh.length+' 速'])]);
   const phase=menu('pfState','目标风机状态',Object.entries(labels));
   const against=menu('pfAgainst','对照方式',[['stock','对比无风道'],['off','同装配停机'],['extract','同装配主抽吸'],['curtain','同装配气幕'],['both','同装配联动']]);
   const fusion=menu('pfFusion','显示数据',[['yes','实算＋估算'],['no','仅实算']]);
   const input=node('input');input.id='pfSpeeds';input.ariaLabel='待求解车速 km/h';input.value='60, 90, 108, 120, 150';
   const query=action('CFD 预检',preview,'black');query.id='pfPlan';
   const readout=node('div',null,'pfRead'),charts=node('div',null,'pfCharts'),hint=node('div',null,'pfHint'),summary=node('div',null,'pfSummary');
   const history=node('div',null,'pfHistory'),speed=node('input');speed.type='range';speed.id='pfSpeed';speed.ariaLabel='性能车速';
   const vbox=node('input');vbox.type='number';vbox.step='0.1';vbox.min='0';vbox.id='pfAt';vbox.ariaLabel='查看车速 km/h';
   const head=node('div',null,'pfBar'),tools=node('div',null,'pfBar');
   const sampleInfo=node('div',null,'pfInfo'),open=action('查看实算',inspect);open.id='pfInspect';
   const save=action('导出 CSV',()=>exportRows(data));save.id='pfCSV';
   const form=add(node('div',null,'pfBar pfControls'),node('b','CFD 车速'),input,node('span','km/h'),action('加入当前车速',()=>{
      const current=ticks(input.value.trim()||String(speedNow),max());
      input.value=[...new Set([...current,speedNow])].sort((a,b)=>a-b).join(', ')
   }),query,action('任务中心',()=>selectTab('jobs')));
   const jump=action('风道设置',()=>{selectTab('parts');$('deviceOpen')?.click()});
   const detail=node('div',null,'pfTable');
   const ride=rideUI.create(meta,opts.ride,()=>{updateControls();load()});
   const sidebar=add(node('div',null,'pfScrub'),vbox,node('b','km/h'),speed,open);
   head.append(action('‹ 车速批次',()=>speedUI.init()),save);
   tools.append(node('b','A'),refMenu,against,node('b','B'),planMenu,phase,jump);
   const options=add(node('div',null,'pfBar'),modeMenu,fusion,ride.btn);
   form.hidden=false;
   page.replaceChildren(head,sidebar,sampleInfo,history,charts,detail);
   const points=node('div',null,'pfPointsDock');
   desk.speedView('performance',[options,tools,ride.box,form],add(node('div',null,'perfReport'),readout,summary,hint),points);
   if(opts.ride)desk.collapseSide(false,false);
   let data=null,seq=0,painters=[],speedNow=state.speed_kmh||108,saved=null,proof=null,cfg=null;
   modeMenu.value=opts.proof&&meta.proofs.some(x=>x.id===opts.proof)?opts.proof:opts.device?'active':'road';
   if(!opts.device&&allRuns.some(([id])=>id===active)&&!fit.length)planMenu.value=active;
   phase.value=state.state||'both';against.value=opts.device&&phase.value!=='off'&&phase.value!=='stock'?'off':'stock';
   const max=()=>modeMenu.value==='road'||saved&&!saved.config.device?240:200;
   function config(){
     if(proof)return {vehicle_id:vid,parts:{},proof_id:proof.id};
     if(saved){const {backend,speeds_kmh,...c}=saved.config;return c}
     const kit=meta.runs.find(r=>r.id===planMenu.value),custom=planMenu.value==='draft',joint=modeMenu.value==='active';
     const dev={...state,state:phase.value};delete dev.layered;delete dev.parts;delete dev.road_only;delete dev.ride;
     return {vehicle_id:vid,parts:custom?copyDraft:kit?.parts||{},disabled:custom?off:[],device:joint?dev:null,conditions:ride.read(),
       reference:joint&&against.value!=='stock'?'':refMenu.value,ref_state:joint?against.value:'stock'}
   }
   function updateControls(){
     proof=meta.proofs.find(p=>p.id===modeMenu.value);saved=meta.batches.find(b=>b.batch_id===modeMenu.value);
     const frozen=!!(proof||saved),joint=modeMenu.value==='active';
     ride.freeze(frozen,saved?.config.conditions);
     fusion.hidden=(!frozen&&ride.btn.getAttribute('aria-pressed')==='true')||!!saved?.config.conditions;
     tools.hidden=form.hidden=frozen;
     refMenu.disabled=joint&&against.value!=='stock';
     phase.hidden=against.hidden=jump.hidden=!joint;
     query.disabled=frozen;vbox.max=max();speed.max=max();speed.min=0;speed.step=1;
     if(proof)speedNow=proof.speed_kmh;
     if(saved)speedNow=saved.config.speeds_kmh[0];
     for(const o of against.options)o.disabled=o.value!=='stock'&&o.value===phase.value;
     if(joint&&phase.value===against.value){against.value='stock';refMenu.disabled=false}
     if(!frozen)history.replaceChildren()
   }
   function pointsTable(d){
      const wrap=node('div',null,'pfPoints'),table=node('table');
      const seen=new Set();
      const head=['车速 km/h','方案','来源','整车 N','前轴 N','后轴 N','风阻 N','前轴 %','阻力 kW','纵向 Cd','CdA m²','算例'];
      table.append(add(node('thead'),add(node('tr'),...head.map(s=>node('th',s)))));
      const body=node('tbody');table.append(body);
      for(const row of d.rows)for(const [i,k] of ['a','b'].entries()){
         const p=row[k];if(!exact(p))continue;
         const tag=p.source_ids[0],signature=tag+d.labels[i];
         if(seen.has(signature))continue;seen.add(signature);
         const b=action(row.speed_kmh,()=>{locate(row.speed_kmh);root.scrollTop=0});
         const fields=cols.map(([key])=>node('td',fmt(p.values[key],key)));
         body.append(add(node('tr'),add(node('td'),b),node('td',d.labels[i],i?'pfb':'pfa'),node('td',p.label+(p.warning?' · 警告':'')),...fields,node('td',tag)))
      }
      if(seen.size)wrap.append(table);else wrap.append(node('p','当前方案暂无实算点。','minor'));
      return wrap
   }
   const groupBar=node('div',null,'pfGroups');groupBar.setAttribute('aria-label','选择性能指标');
   head.classList.add('pfNavigation');save.before(groupBar);
   let currentGroup='',enlarged='',metrics=[],shown=[];
   function groupCharts(measures){
     metrics=measures;
     const options=[
       ['载荷与阻力',cols.slice(0,4)],['平衡与效率',cols.slice(4)],['车身姿态',posture],['侧风',lateral],
       ['风机',measures.filter(([key])=>['fluid_W','electric_W'].includes(key))]
     ].filter(([,arr])=>arr.some(c=>measures.includes(c)));
     if(options.length>1)options.push(['全部',measures]);
     if(!options.some(([name])=>name===currentGroup))currentGroup=options[0][0];
     if(data.conditions&&posture.some(c=>measures.includes(c))&&!cols.some(c=>measures.includes(c)))currentGroup='车身姿态';
     groupBar.replaceChildren();enlarged='';
     function change(name,key=''){
       currentGroup=name;enlarged=key;
       const picked=options.find(([title])=>title===name)[1];
       shown=key?metrics.filter(c=>c[0]===key):picked;
       for(const b of groupBar.children)b.setAttribute('aria-pressed',String(b.textContent===name&&!key));
       for(const graph of charts.children){
          graph.hidden=!shown.some(c=>c[0]===graph.dataset.metric);
          graph.querySelector('button').setAttribute('aria-pressed',String(!!key&&!graph.hidden))
       }
       charts.classList.toggle('singlePlot',!!key);
       root.scrollTop=0
     }
     for(const [name] of options)groupBar.append(action(name,()=>{change(name);readout.scrollLeft=0;locate(speedNow)}));
     const focus=key=>{change(currentGroup,enlarged===key?'':key);readout.scrollLeft=0;locate(speedNow)};
     painters=metrics.map(c=>drawChart(c,data,charts,locate,focus));
     change(currentGroup)
   }
   function readings(r,pair){
     const fields=[...shown,...metrics.filter(m=>!shown.includes(m))];
     const header=add(node('tr'),node('th',r.speed_kmh+' km/h'));
     const refRow=add(node('tr'),node('th','A  参照'));
     const current=add(node('tr'),node('th','B  当前'));
     const diff=add(node('tr',null,'pfDelta'),node('th','Δ  B − A'));
     const val=(p,k)=>p.values?.[k]??p.pose?.[k];
     for(const [k,name,unit] of fields){
       const short=({down_N:'整车',front_down_N:'前轴',rear_down_N:'后轴',drag_N:'风阻'})[k];
       const title=node('th');title.title=name+' '+unit;
       title.append(node('span',name,'fullMetric'));
       if(short)title.append(node('span',short,'shortMetric'));
       if(unit)title.append(' ',node('small',unit));
       header.append(title);
       const a=val(r.a,k),b=val(r.b,k),pose=posture.some(c=>c[0]===k);
       const delta=pose&&Number.isFinite(a)&&Number.isFinite(b)?b-a:r.delta?.[k];
       refRow.append(node('td',fmt(a,k)));current.append(node('td',fmt(b,k)));
       const cell=node('td',fmt(delta,k,true));
       if(delta)cell.dataset.sign=delta>0?'plus':'minus';
       if(k==='balance_pct')cell.title='前轴占比的变化以百分点表示';
       diff.append(cell)
     }
     const table=add(node('table'),add(node('thead'),header),add(node('tbody'),...(pair?[refRow,current,diff]:[current])));
     table.setAttribute('aria-label','当前车速的性能明细');
     const scroll=readout.scrollLeft;
     readout.replaceChildren(table);readout.scrollLeft=scroll
   }
   function locate(wanted){
     if(!data)return;
     const r=data.rows.reduce((a,b)=>Math.abs(wanted-a.speed_kmh)<=Math.abs(wanted-b.speed_kmh)?a:b);
     speedNow=r.speed_kmh;vbox.value=speedNow;speed.value=Math.round(speedNow);
     for(const tr of points.querySelectorAll('tbody tr'))tr.classList.toggle('pfSelected',+tr.cells[0].textContent===speedNow);
     for(const draw of painters)draw(r);
     ride.show(r,data);
     speed.setAttribute('aria-valuetext',speedNow+' km/h');
     const pair=!!cfg.conditions||hasDevice(cfg)||proof||data.labels[0]!==data.labels[1]||JSON.stringify(data.parts[0])!==JSON.stringify(data.parts[1]);
     readings(r,pair);
     const channel=p=>p.label+(p.anchors.length?' ('+p.anchors.join(' / ')+')':'');
     open.disabled=!exact(r.b)&&!exact(r.a);
     open.textContent=exact(r.a)&&!exact(r.b)?'查看 A 实算':'查看实算';
     summary.textContent=(pair?'A '+channel(r.a)+'　':'')+'B '+channel(r.b)+'　'+(r.reason||'')+
       (r.b.values?.balance_pct==null&&r.b.values?'　存在升力或下压力不足 1 N，占比留空。':'')+
       (r.a.warning||r.b.warning?'　仅供趋势分析。':'');
     const info=[];
     if(data.conditions?.reference)info.push('A/B 工况独立，差值反映设置的综合影响');
     if(r.b.values?.down_N<0)info.push('整车净升力 '+fmt(-r.b.values.down_N,'down_N')+' N');
     if(r.b.values?.front_down_N<0)info.push('前轴仍有升力');
     if(r.b.values?.rear_down_N<0)info.push('后轴仍有升力');
     if(r.b.values&&data.configs&&!data.configs[1].road_only)info.push('流体 '+fmt(r.b.values.fluid_W,'fluid_W')+' kW · 电功率 '+fmt(r.b.values.electric_W,'electric_W')+' kW');
     if(r.delta&&pair&&Number.isFinite(r.delta.balance_pct))info.push('占比变化单位为百分点');
     if(data.conditions&&!r.a.values&&!r.b.values)summary.textContent='仅有姿态输入，暂无载荷结果。';
     if(!r.b.values)info.push(data.conditions?'当前为姿态预览。气动力留空，未使用零姿态结果代替。':'此车速无可用结果。请查看已知实算点或单独预检 CFD。');
     if(r.a.limit||r.b.limit)info.push(r.a.limit||r.b.limit);
     if(r.b.values&&r.b.q_Pa===0)info.push('静止动压为零，系数无定义。');
     if(r.b.values&&r.b.q_Pa>0)info.push('参考面积 '+r.b.area_m2.toFixed(5)+' m² · 动压 '+r.b.q_Pa.toFixed(1)+' Pa');
     hint.textContent=info.join('　');
     if(!data.configs&&exact(r.b)){
       const show=action('阻力分解 ↗',()=>dragUI.open(r.b.source_ids[0],exact(r.a)&&!r.reason?r.a.source_ids[0]:''));
       show.id='pfDrag';hint.append('　',show,' ',action('分区与效率 ↗',()=>regionUI.open(r.b.source_ids[0],exact(r.a)&&!r.reason?r.a.source_ids[0]:'','loads3d')))
     }
     if(speedUI.scene()&&!r.b.source_ids.includes(speedUI.scene().ids.at(-1)))speedUI.resetView()
   }
   async function load(wanted=speedNow){
     const ticket=++seq;
     speedUI.resetView();
     data=null;groupBar.replaceChildren();painters=[];open.disabled=save.disabled=query.disabled=true;
     ride.clear();detail.replaceChildren();points.textContent='正在读取实算点…';
     try{cfg=config()}catch(e){
        for(const part of [readout,sampleInfo,hint,charts])part.replaceChildren();
        points.textContent=summary.textContent=e.message;return
     }
     const targets=Array.from({length:max()+1},(_,i)=>i);
     targets.push(Math.min(max(),wanted),...saved?.config.speeds_kmh||[]);
     charts.replaceChildren();summary.textContent='读取同配置 CFD 数据…';readout.replaceChildren();hint.replaceChildren();sampleInfo.replaceChildren();
     try{
       const d=await tool('performance_curve',{...cfg,speeds_kmh:targets,estimate:fusion.value==='yes'});
       const decimals=[...new Set(d.available.flat())].filter(v=>!targets.includes(v)).slice(0,320-targets.length);
       if(decimals.length&&valid()&&ticket===seq){
          const extra=await tool('performance_curve',{...cfg,speeds_kmh:decimals,estimate:fusion.value==='yes'});
          d.rows.push(...extra.rows);d.rows.sort((x,y)=>x.speed_kmh-y.speed_kmh)
       }
       if(!valid()||ticket!==seq)return;
       data=d;ride.commit();open.disabled=save.disabled=false;
       sampleInfo.append(node('b','A　'+d.labels[0],'pfa'),node('b','B　'+d.labels[1],'pfb'));
       const sources=add(node('span'),node('span',' ● 实算  '));
       const known=[...new Set(d.available.flat())].sort((a,b)=>a-b);
       for(const v of known)sources.append(action(v,()=>seek(v)));
       if(!known.length)sources.append('暂无');
       sampleInfo.append(sources,node('span',d.conditions?'虚线为输入姿态 · 载荷仅显示实算 · 正侧向力向右':'虚线为估算 · 横轴 km/h'));
       if(d.configs&&!d.configs[1].road_only){
          const p=d.configs[1];
          sampleInfo.append(node('span',p.length_mm+' × '+p.width_mm+' mm · 离地 '+p.gap_mm+' mm · '+p.fan_pa+' / '+p.jet_pa+' Pa · '+(proof?'独立验证 · 未收敛':'联合试验 · 禁止跨区间外推')));
       }
       if(d.rows.some(r=>r.a.warning&&exact(r.a)||r.b.warning&&exact(r.b)))sampleInfo.append(node('span','收敛或网格警告','warn'));
       const measures=d.conditions?[...posture]:[];
       if(!d.conditions||known.length){
          measures.push(...cols);
          if(d.conditions)measures.push(...lateral);
          if(d.configs&&!d.configs[1].road_only)measures.push(['fluid_W','风机流体功率','kW'],['electric_W','风机电功率','kW'])
       }
       groupCharts(measures);
       const desc=node('p',d.conditions?'姿态与风况仅改变预览数据。压力场与常规风洞分开保存。未达行程平衡的载荷只可在试验结果中查看。':'下压力向下为正。点击图名可放大，拖动曲线同步查看各车速的读数。仅实算点提供三维场。','minor');
       detail.replaceChildren(desc);points.replaceChildren(pointsTable(d));locate(wanted);
       if(saved)watchBatch(saved.batch_id,ticket)
     }catch(e){if(ticket===seq)points.textContent=summary.textContent=e.message}
     finally{if(ticket===seq)query.disabled=!!(proof||saved)}
   }
   async function seek(v){
      if(!Number.isFinite(v)||v<0||v>max())return locate(speedNow);
      if(data?.rows.some(r=>r.speed_kmh===v))return locate(v);
      return load(Math.round(v*10)/10)
   }
   async function watchBatch(id,ticket){
     if(!valid()||seq!==ticket)return;
     try{
       const b=await tool('performance_batch',{batch_id:id});
       if(!valid()||seq!==ticket)return;
       const old=history.dataset.batch===id?history.dataset.done:null;
       history.dataset.batch=id;history.dataset.done=b.done;
       history.replaceChildren(node('b','完成 '+b.done+'/'+b.total));
       for(const p of b.jobs)history.append(action((p.index?'B':'A')+' '+p.speed_kmh+' · '+(p.stage==='solving'?p.step+'/'+(p.total_steps||240):states[p.stage]||p.stage),async()=>{
         if(p.stage==='completed')return devices.report(p.job_id);
         const job=await tool('job_get',{job_id:p.job_id});return logs(job)
       }));
       if(old!=null&&+old!==b.done)return load();
       if(b.jobs.some(j=>!['completed','failed','interrupted','cancelled'].includes(j.stage)))setTimeout(()=>watchBatch(id,ticket),4500)
     }catch(e){if(seq===ticket)history.textContent=e.message}
   }
   function inspect(){
     const row=data.rows.find(r=>r.speed_kmh===speedNow),p=exact(row.b)?row.b:row.a;
     if(data.configs)return devices.report(p.source_ids[0]);

     const id=p.source_ids[0],name=data.labels[p===row.b?1:0];
     const compare=p===row.b&&exact(row.a)&&row.a.source_ids[0]!==id&&!row.reason;
     const ids=compare?[row.a.source_ids[0],id]:[id],labels={[id]:name+' · '+speedNow+' km/h'};
     if(compare)labels[ids[0]]=data.labels[0]+' · '+speedNow+' km/h';
     speedUI.showScene(ids,labels,id,speedNow,name,compare)
   }
   async function preview(){
     const args={...config(),speeds_kmh:ticks(input.value,max()),backend:modeMenu.value==='road'&&!cfg?.conditions?computeUI.backend():'cpu'};
     const n=seq;query.disabled=true;query.textContent='检查中…';
     try{
       const p=await tool('performance_plan',args);
       if(!valid()||n!==seq)return;
       const token=crypto.randomUUID(),ok=action('确认提交 '+p.counts.new+' 个工况',async()=>{
         if(!valid()||n!==seq)throw Error('选择已变，请重新检查');
         ok.disabled=true;
         try{
            const b=await tool('performance_submit',{...args,plan_id:p.plan_id,idempotency_key:token});
            $('modal').close();await refresh();
            if(!valid())return;
            if(b.study_id)return speedUI.openStudy(b);
            return speedUI.workbench({batch:b.batch_id})
         }finally{ok.disabled=false}
       },'black');ok.id='pfCommit';
       const facts=[node('p',meta.name+' · '+p.labels.join(' / ')),node('p',p.speeds_kmh.join('、')+' km/h · '+p.backend.toUpperCase()+(p.execution_text?' · '+p.execution_text:'')+' · 每轮 '+p.steps+' 步'),
         node('p','新算 '+p.counts.new+'　复用 '+p.counts.cached+'　共享 '+p.counts.shared+'　合计 '+p.total+' 个工况'),
         node('p',args.conditions?'各速度分别检查网格与轮拱间隙。姿态试验仅供筛选，不进入训练集。':p.cells?'各方案单元数 '+p.cells.join(' / ')+'。联合试验采用阶梯网格和固定压升，试验数据不进入训练集。':'按常规批次计算，含必要的同车原车参照。估算点不会作为实算复用。')];
       if(args.conditions)facts.push(rideUI.budget(p));
       if(p.counts.new||p.counts.shared)facts.push(ok);
       else facts.push(action('定位已有结果',()=>{$('modal').close();seek(p.speeds_kmh[0])}));
       modal('CFD 预检 · 尚未提交',...facts)
     }finally{query.disabled=false;query.textContent='CFD 预检'}
   }
   speed.oninput=()=>locate(+speed.value);vbox.onchange=()=>seek(vbox.valueAsNumber);
   for(const s of [modeMenu,phase,against,refMenu,planMenu,fusion])s.onchange=()=>{updateControls();load()};
   if(opts.batch&&meta.batches.some(b=>b.batch_id===opts.batch))modeMenu.value=opts.batch;
   if(modeMenu.value==='road')speedNow=108;

   if(opts.restore){
      for(const [id,value] of Object.entries(opts.restore)){
        const field=$(id);
        if(!field?.closest('#studyForm')||!field.matches('select,input,textarea'))continue;
        if(field.tagName==='SELECT'&&![...field.options].some(x=>x.value===value))continue;
        field.value=value
      }
      if(Number.isFinite(+opts.restore.pfAt))speedNow=+opts.restore.pfAt
   }
   updateControls();await load()
 }
 return {mount}
})();
