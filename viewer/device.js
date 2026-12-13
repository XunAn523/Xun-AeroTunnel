'use strict';
const devices=(()=>{
 const states={stock:'A 原车',off:'B 停机',extract:'C 主抽吸',curtain:'D 气幕',both:'E 联动'};
 const fmt=(x,n=2)=>x==null?'—':Number(x).toFixed(n);
 const diff=v=>v==null?'—':(v>0?'+':'')+fmt(v,3);
 function grid(head,rows){
    const t=node('table',null,'revTable');
    t.append(add(node('thead'),add(node('tr'),...head.map(v=>node('th',v)))));
    const body=node('tbody');t.append(body);
    for(const row of rows)body.append(add(node('tr'),...row.map(v=>v instanceof Node?add(node('td'),v):node('td',v))));
    return add(node('div',null,'devScroll'),t)
 }
 function windowTable(d){
   return grid(['Δ / N','末 50','末 100','末 200','窗口诊断'],Object.values(d.metrics).map(x=>[
      x.label,...[0,1,2].map(i=>diff(x.trend?.deltas?.[i])),x.trend?.verdict||'—']))
 }
 function plot(box,rows,index){
    const c=node('canvas');c.width=920;c.height=190;c.style.width='100%';box.replaceChildren(c);
    if(!rows.length)return;
    const y=rows.map(r=>r[index]),lo=Math.min(...y),hi=Math.max(...y);
    const g=c.getContext('2d');g.font='16px monospace';g.lineWidth=2;
    const ink=getComputedStyle(document.body).color;
    for(let i=0;i<3;i++){
       g.fillStyle=ink;g.fillText(fmt(hi-(hi-lo)*i/2),4,20+68*i);
       g.strokeStyle='#879aa756';g.beginPath();g.moveTo(100,15+i*68);g.lineTo(900,15+i*68);g.stroke()
    }
    g.strokeStyle='#23a89a';g.lineWidth=3;g.beginPath();
    y.forEach((v,i)=>g.lineTo(100+800*i/Math.max(1,rows.length-1),15+136*(hi-v)/(hi-lo||1)));g.stroke();
    g.fillText('迭代 '+rows[0][0],100,181);g.fillText(rows.at(-1)[0],851,181)
 }
 function stability(box,r){
    box.append(node('p',r.issues.join(' · ')||'未触发试验阈值，不能代替网格和残差检查。','warn'));
    if(!r.complete)return;
    const graph=node('div'),pick=node('select');pick.ariaLabel='回放指标';
    Object.values(r.metrics).forEach((x,i)=>option(pick,i+1,x.label+' / '+x.unit));
    pick.onchange=()=>plot(graph,r.chart,+pick.value);
    box.append(add(node('div',null,'revRow'),pick,node('span','迭代回放 · '+(r.run_id?'滚动 100 步均值':'逐步载荷'))),graph);
    if(r.chart?.length)pick.onchange();else{pick.remove();graph.previousElementSibling?.remove();graph.remove()}
    box.append(grid(['指标','末 50','末 100','末 200','100 步 σ','拟合漂移','提示'],Object.values(r.metrics).map(m=>[
      m.label,...m.windows.map(x=>fmt(x.mean)),fmt(m.windows[1].sd),diff(m.windows[1].drift),m.flags.join(' · ')||'—'])),node('p',r.thresholds,'minor'))
 }
 async function replay(id){
    const r=await tool('diagnostics_replay',{run_id:id}),box=node('div',null,'qaDetail');
    modal('收敛回放 · '+r.name+' · '+r.speed_kmh+' km/h',box);
    box.append(node('p',r.quality+'　网格 '+(r.checks.checkMesh_fv?'通过':'未过')+'　扩展 '+(r.checks.checkMesh_allGeometry?'通过':'未过')+'　残差 '+(r.checks.residual_pass?'通过':'未过')));
    stability(box,r)
 }
 // Reconstruct the housing by subtracting the same rectangular passages used by the FV mesh.
 function solid(boxes){
    const voids=boxes.filter(b=>b.name!=='mount'&&b.name!=='housing'&&b.min[2]!==b.max[2]);
    const pieces=boxes.filter(b=>b.name==='mount'||b.name==='housing');
    const v=[];
    function block(lo,hi){
       for(let axis=0;axis<3;axis++)for(let s=0;s<2;s++){
         const a=(axis+1)%3,b=(axis+2)%3;
         for(const i of s?[0,1,3,0,3,2]:[0,3,1,0,2,3]){
            const p=[...lo];p[axis]=(s?hi:lo)[axis];if(i&1)p[a]=hi[a];if(i&2)p[b]=hi[b];v.push(...p)
         }
       }
    }
    for(const item of pieces){
       if(item.name==='mount'){block(item.min,item.max);continue}
       const axes=[0,1,2].map(i=>[...new Set([item,...voids].flatMap(b=>[b.min[i],b.max[i]]))].sort((a,b)=>a-b));
       const [X,Y,Z]=axes;
       for(let i=1;i<X.length;i++)for(let j=1;j<Y.length;j++)for(let k=1;k<Z.length;k++){
         const lo=[X[i-1],Y[j-1],Z[k-1]],hi=[X[i],Y[j],Z[k]];
         if(!voids.some(b=>lo.every((x,d)=>x>=b.min[d]&&hi[d]<=b.max[d])))block(lo,hi)
       }
    }
    const bytes=new Uint8Array(new Float32Array(v).buffer);let s='';
    for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));
    return btoa(s)
 }
 function diagram(box,r){
    const c=node('canvas');c.width=480;c.height=300;c.style.width='100%';
    const ctx=c.getContext('2d'),[[x,y],[X,Y]]=r.extent_m;
    ctx.fillStyle='#425466';ctx.fillRect(35,10,410,270);
    for(const b of r.boxes||[]){
      if(['mount','housing'].includes(b.name))continue;
      const main=['extractor','intake','exhaust'].includes(b.name);
      const fan=b.min[2]===b.max[2];
      const z=r.params.curtains,front=b.name==='fore',rear=b.name==='aft';
      const enabled=main||z==='all'||(z==='ends'&&(front||rear))||(z==='lateral'&&!front&&!rear)||(z==='front'&&front)||(z==='rear'&&rear);
      const powered=enabled&&(r.params.state==='both'||r.params.state===(main?'extract':'curtain'));
      ctx.fillStyle=fan?(powered?'#ff994c':'#919ca7'):main?'#75cde3':'#58bcb1';
      ctx.fillRect(35+410*(b.min[0]-x)/(X-x),10+270*(b.min[1]-y)/(Y-y),410*(b.max[0]-b.min[0])/(X-x),270*(b.max[1]-b.min[1])/(Y-y))
    }
    if(!r.boxes?.length){box.append(node('small','原车 · 没有安装风道和风机'));return}
    box.append(c,node('small','车头在左 · 蓝色排气道 · 绿色气幕回路 · 橙色通电面'),node('small','设计流向　中央向上抽吸 → 横向排出，外围向下喷射 · 前后 / 两侧槽宽 '+r.slot_width_mm.map(n=>fmt(n,1)).join(' / ')+' mm'))
 }
 function clearanceMap(d){
    const wrap=node('div',null,'qaDetail'),map=d.floor_map_mm;
    modal('装配预检 · '+d.name,wrap);
    const c=node('canvas');c.width=650;c.height=405;c.style.width='100%';
    const ctx=c.getContext('2d'),w=600/map[0].length,h=350/map.length;
    const low=d.gap_m*1000+56;
    const margin=v=>v==null?null:v-low;
    map.forEach((row,i)=>row.forEach((v,j)=>{
       const m=margin(v),x=25+j*w,y=26+i*h;
       ctx.fillStyle=m==null?'#493948':m<0?'#ae503b':m<10?'#886022':'#1b666a';
       ctx.fillRect(x,y,w-1,h-1);
       ctx.fillStyle='white';ctx.font='13px monospace';ctx.textAlign='center';
       ctx.fillText(m==null?'×':fmt(m,0),x+w/2,y+h/2+4)
    }));
    const [[x,y],[X,Y]]=d.extent_m;
    if(d.params.state!=='stock'&&d.valid){
      ctx.fillStyle='#eb7b55';ctx.fillRect(25,10,600,8);ctx.fillRect(25,386,600,8);
      ctx.fillRect(9,26,8,350);ctx.fillRect(633,26,8,350);
      const zone=d.params.curtains;
      for(const b of d.boxes.filter(b=>b.min[2]===b.max[2]&&b.name!=='extractor')){
        const f=b.name==='fore',r=b.name==='aft',side=!f&&!r;
        const on=zone==='all'||(zone==='ends'&&!side)||(zone==='lateral'&&side)||(zone==='front'&&f)||(zone==='rear'&&r);
        if(!on||!['both','curtain'].includes(d.params.state))continue;
        ctx.fillStyle='#46c9aa';
        if(side)ctx.fillRect(25+(b.min[0]-x)*600/(X-x),b.name.startsWith('left')?10:386,(b.max[0]-b.min[0])*600/(X-x),8);
        else ctx.fillRect(f?9:633,26+(b.min[1]-y)*350/(Y-y),8,(b.max[1]-b.min[1])*350/(Y-y))
      }
    }
    wrap.append(node('p','车头朝左 · 净空余量 mm = 底板高度 − 喷口离地 − 54 mm 最小壳体 − 2 mm 预留。'),
        c,node('p','红色为不足，黄色为不足 10 mm，绿色为至少 10 mm，× 表示无连续底板。地图显示抽稀后的取整值，预检使用全部 '+d.floor_probes+' 个探点。'),
        node('p','最低余量 '+fmt(d.floor_min_m*1000-low,1)+' mm　'+(d.issues.join(' · ')||'通过几何预检')));
    if(d.valid&&d.params.state!=='stock')wrap.append(node('p','外框绿色表示已通电喷口的投影，橙色表示未覆盖段，可能漏气。覆盖长度仅反映几何，不代表实际密封率。'))
 }
 function editor(v){
    const root=$('parts'),vid=v.vehicle_id,key='xunaero.device.'+vid;
    const base={position_pct:45,length_mm:960,width_mm:840,gap_mm:50,speed_kmh:72,fan_pa:1200,jet_pa:1500,efficiency:null,resolution:1,state:'both',curtains:'all',exhaust:'both'};
    let p={...base};try{Object.assign(p,JSON.parse(localStorage.getItem(key)))}catch{}
    const body=node('div',null,'devBody'),form=node('div',null,'devFields'),evidence=node('div',null,'devEvidence'),footer=node('div',null,'devFooter');
    const select=node('select');select.ariaLabel='主动装置状态';select.id='deviceState';
    Object.entries(states).forEach(([k,t])=>option(select,k,t));select.value=p.state;
    select.onchange=()=>{p.state=select.value;change()};
    const home=action('‹ 常规装配',()=>{showLiveEdit(null);renderParts()}),submit=action('计算此状态',run,'black'),status=node('span');
    submit.id='deviceSubmit';submit.disabled=true;
    const head=add(node('div',null,'devHead'),home,node('b','风道与主动地效'),select,action('车底视角',()=>setCamera({preset:'base'})),action('恢复默认',()=>{localStorage.removeItem(key);editor(v)}));
    const multi=action('联合多车速',()=>speedUI.workbench({device:structuredClone(p)}));
    multi.id='deviceMulti';multi.disabled=true;head.append(multi);
    body.append(form,evidence);
    footer.append(status,submit);
    const pane=add(node('div',null,'devPane'),head,body,footer);
    root.replaceChildren(pane);
    let seq=0,timer=null,ready=null;
    const valid=()=>pane.isConnected&&tab==='parts'&&vehicleOf(active)?.vehicle_id===vid;
    for(const [id,label,min,max] of [['position_pct','距前轴 %',18,82],['gap_mm','喷口离地 mm',24,140],['length_mm','长度 mm',650,1600],['width_mm','宽度 mm',500,1450],['speed_kmh','车速 km/h',0,200],['fan_pa','抽吸 Pa',50,3500],['jet_pa','气幕 Pa',50,3500],['efficiency','效率 %',10,100]]){
       const input=node('input');input.type='number';input.min=min;input.max=max;input.step='any';input.required=id!=='efficiency';input.id='dev-'+id;
       input.value=id==='efficiency'?(p[id]==null?'':p[id]*100):p[id];input.placeholder='选填';
       input.oninput=()=>{p[id]=id==='efficiency'?(input.value===''?null:input.valueAsNumber/100):input.valueAsNumber;change()};
       form.append(add(node('label'),node('span',label),input))
    }
    const level=node('select');option(level,'1','标准');option(level,'2','局部加密');level.value=p.resolution;
    level.onchange=()=>{p.resolution=+level.value;change()};
    for(const [id,label,choices] of [['exhaust','排气道',{both:'双侧',left:'左侧',right:'右侧'}],['curtains','气幕区',{all:'全周',lateral:'两侧',ends:'前后',front:'前段',rear:'后段'}]]){
       const menu=node('select');menu.id='dev-'+id;
       Object.entries(choices).forEach(([k,t])=>option(menu,k,t));menu.value=p[id];
       menu.onchange=()=>{p[id]=menu.value;change()};
       form.append(add(node('label'),node('span',label),menu))
    }
    form.append(add(node('label'),node('span','网格'),level),node('small','单次计算使用原车。点「联合多车速」可叠加常规装配草稿。停机零压升通流。'))
    async function run(){
       if(!ready||!valid())return;
       const cfg=ready;
       submit.disabled=true;
       try{
         const j=cfg.existing[p.state]||await tool('device_submit',{vehicle_id:vid,params:cfg.params,expected_group:cfg.group,idempotency_key:crypto.randomUUID()});
         if(j.stage==='completed')return await report(j.job_id);
         await refresh();selectTab('jobs')
       }finally{if(ready===cfg)submit.disabled=false}
    }
    function change(){
       const token=++seq;ready=null;clearTimeout(timer);submit.disabled=multi.disabled=true;
       if(!valid())return;
       evidence.replaceChildren();showLiveEdit(null);
       if(form.querySelector(':invalid')){status.textContent='请检查参数范围';return}
       status.textContent='正在检查底板、轮胎与风道…';
       timer=setTimeout(async()=>{
         if(!valid()||token!==seq)return;
         try{
           const d=await tool('study_budget',{vehicle_id:vid,params:p});
           if(!valid()||token!==seq)return;
           localStorage.setItem(key,JSON.stringify(p));status.textContent=d.issues.join(' / ');
           const clearance=action('净空与气幕覆盖',()=>clearanceMap(d));
           if(!d.valid){evidence.append(clearance,node('p',d.issues.join(' / '),'warn'));return}
           ready=d;submit.disabled=multi.disabled=false;
           const hit=d.existing[p.state];
           submit.textContent=hit?(hit.stage==='completed'?'查看结果':'查看任务'):'计算此状态';
           status.textContent=d.cells.toLocaleString()+' 单元 · '+d.steps+' 步 · CPU · '+Object.keys(d.existing).length+'/5 已有';
           const image=node('div',null,'devDiagram');diagram(image,d);
           const info=add(node('div'),node('b',states[p.state]),node('p','底板最低 '+fmt(d.floor_min_m*1000,1)+' mm　壳体厚 '+fmt(d.depth_m*1000,1)+' mm'),
             node('p',d.mesh_note),node('p',p.speed_kmh===0?'静止试验 · 只输出有量纲载荷，不计算系数':'未标定，不能与正式算例直接作差'));
           info.append(clearance);
           for(const x of d.evidence||[])info.append(action(x.name,()=>report(x.id)));
           if(hit?.stage==='completed')info.append(action('查看试验对照',()=>report(hit.job_id)));
           evidence.append(image,info);
           const fixed=v.profile?.fixed??(vid===stockID);
           showLiveEdit({source:fixed?BASE:vid,fixed,name:v.name,parts:d.boxes.length?{custom_stl:{geometry:solid(d.boxes)}}:{}});
         }catch(e){if(token===seq&&valid()){ready=null;submit.disabled=true;status.textContent=e.message}}
       },260)
    }
    change()
 }
 async function report(id,state){
    const d=await tool('device_result',{job_id:id}),j=d.job,r=d.results[state||j.device.state];
    if(state){j.device.state=state;j.name=d.title+' · '+states[state]}
    const box=node('div',null,'qaDetail');modal((j.device.ride?'姿态试验 · ':'风道试验 · ')+j.name,box);
    if(d.title){
       box.append(node('p','独立验证 · 第 100 步续算至 240 步 · 未写入训练集或正式算例。'));
       for(const k in d.results)if(k!==j.device.state)box.append(action('查看 '+states[k],()=>report(id,k)))
    }
    if(!r){box.append(node('p',j.error||j.stage));return}
    const cfg=r.params;
    if(r.pose)box.append(rideUI.report(r));
    if(Object.keys(cfg.parts||{}).length)box.append(node('p','联合装配 · '+Object.keys(cfg.parts).map(k=>templates[garageUI.base(k)]?.name||k).join(' + ')+'，A 表示保留被动件、移除风道。'));
    if(cfg.road_only)box.append(node('p',cfg.speed_kmh+' km/h · '+r.cell_count.toLocaleString()+' 单元 · 无风道'));else box.append(node('p',cfg.speed_kmh+' km/h　离地 '+cfg.gap_mm+' mm　位置 '+cfg.position_pct+'% 轴距　'+cfg.length_mm+' × '+cfg.width_mm+' mm　主机 / 气幕设定 '+cfg.fan_pa+' / '+cfg.jet_pa+' Pa　'+r.cell_count.toLocaleString()+' 单元'));
    const fields=['front_down_N','rear_down_N','down_N','drag_N'];
    const split=r.drag_components;
    if(r.Cd!=null)box.append(node('p','整车纵向 Cd '+fmt(r.Cd,5)+' · 风轴 Cd '+fmt(r.Cd_wind??r.Cd,5)
      +(r.dynamic_pressure_Pa?' · 纵向 CdA '+fmt(r.values.drag_N/r.dynamic_pressure_Pa,5)+' m²':'')
      +(r.area_m2?' · 参考面积 '+fmt(r.area_m2,6)+' m²':'')));
    else box.append(node('p','动压为零，Cd 和 CdA 无定义。'));
    if(split)box.append(node('p','压力阻力 '+fmt(split.pressure_N)+' N · 黏性阻力 '+fmt(split.viscous_N)+' N · 风机纵向反力 '+fmt(split.reaction_N)+' N'));
    box.append(node('p',r.warnings.filter(w=>!r.stability.issues.includes(w)).join(' · '),'warn'),node('p','同工况 · 末 100 步 · 向下为正 · 停机零压升。缺项不补算。'));
    box.append(grid(['状态','前轴 N','后轴 N','整车 N','风阻 N','纵向 Cd','流体 W','电功率 W'],Object.keys(states).map(k=>{
        const t=d.results[k];return [k==='stock'&&Object.keys(cfg.parts||{}).length?'A 无风道':states[k],...fields.map(f=>fmt(t?.values[f])),fmt(t?.Cd,5),fmt(t?.fluid_W),fmt(t?.electric_W)]
    })));
    if(d.comparisons.length){
       box.append(grid(['对照','前轴 Δ N','后轴 Δ N','整车 Δ N','风阻 Δ N','阻力功率 Δ W'],d.comparisons.map(c=>[
          c.label,...fields.map(k=>diff(c.values[k])),fmt(c.drag_power_W)])));
       const pairs=d.comparisons.filter(c=>c.trends);
       if(pairs.length){
         const pick=node('select'),detail=node('div');
         pick.ariaLabel='窗口对照';
         pairs.forEach((c,i)=>option(pick,i,c.label+' · '+states[c.candidate]+' − '+states[c.reference]));
         pick.onchange=()=>{const t=pairs[+pick.value].trends;
            detail.replaceChildren(windowTable({metrics:Object.fromEntries(fields.map(k=>[k,{label:labels[k],trend:t[k]}]))}))};
         box.append(add(node('div',null,'revRow'),node('b','窗口敏感性'),pick),detail);pick.onchange()
       }
    }
    box.append(node('p','质量不平衡 '+fmt(r.mass_error_kgs,6)+' kg/s'+(r.mass_error_ratio==null?'':' · 占入口 '+fmt(100*r.mass_error_ratio,5)+'%')+'　'+(r.fluid_W!=null&&r.electric_W==null?'效率未知，电功率留空。':'')));
    box.append(node('p','壁面向下 '+fmt(r.wall_down_N)+' N　风机反力 '+fmt(r.reaction_down_N)+' N　净俯仰力矩 '+fmt(r.values.pitch_Nm)+' N·m　压力残差 '+r.pressure_residual),
       grid(['风机面','压升 Pa','流量 m³/s','反力向下 N','流体 W'],Object.entries(r.fans).map(([n,a])=>[n,fmt(a.pa),fmt(a.flow_m3s,4),fmt(a.reaction_down_N),fmt(a.fluid_W)])));
    if(r.slice){
      const data=r.slice,values=data.pressure_Pa.flat(),bound=Math.max(1,...values.map(Math.abs));
      const field=node('canvas');field.width=540;field.height=240;field.style.cssText='width:100%;max-width:540px;display:block';
      const gc=field.getContext('2d'),h=data.pressure_Pa.length,w=data.pressure_Pa[0].length;
      const caption=node('p','车头在左 · 蓝色为负压，红色为正压 · 移动指针读取 Pa');
      data.pressure_Pa.forEach((row,i)=>row.forEach((v,k)=>{
        gc.fillStyle='hsl('+(v<0?203:18)+' 75% '+(94-57*Math.min(1,Math.abs(v)/bound))+'%)';
        gc.fillRect(k*540/w,i*240/h,Math.ceil(540/w),Math.ceil(240/h))
      }));
      field.onpointermove=e=>{const rect=field.getBoundingClientRect();let x=Math.floor((e.clientX-rect.left)/rect.width*w),y=Math.floor((e.clientY-rect.top)/rect.height*h);
         caption.textContent='第 '+(x+1)+' 列 · 第 '+(y+1)+' 行　'+fmt(data.pressure_Pa[y]?.[x])+' Pa　色标 ±'+fmt(bound,0)+' Pa'};
      box.append(node('h4',(cfg.road_only?'底盘下方表压':'装置下方表压')+' · 离地 '+(data.z_range_m?data.z_range_m.map(z=>fmt(z*1000,1)).join('–'):fmt(data.z_m*1000,1))+' mm · 第 '+data.step+' 步瞬时场'),field,caption);
    }
    stability(box,{...r.stability,chart:r.chart});
    box.append(action('导出试验 JSON',()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000)}))
 }
 function live(r){
    const box=node('div',null,'qaDetail');modal('迭代诊断 · 只读快照',box);stability(box,r)
 }
 return {editor,report,replay,windowTable,live}
})();
