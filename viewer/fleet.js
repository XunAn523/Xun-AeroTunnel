'use strict';
// Selection is local. The only query made by the comparison panel is read-only.
const fleetUI=(()=>{
 const measures={front_down_N:'前轴下压力 N',rear_down_N:'后轴下压力 N',drag_N:'风阻 N',down_N:'总下压力 N',Cd:'Cd',CdA:'CdA m²',power_W:'阻力功率 W'};
 const palette=['#14699c','#b64b0d','#00836f','#78509b','#ab345c','#79801c','#474c6e','#9b6327','#335f4b','#667489'];
 const key=s=>s.vehicle_id+'/'+s.scheme_id;
 const metricDigits=k=>k.startsWith('Cd')?4:2;
 const name=s=>{
   const p=s.parameters||{};
   const id=s.scheme_id;
   if(id==='stock')return s.name;
   const same=data?.series.filter(t=>t.vehicle_id===s.vehicle_id&&t.name===s.name);
   if(same?.length<2)return s.name;
   const labels=[];
   for(const [part,values] of Object.entries(p))for(const [f,x] of Object.entries(values)){
      if(same.some(t=>t.parameters[part]?.[f]!==x)){
         const meta=templates[part]?.parameters?.[f];
         if(meta&&typeof x==='number')labels.push(meta.label+x+meta.unit)
      }
   }
   return s.name+' · '+(labels.slice(0,1).join('')||id.slice(0,4))
 };
 let inspected=null,data,version=0,selected=new Set(),speeds=new Set(),references={},pins={},metric='front_down_N',view='chart',relative=false,first=true;
 const visible=()=>data.series.filter(s=>selected.has(key(s)));
 const cols=()=>data.speeds_kmh.filter(x=>speeds.has(x));
 const points=s=>s.points.filter(p=>speeds.has(p.speed_kmh));
 const color=s=>{
    const i=data.series.indexOf(s)%palette.length;
    return 'var(--series-'+i+', '+palette[i]+')'
 };
 const refFor=s=>data.series.find(a=>a.vehicle_id===s.vehicle_id&&a.scheme_id===s.reference);
 const unitValue=(p,k)=>relative?p.delta?.[k]:p.run?.values[k];
 function select(items,value,label,fn){
   const el=node('select');el.ariaLabel=label;
   for(const [k,v] of items)option(el,k,v);
   el.value=value;el.onchange=()=>fn(el.value);return el
 }
 function mark(s){const i=node('i');i.style.background=color(s);return i}
 function check(set,value,caption,swatch){
   const input=node('input');input.type='checkbox';input.checked=set.has(value);
   input.onchange=()=>{input.checked?set.add(value):set.delete(value);paint()};
   const el=add(node('label'),input);if(swatch)el.append(swatch);
   el.append(node('span',caption));return el
 }
 async function open(extra=[]){
   const ticket=++version;
   const root=$('fleetLab');
   if(!data)root.replaceChildren(node('p','正在读取已发布算例…','minor'));
   const params={references,pins:Object.values(pins)};
   if(extra.length)params.speeds_kmh=extra;
   const d=await tool('fleet_matrix',params);
   if(tab!=='fleetLab'||ticket!==version)return;
   data=d;
   if(first){
     first=false;selected=new Set(d.series.filter(s=>s.scheme_id==='stock').map(key));
     speeds=new Set(d.speeds_kmh)
   }
   const before=q('.flOptions')?.scrollTop||0;
   speeds=new Set([...speeds].filter(t=>d.speeds_kmh.includes(t)));
   if(!speeds.size)speeds=new Set(d.speeds_kmh);
   const menu=node('div',null,'flOptions'),right=node('div',null,'flMain');
   const filter=add(node('div',null,'flFlex'),node('b','车型与方案'),action('全选',()=>{selected=new Set(data.series.map(key));open(data.speeds_kmh)}),action('原车',()=>{selected=new Set(data.series.filter(s=>s.scheme_id==='stock').map(key));open(data.speeds_kmh)}));
   menu.append(filter);
   for(const car of data.vehicles){
      const vid=car.vehicle_id;
      const section=node('section');
      const subset=data.series.filter(s=>s.vehicle_id===vid);
      const master=node('input');master.type='checkbox';
      const reflect=()=>{
        const n=subset.filter(s=>selected.has(key(s))).length;
        master.checked=n===subset.length;
        master.indeterminate=!!n&&n<subset.length
      };
      reflect();
      master.onchange=()=>{
        for(const s of subset)master.checked?selected.add(key(s)):selected.delete(key(s));
        for(const el of section.querySelectorAll('input'))el.checked=master.checked;
        paint()
      };
      section.append(add(node('label'),master,node('strong',car.name)));
      for(const s of subset){
        const row=check(selected,key(s),name(s),mark(s));
        row.title=JSON.stringify(s.parameters);row.addEventListener('change',reflect);section.append(row)
      }
      const choice=select(car.schemes.map(s=>[s.scheme_id,name({...s,vehicle_id:vid})]),car.reference,car.name+' 参照',v=>{
         references[vid]=v;open(data.speeds_kmh).catch(showError)
      });
      section.append(add(node('div',null,'flFlex'),node('small','参照'),choice));
      menu.append(section)
   }
   menu.append(node('div',null,'flActions'));
   root.replaceChildren(menu,right);desk.fleetFilter(menu);menu.scrollTop=before;
   if(!reviewUI.restore())paint()
 }
 function inspect(s,p){
   if(!p.run)return;
   const r=p.run,match=refFor(s)?.points.find(x=>x.speed_kmh===p.speed_kmh)?.run;
   const both=match&&match.run_id!==r.run_id&&!p.reason;
   const rows=both?[match,r]:[r];
   const ids=rows.map(row=>row.run_id),labels={};
   rows.forEach((row,i)=>labels[row.run_id]=(both?(i?'B · ':'A · '):'')+row.name+' · '+row.speed_kmh+' km/h');
   inspected=r;
   speedUI.showScene(ids,labels,r.run_id,r.speed_kmh,r.scheme,true);
   drawFleet();
   const detail=node('div',null,'flPoint');
   desk.summaryFor('fleetLab',detail);desk.showData('info');
   detail.replaceChildren(node('b',r.vehicle+' · '+name(s)+' · '+p.speed_kmh+' km/h'),
      node('span','前轴 '+signed(r.values.front_down_N)+' N　后轴 '+signed(r.values.rear_down_N)+' N　风阻 '+fmt(r.values.drag_N)+' N'),
      action('核验与来源 ↗',()=>source(s,p)),action('返回对比',()=>{desk.resumeFleet();paint()}));
   if(both)detail.append(reviewUI.why(p.diagnostic),action('压力差与报告',()=>engineeringUI.select(ids)));
   if(both&&p.delta)detail.append(node('small','相对参照 · 前轴 '+signed(p.delta.front_down_N)+' N　后轴 '+signed(p.delta.rear_down_N)+' N　风阻 '+signed(p.delta.drag_N)+' N'));
   if(r.warning)detail.append(node('small','有质量警告','flWarning'));
 }
 function source(s,p){
    const r=p.run,info=node('p','载荷来自已发布算例，未完成实车校准。','minor');
    modal('算例来源',node('b',r.name+' · '+p.speed_kmh+' km/h'),node('p',r.run_id+' · '+r.profile_id+' · '+r.backend.toUpperCase()),
       node('p','参考面积 '+fmt(r.area_m2,5)+' m² · 轴距 '+fmt(r.wheelbase_m,3)+' m · 动压 '+fmt(r.dynamic_pressure_Pa)+' Pa'),
       node('p','末 100 步 · '+r.quality+' · '+(p.reason||'同速参照 '+p.reference_id)),
       node('p','求解配置 '+(r.recipe||r.profile_id),'flHash'),node('p','清单 '+r.manifest,'flHash'),
       info,action('复核归档',async()=>{info.textContent='核验中…';const out=await tool('case_verify',{run_id:r.run_id});info.textContent=out.valid?'归档核验通过，数值质量警告仍保留。':'未通过'}))
 }
 const chartSizer=new ResizeObserver(entries=>{
    for(const {target} of entries)if(target.isConnected&&target.clientWidth>0&&target.querySelector('.flGraph')&&view==='chart'){
       const list=visible(),xs=cols();
       if(list.length&&xs.length)target.replaceChildren(graph(list,xs,target))
    }
 });
 function paint(){
   const main=q('#fleetLab .flMain');if(!main)return;
   const list=visible(),xs=cols();
   if(inspected&&speedUI.scene())speedUI.resetView();
   const bar=node('div',null,'flFlex flBar');
   desk.resumeFleet();
   const rev=action('项目复盘',()=>desk.projects(selection()),'revLaunch');rev.id='reviewProjects';
   const actions=q('#inspectTools .flActions');
   actions?.replaceChildren(action('缺项预检',budget),rev,action('导出 CSV',()=>download(false)),action('报告',()=>download(true)));
   for(const [id,label] of [['chart','曲线'],['loads','数据'],['grid','覆盖']]){
     const btn=action(label,()=>{view=id;paint()},id===view?'flOn':'');btn.ariaPressed=String(id===view);bar.append(btn)
   }
   bar.append(node('span',null,'space'),select(Object.entries(measures),metric,'气动指标',v=>{metric=v;paint()}),
     select([['value','实算值'],['delta','相对参照 Δ']],relative?'delta':'value','数据口径',v=>{relative=v==='delta';paint()}),
     action('刷新',()=>open(data.speeds_kmh)));
   const filters=add(node('div',null,'flFlex flSpeeds'),node('small','km/h'));
   for(const t of data.speeds_kmh)filters.append(check(speeds,t,String(t)));
   const custom=node('input');custom.placeholder='加车速';custom.type='number';custom.min='20';custom.max='240';custom.step='.1';custom.ariaLabel='查询其他车速';
   const addSpeed=async()=>{if(!custom.value||!custom.reportValidity())return;const v=custom.valueAsNumber;speeds.add(v);await open([...data.speeds_kmh,v])};
   custom.onkeydown=e=>{if(e.key==='Enter')addSpeed().catch(showError)};
   const available=list.flatMap(points).filter(p=>p.run).length;
   filters.append(custom,action('＋',addSpeed),node('span',null,'space'),node('b',available+' / '+list.length*xs.length+' 已有'));
   const body=node('div',null,'flBody');
   const note=node('div',null,'flFlex flInfo');note.id='flDetail';
   if(!xs.length||!list.length)body.append(node('p','请勾选至少一个方案和一档车速。','minor'));
   else{
     if(view==='chart')body.append(graph(list,xs));
     else body.append(table(list,xs));
     const diff=xs.some(x=>new Set(list.map(s=>s.points.find(p=>p.speed_kmh===x)?.run).filter(Boolean).map(r=>[r.recipe||'legacy',r.backend,r.solver].join('/'))).size>1);
     const warnings=list.some(s=>points(s).some(p=>p.run?.warning));
     note.append(node('span',(warnings?'有质量警告 · ':'')+(diff?'异配置仅并列 · ':'')+'向下为正 · 缺项不补算 · 点击数据查看三维场',warnings?'flWarning':'minor'));
   }
   chartSizer.disconnect();main.replaceChildren(bar,filters,body,note);
   if(view==='chart')chartSizer.observe(body);
   const lines=list.map(s=>{
      const title=add(node('span',null,'flSeriesName'),mark(s),s.vehicle.split(' (')[0]+' · '+name(s));
      title.title=s.vehicle+' · '+name(s);
      return [title,...points(s).map(p=>{
      const n=unitValue(p,metric);
      if(!Number.isFinite(n))return '—';
      const cell=action((relative?signed:fmt)(n,metricDigits(metric)),()=>inspect(s,p));
      cell.title=s.vehicle+' · '+name(s)+' · '+p.speed_kmh+' km/h';return cell
   })]});
   const total=list.length*xs.length;
   desk.summaryFor('fleetLab',lines.length&&xs.length?desk.readout(['方案 / km/h',...xs],lines,(relative?'Δ ':'')+measures[metric],
      [['车型 / 方案',new Set(list.map(s=>s.vehicle_id)).size+' / '+list.length],['已实算',available+' / '+total],['缺项',total-available],['数据口径',relative?'同车参照差值':'实算值']]):node('p','请选择车型、方案和车速。'))
 }
 function table(list,xs){
    const grid=view==='grid',t=node('table'),tr=node('tr');
    const titles=grid?['车型 / 方案',...xs.map(x=>x+' km/h')]:['车型 / 方案','km/h',...Object.values(measures),'来源'];
    for(const h of titles)tr.append(node('th',h));
    t.append(add(node('thead'),tr));
    for(const s of list){
       const title=()=>{
          const el=add(node('td'),mark(s),node('span',s.vehicle.split(' (')[0]+' / '+name(s)));
          el.title=s.vehicle+' / '+name(s)+' · '+JSON.stringify(s.parameters);
          return el
       };
       const row=add(node('tr'),title());
       for(const p of points(s)){
          const r=p.run,k=metric,v=unitValue(p,k);
          const cell=action(v==null?'—':fmt(v,metricDigits(k)),()=>inspect(s,p),'flNumber');
          cell.title=p.reason||r?.run_id||'';cell.disabled=!r;
          if(grid){row.append(add(node('td'),cell));continue}
          const line=add(node('tr'),title(),node('td',p.speed_kmh));
          if(!r||relative&&p.reason){
             const msg=node('td',p.reason,'minor');msg.style.textAlign='left';msg.colSpan=7;line.append(msg)
          }else for(const f of Object.keys(measures)){
             const el=action((relative?signed:fmt)(unitValue(p,f),metricDigits(f)),()=>inspect(s,p),'flNumber');
             line.append(add(node('td'),el))
          }
          const src=node('td');
          if(r){
            src.append(action(r.run_id.slice(-6)+' ↗',()=>source(s,p)));
            if(p.alternatives.length>1)src.append(select(p.alternatives.map(id=>[id,id]),r.run_id,'历史记录',id=>{
               pins[key(s)+p.speed_kmh]=id;open(data.speeds_kmh).catch(showError)
            }))
          }
          line.append(src);t.append(line)
       }
       if(grid)t.append(row)
    }
    return t
 }
 function graph(list,xs,target){
   const root=node('div',null,'flGraph');
   const vals=list.flatMap(s=>points(s).map(p=>unitValue(p,metric))).filter(Number.isFinite);
   if(!vals.length)return add(root,node('p','没有符合条件的数据。切换至覆盖视图查看缺项。','minor'));
   const lo=Math.min(...vals),hi=Math.max(...vals),pad=(hi-lo)*.12||Math.max(.01,Math.abs(hi)*.1);
   const w=Math.max(280,(target?.clientWidth||q('#fleetLab .flMain')?.clientWidth||720)-32);
   const legendSize=target?.querySelector('.flLegend')?.offsetHeight||24;
   const h=Math.max(175,(target?.clientHeight||300)-legendSize-42);
   const ticks=Math.min(8,Math.max(3,Math.floor((h-45)/60)));
   const x=t=>xs.length===1?w/2:68+(w-94)*(t-xs[0])/(xs.at(-1)-xs[0]);
   const y=v=>15+(h-51)*(hi+pad-v)/(hi-lo+2*pad);
   function svg(tag,attrs,txt){
     const e=document.createElementNS('http://www.w3.org/2000/svg',tag);
     for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);
     if(txt!==undefined)e.textContent=txt;
     return e
   }
   const g=svg('svg',{viewBox:'0 0 '+w+' '+h,role:'img','aria-label':measures[metric]+' 随车速变化'});
   for(let i=0;i<=ticks;i++){
     const v=lo-pad+(hi-lo+2*pad)*i/ticks;
     g.append(svg('line',{x1:63,y1:y(v),x2:w-18,y2:y(v),stroke:'var(--edge)'}),
       svg('text',{x:56,y:y(v)+4,'text-anchor':'end'},fmt(v,metric.startsWith('Cd')?4:1)))
   }
   if(lo<0&&hi>0)g.append(svg('line',{x1:63,x2:w-18,y1:y(0),y2:y(0),stroke:'#758999','stroke-dasharray':'4 4'}));
   let last=-99;
   for(const t of xs)if(x(t)>last+40){g.append(svg('text',{x:x(t),y:h-9,'text-anchor':'middle'},t));last=x(t)}
   const legend=node('div',null,'flFlex flLegend');
   for(const s of list){
      const c=color(s),label=s.vehicle+' · '+name(s);
      const group=svg('g',{});let prev;
      for(const p of points(s)){
         const val=unitValue(p,metric);
         if(!Number.isFinite(val)){prev=null;continue}
         const u=x(p.speed_kmh),v=y(val);
         if(prev)group.append(svg('line',{x1:prev.x,y1:prev.y,x2:u,y2:v,stroke:c,'stroke-width':2}));
         const hint=label+' · '+p.speed_kmh+' km/h · '+(relative?'Δ ':'')+measures[metric]+' '+fmt(val,metricDigits(metric));
         const dot=svg('circle',{cx:u,cy:v,r:4.6,fill:c,stroke:'var(--paper)','stroke-width':1.5,tabindex:0,role:'button','aria-label':hint});
         dot.append(svg('title',{},hint));dot.onclick=()=>inspect(s,p);
         dot.onkeydown=e=>{if(e.key==='Enter')inspect(s,p)};
         group.append(dot);prev={x:u,y:v}
      }
      g.append(group);legend.append(add(node('span'),mark(s),node('span',label)))
   }
   root.append(legend,g);return root
 }
 async function budget(){
    const list=visible(),xs=cols();
    if(!list.length||!xs.length)throw Error('请选择车型、方案和车速');
    const schemes={},refs={};
    for(const s of list){
       (schemes[s.vehicle_id]??=[]).push(s.scheme_id);
       refs[s.vehicle_id]=s.reference
    }
    const d=await tool('fleet_matrix',{vehicle_ids:Object.keys(schemes),schemes,references:refs,speeds_kmh:xs,preview_budget:true});
    const b=d.budget;
    modal('缺项预检 · 未提交',node('p','所选 '+list.length+' 套方案，'+xs.length+' 档速度。已有 '+d.available+'，缺少 '+d.missing+'。'),
        node('b','补齐时预计新算 '+b.new+'　队列共享 '+b.shared+'　缓存复用 '+b.cached),
        node('p','按 CPU 估算，包含缺失参照及必要的原车基线，跨方案重复项只计一次。当前仅查询，没有提交计算。','minor'),
        ...d.series.filter(s=>s.points.some(p=>p.reason)).map(s=>node('p',s.vehicle+' / '+name(s)+'　'+s.points.filter(p=>p.reason).map(p=>p.speed_kmh+' '+p.reason).join('、'))))
 }
 function download(report){
    const list=visible(),xs=cols();
   if(inspected&&speedUI.scene())speedUI.resetView();if(!xs.length||!list.length)throw Error('请选择车型、方案和车速');
    const fields=Object.keys(measures);
    const rows=[['车型','方案','方案编号','km/h','算例','参照方案','参照算例','质量','备注','配置','配置版本','后端','参考面积 m²',...Object.values(measures),...Object.values(measures).map(x=>'Δ '+x),'参数']];
    for(const s of list)for(const p of points(s)){
       const r=p.run;
       rows.push([s.vehicle,s.name,s.scheme_id,p.speed_kmh,r?.run_id,name(refFor(s)),p.reference_id,r?.quality,p.reason,r?.profile_id,r?.recipe,r?.backend,r?.area_m2,
          ...fields.map(k=>r?.values[k]),...fields.map(k=>p.delta?.[k]),JSON.stringify(s.parameters)])
    }
    let content;
    if(report){
       const doc=document.implementation.createHTMLDocument('XunAeroTunnel · 方案对比');
       const meta=doc.createElement('meta');meta.charset='utf-8';doc.head.prepend(meta);
       doc.head.append(node('style','body{margin:32px;font:14px system-ui;color:#243345}table{border-collapse:collapse}td,th{border-bottom:1px solid #cdd6de;padding:6px;white-space:nowrap;text-align:right}th{background:#eee}i{display:inline-block;width:9px;height:9px;margin:0 5px}svg{max-width:850px;display:block;font-size:11px}.flLegend{display:flex;gap:16px;flex-wrap:wrap}'));
       doc.body.append(node('h2','多车方案对比 · '+(relative?'Δ ':'')+measures[metric]),node('p','已发布 CFD · 零偏航 · 末 100 步均值 · 下压力向下为正。差值仅相对同车同速兼容参照。异配置仅并列，缺失留空。仅供趋势筛选，未经实车校准。'),graph(list,xs));
       const table=node('table');
       rows.forEach((row,i)=>table.append(add(node('tr'),...row.map(v=>node(i?'td':'th',typeof v==='number'?+v.toFixed(5):v)))));
       doc.body.append(table);content='<!doctype html>'+doc.documentElement.outerHTML
    }else{
       const quote=v=>'"'+String(typeof v==='string'&&/^[=+\-@\t\r]/.test(v)?"'"+v:v??'').replaceAll('"','""')+'"';
       content='\uFEFF'+rows.map(row=>row.map(quote).join(',')).join('\r\n')
    }
    const a=node('a');a.href=URL.createObjectURL(new Blob([content],{type:report?'text/html;charset=utf-8':'text/csv;charset=utf-8'}));
    a.download='XunAeroTunnel-fleet.'+(report?'html':'csv');a.click();setTimeout(()=>URL.revokeObjectURL(a.href),4000)
 }
 async function focus(tag){
    if(tab!=='fleetLab')selectTab('fleetLab');
    await open();
    for(const s of data.series){
       const p=s.points.find(p=>p.run?.run_id===tag||p.alternatives.includes(tag));if(!p)continue;
       selected.add(key(s));speeds.add(p.speed_kmh);
       if(p.run.run_id!==tag){
          pins[key(s)+p.speed_kmh]=tag;await open(data.speeds_kmh);
          const locked=data.series.find(a=>key(a)===key(s));return inspect(locked,locked.points.find(z=>z.run?.run_id===tag))
       }
       paint();return inspect(s,p)
    }
    throw Error('未找到该工况')
 }
 function selection(){
    const schemes={},refs={},livePins=new Set();
    for(const s of visible()){
       (schemes[s.vehicle_id]??=[]).push(s.scheme_id);
       refs[s.vehicle_id]=s.reference;
       for(const p of points(s)){if(p.run)livePins.add(p.run.run_id);if(p.reference_id)livePins.add(p.reference_id)}
    }
    if(!Object.keys(schemes).length||!cols().length)throw Error('请选择需要复盘的车型、方案与车速');
    return {schemes,references:refs,mode:'fixed',speeds_kmh:cols(),pins:[...livePins],view:{metric,relative}}
 }
 return {open,focus,selection,redraw:paint,scene:()=>inspected,clear:()=>{inspected=null}}
})();
