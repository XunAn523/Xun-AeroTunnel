'use strict';
const rideUI=(()=>{
 const n=(x,d=2)=>Number.isFinite(x)?x.toFixed(d):'—';
 const signed=x=>x==null?'—':(x>0?'+':'')+n(x,1);
 const modeNames={fixed:'固定行程',table:'速度行程表',elastic:'气动载荷联动'};
 function select(id,options,label){
    const s=node('select');s.id=id;s.ariaLabel=label;
    for(const [key,v] of Object.entries(options))option(s,key,v);
    return s
 }
 function table(header,rows){
    const t=node('table'),body=node('tbody');
    t.append(add(node('thead'),add(node('tr'),...header.map(v=>node('th',v)))),body);
    for(const row of rows)body.append(add(node('tr'),...row.map(v=>node('td',v))));
    return add(node('div',null,'rideScroll'),t)
 }
 function budget(p){
    const wrap=node('div',null,'rideBudget');
    if(!p.jobs?.some(x=>x.pose))return wrap;
    wrap.append(node('p','最多 '+p.max_solves+' 轮新求解 · 行程为正时压缩，俯仰为正时抬头。弹性联动显示初始姿态，后续每轮复检。'),
      table(['方案','km/h','偏航 °','横风 m/s','动压 Pa','前 / 后行程 mm','俯仰 °','车身最低 mm','最小轮隙 mm','风道最低 mm','单元数','轮数上限'],
        p.jobs.map(j=>{
           const r=j.pose,clear=Object.values(r.wheel_gaps_mm);
           return [j.index?'B':'A',j.speed_kmh,n(r.yaw_deg),signed(r.crosswind_ms),n(r.q_Pa,1),n(r.front_mm,1)+' / '+n(r.rear_mm,1),n(r.pitch_deg,3),n(r.min_body_mm,1),n(Math.min(...clear),1),n(r.min_duct_mm,1),j.cells,j.max_passes]
        })));
    return wrap
 }
 function report(r){
    const wrap=node('div',null,'rideBudget'),s=r.pose;
    wrap.append(node('p','合成风速 '+n(s.wind_ms)+' m/s · 横风 '+n(s.crosswind_ms)+' m/s · 偏航 '+n(s.yaw_deg)+'° · 动压 '+n(s.q_Pa)+' Pa'),
       node('p','车身最低 '+n(s.min_body_mm,1)+' mm · 俯仰 '+n(s.pitch_deg,3)+'° · 前后压缩 '+signed(s.front_mm)+' / '+signed(s.rear_mm)+' mm'),
       node('p','纵向阻力 '+n(r.values.drag_N)+' N · 风轴阻力 '+n(r.values.drag_wind_N)+' N · 侧向力 '+n(r.values.side_N)+' N · 偏航力矩 '+n(r.values.yaw_Nm)+' N·m · 侧倾力矩 '+n(r.values.roll_Nm)+' N·m'));
    if(r.suspension){
       wrap.append(node('b',r.equilibrium_ok?'悬架行程残差 ≤ 0.5 mm，仍需检查流场收敛':'行程未平衡 · 已排除出性能曲线'),
         table(['轮次','前压缩 mm','后压缩 mm','俯仰 °','前轴 N','后轴 N','最大误差 mm'],r.suspension.map(x=>[
             x.cycle,n(x.pose.front_mm),n(x.pose.rear_mm),n(x.pose.pitch_deg,3),n(x.values.front_down_N),n(x.values.rear_down_N),n(x.error_mm,3)])))
    }
    return wrap
 }
 function silhouette(canvas,m,outline,s){
    const ctx=canvas.getContext('2d'),ink=getComputedStyle(canvas).color;
    ctx.clearRect(0,0,canvas.width,canvas.height);
    if(!outline?.length||!s)return;
    const lo=m.bounds[0][0],hi=m.bounds[1][0],scale=Math.min(530/(hi-lo),151/m.bounds[1][2]);
    const x=a=>300+(a-(lo+hi)/2)*scale, z=a=>195-a*scale;
    function line(a,b,c,d,color){
       ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,d);ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke()
    }
    line(12,195,588,195,ink);
    const path=outline.map(v=>[v[0],v[2]]).concat([...outline].reverse().map(v=>[v[0],v[1]]));
    for(const moved of [false,true]){
       ctx.beginPath();
       for(const [a,b] of path)ctx.lineTo(x(moved?s.c*a+s.s*b:a),z(moved?s.c*b-s.s*a+s.h:b));
       ctx.closePath();ctx.strokeStyle=moved?'#e48438':ink;ctx.lineWidth=2;
       ctx.setLineDash(moved?[]:[5,5]);ctx.stroke();ctx.setLineDash([]);
       if(moved){ctx.fillStyle='#db844529';ctx.fill()}
    }
    ctx.font='18px "Microsoft YaHei", sans-serif';ctx.textAlign='center';
    for(const [k,delta] of [['fl',s.front_delta_mm],['rl',s.rear_delta_mm]]){
       const wheel=m.wheels[k],cx=x(wheel.center_m[0]),cy=z(wheel.center_m[2]);
       ctx.beginPath();ctx.arc(cx,cy,wheel.center_m[2]*scale,0,2*Math.PI);ctx.strokeStyle=ink;ctx.stroke();
       ctx.fillStyle=ink;ctx.fillText((k==='fl'?'前 ':'后 ')+signed(delta)+' mm',cx,221);
       line(cx,cy-7,cx,cy+7,ink);line(cx-7,cy,cx+7,cy,ink)
    }
    ctx.fillStyle=ink;ctx.fillText('车头',44,28);ctx.fillText('车尾',553,28)
 }
 function create(meta,initial,reload){
   const cache='xunaero.ride.'+meta.vehicle_id;
   let on=!!initial,prior={},frozen=null,timer;
   try{prior=JSON.parse(localStorage.getItem(cache))||{}}catch{}
   const a=prior.candidate||{};
   const btn=action('姿态与侧风',()=>{on=!on;sync();reload()});btn.id='rideToggle';
   const box=node('section',null,'ridePanel'),edit=node('div',null,'rideFields'),right=node('div',null,'rideLive');
   const diagram=node('canvas');diagram.width=600;diagram.height=236;diagram.ariaLabel='原车轮廓与车身姿态';
   const stats=node('div',null,'rideStats'),note=node('small',null,'minor');
   right.append(diagram,stats,note);
   const el={},field=(name,label,value,lo,hi,step='any')=>{
      const i=node('input');i.id='ride-'+name;i.type='number';i.min=lo;i.max=hi;i.step=step;i.required=true;
      i.value=a[name]??value;i.ariaLabel=label;el[name]=i;
      edit.append(add(node('label'),node('span',label),i));return i
   };
   const wind=select('rideWind',{yaw_deg:'固定偏航 °',crosswind_ms:'固定横风 m/s'},'侧风模式');
   const mode=select('rideMode',modeNames,'悬架状态');
   const ref=select('rideReference',{same:'A 与 B 同工况',stock:'A 原姿态 · 同风',calm:'A 原姿态 · 无风'},'A 工况');
   mode.value=a.mode||'fixed';wind.value=a.crosswind_ms?'crosswind_ms':'yaw_deg';ref.value=prior.ref||'same';
   const heading=add(node('div',null,'rideTop'),node('b','车身与悬架'),mode,ref,action('恢复默认',()=>{
      localStorage.removeItem(cache);mode.value='fixed';wind.value='yaw_deg';ref.value='same';
      for(const k in el)el[k].value=el[k].dataset.base;
      rows.value=example;sync();reload()
   }));
   field('height_mm','车高变化 mm',0,-100,120);
   field('pitch_deg','俯仰角 °',0,-4,4);
   const lat=field('wind','来流',a[wind.value]||0,-15,15);
   lat.parentNode.firstChild.replaceWith(wind);
   field('front_mm','前轴压缩 mm',0,-100,100);field('rear_mm','后轴压缩 mm',0,-100,100);
   field('front_rate','前轴刚度 N/mm','',1,2000);field('rear_rate','后轴刚度 N/mm','',1,2000);
   field('bump_mm','压缩限位 mm',40,.1,150);field('droop_mm','回弹限位 mm',40,.1,150);
   for(const [k,i] of Object.entries(el))i.dataset.base=k.endsWith('_rate')?'':k==='bump_mm'||k==='droop_mm'?40:0;
   const example='60, 0, 0\n120, 0, 0\n180, 0, 0';
   const rows=node('textarea');rows.id='rideTable';rows.rows=3;rows.ariaLabel='车速、前轴压缩、后轴压缩';
   rows.value=a.table?.map(x=>[x.speed_kmh,x.front_mm,x.rear_mm].join(', ')).join('\n')||example;
   const tableBlock=add(node('label',null,'rideRows'),node('span','每行填 km/h，前压缩 mm，后压缩 mm'),rows);edit.append(tableBlock);
   const replay=action('历史轴载回放',async()=>{
      const c=read().candidate;
      const selectRun=select('rideRecords',Object.fromEntries(meta.records.map(r=>[r.id,r.label+' · '+r.speed_kmh+' km/h · '+r.id.slice(-5)])),'历史载荷');
      if(meta.records.some(r=>r.id===active))selectRun.value=active;
      const line=node('p'),link=node('small',null,'warn');
      const refresh=async()=>{
         const id=selectRun.value;
         const r=await tool('suspension_replay',{run_id:id,front_rate:c.front_rate,rear_rate:c.rear_rate});
         if(id!==selectRun.value)return;
         const p=r.pose;
         line.textContent='历史前后轴 '+n(r.front_down_N)+' / '+n(r.rear_down_N)+' N　压缩 '+n(p.front_mm)+' / '+n(p.rear_mm)+' mm　俯仰 '+n(p.pitch_deg,3)+'°';
         link.textContent=r.note+'。'+r.warning
      };
      selectRun.onchange=()=>refresh().catch(showError);
      modal('悬架静态回放 · '+meta.name,selectRun,node('p','前后整轴刚度 '+c.front_rate+' / '+c.rear_rate+' N/mm'),line,link);
      await refresh()
   });
   replay.id='rideReplay';edit.append(replay);
   const help=node('small',null,'minor'),left=add(node('div'),heading,edit,help);
   box.append(left,right);
   function sync(){
      btn.hidden=!!frozen;btn.setAttribute('aria-pressed',String(on));box.hidden=!on||!!frozen;
      lat.min=wind.value==='yaw_deg'?-15:-25;lat.max=-lat.min;
      tableBlock.hidden=mode.value!=='table';
      for(const k of ['front_mm','rear_mm'])el[k].parentNode.hidden=mode.value==='table';
      for(const k of ['front_rate','rear_rate'])el[k].parentNode.hidden=mode.value!=='elastic';
      replay.hidden=mode.value!=='elastic'||!meta.records.length;
      help.textContent='正车高上升，正俯仰抬头，正横风向右。'+(mode.value==='elastic'?'输入整轴有效刚度。每个新工况最多 4 轮稳态联动。':mode.value==='table'?'仅在表内插值，按车速升序。':'压缩为正，回弹为负。')
   }
   function read(){
      if(frozen||!on)return null;
      const cfg={mode:mode.value};
      for(const [k,i] of Object.entries(el)){
         if(i.parentNode.hidden)continue;
         if(!i.checkValidity())throw Error(i.ariaLabel+' 需要填写 '+i.min+' 到 '+i.max+' 之间的值');
         cfg[k==='wind'?wind.value:k]=i.valueAsNumber
      }
      if(mode.value==='table'){
         cfg.table=rows.value.trim().split(/\n+/).map((line,i)=>{
            const fields=line.trim().split(/[,，;\s]+/).map(Number);
            if(fields.length!==3||!fields.every(Number.isFinite))throw Error('行程表第 '+(i+1)+' 行格式错误');
            return {speed_kmh:fields[0],front_mm:fields[1],rear_mm:fields[2]}
         })
      }
      const out={candidate:cfg};
      if(ref.value!=='same')out.reference=ref.value==='stock'?{[wind.value]:lat.valueAsNumber}:{};
      return out
   }
   function commit(){
      if(on&&!frozen)try{localStorage.setItem(cache,JSON.stringify({...read(),ref:ref.value}))}catch{}
   }
   function show(r,data){
     if(!data.conditions)return;
     const s=r.b.pose;
     stats.replaceChildren();
     diagram.hidden=!s;
     if(!s){note.textContent=r.b.limit||'无可用姿态';return}
     silhouette(diagram,meta,data.outline,s);
     const min=s.min_body_mm??s.preview_body_mm;
     for(const [label,val] of [['车高变化',signed(s.height_mm)+' mm'],['合成俯仰',n(s.pitch_deg,3)+'°'],['偏航',n(s.yaw_deg)+'°'],
         ['最低离地',n(min,1)+' mm'],['合成来流',n(s.wind_ms)+' m/s'],['动压',n(s.q_Pa,1)+' Pa']])
         stats.append(add(node('div'),node('span',label),node('b',val)));
     note.textContent=r.b.values?'实算姿态 · 轮廓示意取原车。':'原车轮廓示意 · 最低离地按原车估算，含改装件的净空以预检为准。'
   }
   function clear(){stats.replaceChildren();diagram.hidden=true;note.textContent=''}
   const editChange=()=>{sync();clearTimeout(timer);timer=setTimeout(()=>{if(box.isConnected&&!box.hidden)reload()},230)};
   wind.onchange=()=>{lat.value=0;editChange()};mode.onchange=ref.onchange=editChange;
   for(const x of [...Object.values(el),rows])x.oninput=editChange;
   sync();
   return {btn,box,read,commit,show,clear,freeze(locked,conditions){
      frozen=locked;sync();left.hidden=!!locked;
      if(locked&&conditions)box.hidden=false
   }}
 }
 return {create,budget,report}
})();
