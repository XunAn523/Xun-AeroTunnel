'use strict';
const regionUI=(()=>{
 const fmt=(n,d=2)=>n==null?'—':n.toFixed(d),sign=(x,d)=>x==null?'—':(x>0?'+':'')+fmt(x,d);
 const stations=[[-1,'纵向近中面'],[.05,'车尾后 0.05 L'],[.15,'车尾后 0.15 L'],[.30,'车尾后 0.30 L'],[.50,'车尾后 0.50 L'],[1,'车尾后 1.00 L']];
 const metrics=[['drag_N','总阻力'],['pressure_N','压力阻力'],['viscous_N','黏性阻力']];
 const modes=[['region','阻力贡献'],['loads3d','下压力'],['efficiency','空力效率'],['balance','轴荷平衡'],['density','局部阻力'],['wake','车尾流场'],['separation','分离迹象']];
 function menu(id,title,items){
   const el=node('select');el.id=id;el.ariaLabel=title;el.title=title;
   for(const [k,name] of items)option(el,String(k),name);
   return el
 }
 function csv(d){
   const cols=['faces','area_m2','drag_N','pressure_N','viscous_N','Cd','eligible_m2','reverse_m2',
     'down_N','pressure_down_N','viscous_down_N','front_down_N','rear_down_N','pitch_Nm','Cl','down_coeff',
     'drag_pitch_Nm','height_transfer_N','drag_W','efficiency','incremental_efficiency','balance_pct','balance_effect_pp','front_gain_pct','tradeoff'];
   const rows=[['role','run_id','step','type','region_or_station_L',...cols,'low_m2','mean_ux_ratio','quality','coverage','speed_kmh','q_Pa','reference_area_m2']];
   for(const [k,s] of [['A',d.reference],['B',d.candidate]])if(s){
     rows.push([k,s.run_id,s.end_step,'vehicle','total',...cols.map(c=>s[c]),'','',s.quality,'',s.speed_kmh,s.q_Pa,s.area_m2]);
     for(const f of s.regions)rows.push([k,s.run_id,s.end_step,'surface',f.name,...cols.map(c=>f[c]),'','',s.quality,'',s.speed_kmh,s.q_Pa,s.area_m2]);
     for(const p of s.wake)rows.push([k,s.run_id,s.end_step,'wake',p.station<0?'centre':p.station,...cols.map(c=>p[c]),p.low_m2,p.mean_ux_ratio,s.quality,p.coverage,s.speed_kmh,s.q_Pa,s.area_m2])
   }
   if(d.reference)rows.push(['B-A',d.candidate.run_id,d.candidate.end_step,'vehicle','total',...cols.map(c=>d.delta_loads[c]),'','','','',d.candidate.speed_kmh,d.candidate.q_Pa,d.candidate.area_m2]);
   if(d.reference)for(const f of d.rows)rows.push(['B-A',d.candidate.run_id,d.candidate.end_step,'surface',f.name,...cols.map(c=>f.delta[c]),'','','','','','','']);
   if(d.reference)for(const [i,f] of d.candidate.wake.entries()){
      const a=d.reference.wake[i];
      rows.push(['B-A',d.candidate.run_id,d.candidate.end_step,'wake',f.station<0?'centre':f.station,...cols.map(k=>f[k]==null?'':f[k]-a[k]),f.low_m2-a.low_m2,f.mean_ux_ratio-a.mean_ux_ratio,'','','','',''])
   }
   const link=node('a');link.download='regions-'+d.candidate.run_id+'.csv';
   link.href=URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(c=>'"'+String(c??'').replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
   link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 let dispose=null;
 async function open(tag,ref='',start='region'){
   dispose?.();
   const dlg=$('regDialog'),top=node('div',null,'rgTop'),panel=node('div',null,'rgPanel'),status=node('div','读取可用算例…','rgStatus');
   const close=action('关闭 ×',()=>dlg.close()),download=action('导出 CSV',()=>csv(report));
   close.id='rgClose';download.id='rgCSV';download.disabled=true;
   const a=menu('rgA','参照方案 A',[]),b=menu('rgB','当前方案 B',[]);
   top.append(node('b','整车流场分析'),node('span','A'),a,node('span','B'),b,download,close);
   dlg.replaceChildren(top,status,panel);
   desk.beginRegions();desk.placeRegions(top,a,b,download,close);
   const defaultMode=regionEfficiency.modes.includes(start)?'region':start;
   let seq=0,clear=()=>{},report;
   dispose=()=>{++seq;clear();dlg.onclose=null;panel.replaceChildren();dispose=null};
   dlg.onclose=dispose;
   let list;
   try{list=(await tool('engineering_cases')).items}catch(e){status.textContent=e.message;return}
   if(seq)return;
   const byVehicle=new Map();
   function caseOption(el,r,withSpeed){
      const same=list.some(x=>x!==r&&x.vehicle_id===r.vehicle_id&&x.scheme===r.scheme&&x.speed_kmh===r.speed_kmh);
      option(el,r.run_id,r.scheme+(withSpeed?' · '+r.speed_kmh+' km/h':'')+(same?' / '+r.run_id.slice(-4):''));
      el.lastElementChild.title=r.name+' · '+r.speed_kmh+' km/h · '+r.run_id;
   }
   for(const r of list){
      if(!byVehicle.has(r.vehicle_id)){
         const group=node('optgroup');
         group.label=fleet.find(v=>v.vehicle_id===r.vehicle_id)?.name||r.vehicle_id;
         b.append(group);byVehicle.set(r.vehicle_id,group)
      }
      caseOption(byVehicle.get(r.vehicle_id),r,true)
   }
   b.value=tag;
   if(!b.value){status.textContent='找不到已发布的完整末场。';return}
   function sync(reference){
     const row=list.find(x=>x.run_id===b.value);
     a.replaceChildren();option(a,'','单方案');
     const matches=list.filter(x=>x.vehicle_id===row.vehicle_id&&x.speed_kmh===row.speed_kmh&&x.backend===row.backend&&x.run_id!==row.run_id);
     for(const x of matches)caseOption(a,x,false);
     a.value=reference==='__single'?'':matches.find(x=>x.run_id===reference)?.run_id||matches.find(x=>x.run_id===row.baseline_id)?.run_id||'';
   }
   async function load(){
      for(const el of [a,b])el.title=el.selectedOptions[0]?.title||el.ariaLabel;
      clear();clear=()=>{};const n=++seq;panel.replaceChildren();download.disabled=true;status.hidden=false;
      status.textContent='核验归档并读取末步壁面力与尾流… 首次打开需要离线后处理，不会启动求解。';
      try{
        await desk.bindCase(list.find(r=>r.run_id===b.value),a.value);
        if(n!==seq)return;
        const d=await tool('region_report',{run_id:b.value,reference:a.value});
        if(seq!==n)return;
        const data=[d.reference,d.candidate].filter(Boolean).map(r=>({r}));
        report=d;
        clear=mount(panel,d,data,start,k=>{start=regionEfficiency.modes.includes(k)?k:defaultMode},download);
        status.hidden=true;dlg.scrollTop=0
      }catch(e){if(seq===n){status.replaceChildren(node('p',e.message),action('重试',load));panel.replaceChildren();$('rgBottom').replaceChildren(node('p','该组数据不可用，请更换方案或重试。'))}}
   }
   b.onchange=()=>{sync('');load()};a.onchange=load;sync(ref);await load()
 }
 function mount(host,d,fields,initial,onMode,download){
    const pair=!!d.reference,base=d.reference,b=d.candidate,L=b.bounds[1][0]-b.bounds[0][0];
    const modeBar=node('div',null,'rgBar'),actions=node('div',null,'rgActions'),deck=node('div',null,'rgDeck');
    const state={mode:initial,key:'',metric:'drag_N',az:.60,el:.32,scale:1,values:{},span:1};
    const metric=menu('rgMetric','阻力分量',metrics),plane=menu('rgPlane','尾流位置',stations);
    const arrows=action('方向箭头',()=>{vectors=!vectors;update()}),diff=action('速度差 B − A',()=>{difference=!difference;update()});
    const views=menu('rgCamera','三维视角',[['home','斜视'],['back','正后'],['side','侧面'],['base','底盘'],['top','顶面'],['front','正前']]);
    const free=new Option('自由','');free.disabled=true;views.append(free);
    const reset=action('↺',()=>{views.value='home';views.onchange();focus('')});
    reset.id='rgReset';reset.title=reset.ariaLabel='复位视角';
    const summary=node('div',null,'rgSummary'),legend=node('div',null,'rgLegend'),lower=node('div',null,'rgLower');
    const grid=node('div',null,'rgTable'),insight=node('div',null,'rgInsight');
    let vectors=true,difference=false,frame=0,dead=false;
    const tabs=modes.map(([k,name])=>{
       const t=action(name,()=>{onMode(k);if(!regionEfficiency.modes.includes(state.mode)||!regionEfficiency.modes.includes(k))state.key='';state.mode=k;update()});t.dataset.regionMode=k;modeBar.append(t);return t
    });
    actions.append(metric,views,reset,plane,arrows,diff);modeBar.append(actions);
    deck.classList.toggle('pairView',pair);lower.append(grid,insight);
    const chart=node('div',null,'efChart');
    const message=node('div',null,'rgStatus'),controller=new AbortController();
    host.append(summary,message,deck,chart,legend);
    let ready=false,busy=false,failed=false;
    const slots=fields.map((data,i)=>{
       const pane=node('div',null,'rgView'),head=node('div',null,'rgName'),canvas=node('canvas'),cut=node('canvas'),note=node('div',null,'rgNote');
       canvas.className='rgCar';cut.className='rgCut';cut.hidden=true;canvas.ariaLabel=data.r.name+' 可旋转三维视图';
       const probe=node('div',null,'rgProbe');probe.hidden=true;
       pane.append(head,canvas,cut,note,probe);deck.append(pane);
       const slot={pane,head,canvas,cut,renderer:null,note,data};
       pane.hidden=true;
       let down;
       canvas.onpointerdown=e=>{down=[e.clientX,e.clientY,state.az,state.el];canvas.setPointerCapture(e.pointerId)};
       canvas.onpointermove=e=>{
          if(!down)return;
          if(Math.hypot(e.clientX-down[0],e.clientY-down[1])<3)return;
          views.value='';state.az=down[2]-(e.clientX-down[0])*.009;
          state.el=Math.max(-1.57,Math.min(1.57,down[3]+(e.clientY-down[1])*.009));
          workSession.schedule();paint(true)
       };
       canvas.onpointerup=e=>{
          if($('pickRegion')?.checked!==false&&down&&Math.hypot(e.clientX-down[0],e.clientY-down[1])<4)focus(slot.renderer.pick(e));
          down=null;paint()
       };
       canvas.onpointercancel=()=>{down=null;paint()};
       canvas.onwheel=e=>{e.preventDefault();state.scale=Math.max(.6,Math.min(4,state.scale*Math.exp(-.001*e.deltaY)));workSession.schedule();paint()};
       return slot
    });
    async function fetchGeometry(){
       if(ready||busy||deck.hidden||dead)return;
       busy=true;failed=false;download.disabled=true;
       message.hidden=false;message.textContent='读取三维壁面与尾流… 可直接切换空力效率或轴荷平衡。';
       try{
          const data=await Promise.all(fields.map(s=>regionView.read(s.r,controller.signal)));
          if(dead)return;
          for(const [i,s] of slots.entries()){
             Object.assign(s.data,data[i]);
             s.renderer=regionView.surface(s.canvas,s.data);
             s.canvas.dataset.backend=s.renderer.backend
          }
          ready=true;
          for(const s of slots)s.pane.hidden=false;
          message.hidden=true;paint()
       }catch(e){
          if(dead)return;
          for(const s of slots){s.renderer?.close();s.renderer=null}
          failed=true;
          message.replaceChildren(node('span',e.message+'。仍可查看表格、效率图和轴荷平衡。 '),action('重试加载三维',fetchGeometry))
       }finally{
          busy=false;if(!dead)download.disabled=false
       }
    }
    function paint(fast=false){
       cancelAnimationFrame(frame);if(deck.hidden||!ready)return;
       frame=requestAnimationFrame(()=>{
          if(dead)return;
          if(state.mode==='wake'){
            let prev=null;
            for(const [i,s] of slots.entries()){
              prev=regionView.wake(s.cut,s.data,+plane.value,vectors,difference&&i?prev:null)
            }
          }else{
            const points=slots.filter(s=>s.canvas.clientWidth).map(s=>s.data.pos);
            for(const s of slots)if(s.canvas.clientWidth)s.renderer.draw(state,fast,points)
          }
       })
    }
    const observer=new ResizeObserver(()=>{if(!deck.hidden)paint();else if(state.mode==='efficiency'&&!dead)loads.resize()});observer.observe(deck);observer.observe(chart);for(const slot of slots)observer.observe(slot.canvas);
    views.onchange=()=>{
       if(!views.value)return;
       [state.az,state.el]=({home:[.6,.32],side:[0,0],base:[0,-1.57],top:[0,1.57],front:[-Math.PI/2,0],back:[Math.PI/2,0]})[views.value];
       state.scale=1;paint()
    };
    function focus(key){
       state.key=key&&state.key!==key?key:'';update();
       const row=grid.querySelector('.isPicked');
       if(row)grid.scrollTop=Math.max(0,row.getBoundingClientRect().top-grid.getBoundingClientRect().top+grid.scrollTop-grid.clientHeight*.45)
    }
    const loads=regionEfficiency.setup({d,pair,deck,state,actions,chart,slots,summary,legend,grid,insight,menu,focus,paint,update});
    function update(){
      summary.classList.remove('forceSummary');deck.classList.remove('loadView');
      const mode=state.mode,wake=mode==='wake',separation=mode==='separation',density=mode==='density';
      metric.hidden=separation||wake;views.disabled=reset.disabled=wake;
      plane.hidden=arrows.hidden=!wake;diff.hidden=!wake||!pair;
      arrows.setAttribute('aria-pressed',String(vectors));diff.setAttribute('aria-pressed',String(difference));
      for(const el of tabs)el.setAttribute('aria-pressed',String(mode===el.dataset.regionMode));
      state.local=false;
      desk.regionControls(mode,tabs,actions,lower,deck,pair);
      const isLoad=regionEfficiency.modes.includes(mode);
      chart.hidden=mode!=='efficiency'&&mode!=='balance';
      deck.hidden=!chart.hidden;
      message.hidden=deck.hidden||ready;
      if(!failed&&!ready&&!deck.hidden)fetchGeometry();
      download.disabled=busy&&!deck.hidden;
      if(deck.hidden)views.disabled=reset.disabled=true;
      metric.hidden=metric.hidden||isLoad;
      loads.controls.hidden=!isLoad;
      grid.classList.toggle('efTable',isLoad);
      if(isLoad)return loads.render();
      const k=separation?'reverse_m2':metric.value,unit=separation?' m²':' N',dig=separation?4:2;
      const sorted=d.rows.slice().sort((x,y)=>(y.delta||y.b)[k]-(x.delta||x.b)[k]);
      state.metric=k;state.values=Object.fromEntries(sorted.map(s=>[s.key,(s.delta||s.b)[k]]));
      state.span=Math.max(.0001,...Object.values(state.values).map(Math.abs));
      const selected=sorted.find(s=>s.key===state.key);
      const station=+plane.value;
      const nums=q=>q.wake.find(v=>v.station===station);
      const reversed=r=>r.regions.reduce((s,x)=>s+x.reverse_m2,0);
      const total=r=>r.regions.reduce((s,x)=>s+x[k],0);
      const label=separation?'逆剪切面积':metric.selectedOptions[0].textContent;
      const peak=sorted[0];
      summary.replaceChildren(node('b',b.speed_kmh+' km/h · 0° · 第 '+b.end_step+' 步'),
         node('span',pair?'B − A　整车阻力 '+sign(d.delta_N)+' N':'整车阻力 '+fmt(b.drag_N)+' N'),
         node('span',(wake?'车长 L = '+fmt(L,3)+' m':selected?selected.name+' '+(pair?'Δ ':'')+sign(state.values[selected.key],dig)+unit:
            peak&&state.values[peak.key]>0?(pair?'增幅最大　':'最大正贡献　')+peak.name+' '+sign(state.values[peak.key],dig)+unit:'')),
         node('span','仅供趋势分析 · 保留算例质量警告','warn'));
      for(const [i,s] of slots.entries()){
         const q=s.data.r,delta=wake&&difference&&i;
         s.pane.querySelector('.rgProbe').hidden=true;
         s.canvas.hidden=wake;s.cut.hidden=!wake;s.pane.classList.toggle('flowCut',wake);
         const target=q.regions.find(v=>v.key===state.key);
         const shown=selected?target?.[k]:total(q);
         s.head.replaceChildren(node('b',delta?'B − A　纵向速度差':(pair&&i===0?'A　':'B　')+q.name),node('span',wake?
           (station<0?'纵向 · Y +1 mm':'尾后 '+fmt(L*station,2)+' m'):(shown==null?'未安装':fmt(shown,dig)+unit)));
         s.note.textContent=wake?(delta?'暖色为减速 · 冷色为加速 · 空白处无共同流体单元':
            '回流 '+fmt(nums(q).reverse_m2,3)+' m²　低速 '+fmt(nums(q).low_m2,3)+' m²'):
            (selected?selected.name+' · '+label:separation?'逆向剪切 '+fmt(reversed(q),4)+' m²':label+' · 点击车身定位分区')+'　拖动旋转 · 滚轮缩放'
      }
      legend.replaceChildren();
      const chip=(text,cl)=>{const dot=node('i');dot.style.background=cl;legend.append(add(node('span'),dot,text))};
      if(wake){
         chip('回流 Ux < 0','#ef384b');chip('低速区','#ffa93a');chip('接近来流','#21b8c6');chip('加速区','#203c91');
         legend.append(node('span',station<0?'车头 ←　虚线为原车尾端　→ 下游':'从车后向前看 · 左右对应车辆左右'));
         if(pair&&difference)legend.append(node('b','B − A · 红色减速 / 蓝色加速 · ±0.4 U∞'))
      }else if(separation){
         for(const [text,c] of [['顺向剪切','#49b0c9'],['近零剪切','#ffcf43'],['逆向剪切','#ff3f24'],['未判定','#667485']])chip(text,c)
      }else{
         const limit=density?b.q_Pa*(k==='viscous_N'?.015:1):state.span,units=density?' Pa':' N';
         legend.append(node('span',(density?'单位面积纵向受力':pair?'分区差值 B − A':'分区积分')+'　−'+fmt(limit,2)+units),node('i',null,'rgRamp'),node('span','+'+fmt(limit,2)+units),
           node('span',density?'蓝色负向 · 红色正向 · 两图共用色标':pair?'蓝色减阻 · 红色增阻 · 同一区域两图同色':'蓝色负向 · 红色正向'))
      }
      if(state.key&&!wake)legend.append(action('取消定位 ×',()=>focus('')));
      const table=node('table'),head=node('thead'),body=node('tbody');
      const titles=wake?['尾流截面',...pair?['A 回流 m²']:[],'B 回流 m²',...pair?['Δ 回流 m²']:[],'B 低速 m²','B 均速比']:
       ['部位 · '+unit,...pair?['A','B','Δ B − A']:['当前'],...separation?['B 有效面积']:['压力 '+(pair?'Δ':''),'黏性 '+(pair?'Δ':''),'Cd '+(pair?'Δ':'')]];
      head.append(add(node('tr'),...titles.map(t=>node('th',t))));table.append(head,body);
      const row=(name,cells,on,fn,value,span)=>{
         const tr=node('tr');tr.classList.toggle('isPicked',on);tr.onclick=fn;
         const btn=action(name,()=>{});btn.onclick=e=>{e.stopPropagation();fn()};
         const td=add(node('td'),btn);
         if(value!=null){
            const bar=node('i');bar.style.width=100*Math.abs(value)/span+'%';bar.className=value>0?'up':'down';td.append(bar)
         }
         tr.append(td,...cells.map(v=>node('td',v)));body.append(tr)
      };
      if(wake){
        for(const [i,s] of b.wake.entries()){
          const a=base?.wake[i];
          row(stations[i][1],[...pair?[fmt(a.reverse_m2,3)]:[],fmt(s.reverse_m2,3),...pair?[sign(s.reverse_m2-a.reverse_m2,3)]:[],fmt(s.low_m2,3),fmt(s.mean_ux_ratio,3)],
             station===s.station,()=>{plane.value=s.station;update()})
        }
      }else{
        for(const s of sorted){
          const val=s.delta||s.b,vals=[...pair?[fmt(s.a?.[k],dig)]:[],fmt(s.b?.[k],dig),...pair?[sign(val[k],dig)]:[]];
          vals.push(...separation?[fmt(s.b?.eligible_m2,4)]:[sign(val.pressure_N),sign(val.viscous_N),sign(val.Cd,5)]);
          row(s.name,vals,s.key===state.key,()=>focus(s.key),val[k],state.span)
        }
      }
      grid.replaceChildren(table);
      insight.replaceChildren(node('b',wake?'尾流截面读数':separation?'逆剪切与分离迹象':'分区阻力解读'));
      const note=(s,cl='')=>insight.append(node('p',s,cl));
      if(wake){
        const q=nums(b);
        if(pair)note('B 相对 A 回流面积 '+sign(q.reverse_m2-nums(base).reverse_m2,4)+' m²，低速面积 '+sign(q.low_m2-nums(base).low_m2,4)+' m²。');
        note('指向截面可看速度和坐标。B 流体面积 '+fmt(q.area_m2,3)+' m²，测量窗口面积比 '+fmt(q.coverage*100,2)+'%。');
        note('颜色表示纵向速度 Ux 与来流速度 U∞ 的比值。低速区取 Ux < 0.8 U∞，包含回流。箭头表示截面内速度分量。');
        note('纵向面向右偏移 1 mm 以避开网格共面，仅统计尾后 1 倍车长。横截面宽约 1.3 倍车宽，高为 1.35 倍车高。按窗口裁剪并以面积加权。')
      }else if(separation){
        if(pair)note('B 相对 A 的逆向剪切面积变化 '+sign(reversed(b)-reversed(base),4)+' m²。增减也受到新增表面面积影响。');
        note('仅对非轮胎壁面，将剪切力投影到局部顺流切向。红色表示近壁逆流迹象，黄色标记剪切接近零。');
        note('逆向剪切可能来自分离、三维涡或局部绕流。请结合尾流回流区域判断，不能据此确定精确分离线。');
        note('切向投影长度低于 0.5 的位置和车轮显示为灰色。近零阈值为动压的 0.01%。')
      }else{
        if(pair){
           const v=d.rows.filter(s=>s.delta.drag_N>0).slice(0,3);
           if(v.length)note('增阻主要集中在 '+v.map(s=>s.name+' '+sign(s.delta.drag_N)+' N').join('、')+'。');
           note('末步整车差 '+sign(d.delta_N)+' N，末 100 步均值差 '+sign(b.mean_drag_N-base.mean_drag_N)+' N。')
        }
        note('按原车车轴、表面朝向和高度分区。零件按装配 STL 近邻归属，接缝处存在不确定性。缺装部件以零计差。');
        note('差值图中蓝色表示减阻。单个方案中的负阻力表示沿行驶方向的局部作用力。分区带符号求和。');
        note('整车分区积分最大闭合误差 '+Math.max(b.closure_N,base?.closure_N||0).toExponential(2)+' N。')
      }
      for(const s of fields)for(const msg of s.r.notes)note(msg,'warn');
      note('原始稳态末场 · 零新增求解 · '+fields.map(s=>s.r.run_id).join(' / '),'minor');
      paint()
    }
    plane.onchange=metric.onchange=update;
    update();
    const restore=workSession.regionState(d);if(restore){
       const {controls,...view}=restore;Object.assign(state,view);
       for(const [id,value] of Object.entries(controls||{})){
          const el=$(id);if(el?.matches('#rgCamera,#rgOptions select')&&[...el.options].some(o=>o.value===value))el.value=value
       }
       update()
    }
    workSession.trackRegion(state,d);desk.regionNote(d,focus);
    return ()=>{workSession.clearRegion(state);dead=true;controller.abort();cancelAnimationFrame(frame);observer.disconnect();slots.forEach(s=>s.renderer?.close())}
 }
 return {open}
})();
