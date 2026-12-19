'use strict';
const regionEfficiency=(()=>{
 const modes=['loads3d','efficiency','balance'];
 const titles={down_N:'下压力',drag_N:'阻力',front_down_N:'前轴',rear_down_N:'后轴',pitch_Nm:'俯仰力矩',
   pressure_down_N:'压力项',viscous_down_N:'黏性项',height_transfer_N:'阻力向后轴转移',balance_effect_pp:'前轴占比贡献'};
 const fields=['down_N','drag_N','front_down_N','rear_down_N'];
 const value=q=>q.delta||q.b;
 const number=(x,d=2)=>x==null?'—':(Math.abs(x)<.5*10**-d?0:x).toFixed(d);
 const signed=(x,d=2)=>x==null?'—':(x>=.5*10**-d?'+':'')+number(x,d);
 const share=p=>p==null?'—':number(p)+'%';
 function efficiency(r,pair){return pair?r.incremental_efficiency:r.efficiency}
 function badge(r,pair){
   const v=efficiency(r,pair);
   return v==null?(pair?r.tradeoff:'阻力 < 1 N'):signed(v)
 }
 function stat(name,label,sub){
   return add(node('div',null,'efStat'),node('span',name),node('strong',label),node('small',sub))
 }
 function svgElement(tag,attrs,text){
   const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
   for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
   if(text!=null)el.textContent=text;
   return el
 }
 function scatter(el,rows,key,pair,focus){
   const small=el.clientWidth<520,W=small?390:800,H=small?315:325;
   el.dataset.small=String(small);
   const svg=svgElement('svg',{viewBox:'0 0 '+W+' '+H,role:'group','aria-label':'阻力与下压力分区散点图'});
   const draw=(tag,attrs,text)=>{const n=svgElement(tag,attrs,text);svg.append(n);return n};
   const label=(x,y,t,anchor='middle',css='')=>draw('text',{x,y,'text-anchor':anchor,class:css},t);
   const l=52,r=W-22,t=33,b=H-44;
   function axis(k,from,to){
     const values=rows.map(q=>value(q)[k]),span=Math.max(1,...values.map(Math.abs));
     const step=10**Math.floor(Math.log10(span)),tick=[.1,.2,.25,.5,1,2,2.5,5].map(v=>step*v).find(v=>v>=span/(small?3:4));
     const a=-Math.ceil(Math.max(.24*span,...values.map(x=>-x))/tick),z=Math.ceil(Math.max(.24*span,...values)/tick);
     const at=n=>from+(to-from)*(n/tick-a+.25)/(z-a+.5);
     return {at,ticks:Array.from({length:z-a+1},(_,i)=>+(tick*(i+a)).toPrecision(4))}
   }
   const x=axis('drag_N',l,r),y=axis('down_N',b,t),u=x.at(0),v=y.at(0);
   for(const [x1,y1,x2,y2,c] of [[l,t,u,v,'#0ba992'],[u,t,r,v,'#488beb'],[l,v,u,b,'#b89953'],[u,v,r,b,'#e47150']]){
      draw('rect',{x:x1,y:y1,width:x2-x1,height:y2-y1,fill:c,opacity:'.085'})
   }
   for(const n of x.ticks){
     const px=x.at(n);draw('line',{x1:px,x2:px,y1:t,y2:b,class:n?'efGrid':'efZero'});label(px,b+16,n)
   }
   for(const n of y.ticks){
     const py=y.at(n);draw('line',{x1:l,x2:r,y1:py,y2:py,class:n?'efGrid':'efZero'});label(l-8,py+4,n,'end')
   }
   label(l,20,(pair?'Δ ':'')+'下压力 (N) ↑','start','efAxis');
   label(r,H-5,(pair?'Δ ':'')+'阻力 (N) →','end','efAxis');
   label(r,20,pair?'左上增载减阻　·　右上增载增阻':'向上增加下压　·　向右增加阻力','end');
   const pts=rows.map(q=>({q,x:x.at(value(q).drag_N),y:y.at(value(q).down_N)}));
   const picked=p=>p.q.key===key;
   const area=pts.map(p=>[p.x-9,p.y-9,p.x+9,p.y+9]);
   const marks=[];
   for(const p of pts.slice().sort((a,b)=>Number(picked(b))-Number(picked(a)))){
      if(marks.length>=(small?4:7)&&!picked(p))continue;
      const w=p.q.name.length*13+6;
      for(const off of [0,-20,20,-40,40])for(const dir of [1,-1]){
         if(marks.some(m=>m.p===p))continue;
         const x=p.x+13*dir,h=p.y+off,left=dir===1?x:x-w,right=left+w;
         if(h<t+6||h>b-4||left<l||right>r||area.some(([a,b,c,d])=>left<c&&right>a&&h-10<d&&h+10>b))continue;
         area.push([left,h-10,right,h+10]);marks.push({p,x,h,dir})
      }
   }
   for(const {p,x,h,dir} of marks){
     draw('line',{x1:p.x,y1:p.y,x2:x,y2:h,class:'efLeader'});
     label(x,h+4,p.q.name,dir===1?'start':'end',picked(p)?'efChosen':'efName')
   }
   for(const {x,y,q} of pts.slice().reverse().sort((a,b)=>Number(picked(a))-Number(picked(b)))){
      const s=value(q),tip=q.name+' · 下压力 '+signed(s.down_N)+' N · 阻力 '+signed(s.drag_N)+' N';
      const dot=draw('g',{role:'button',tabindex:0,'aria-label':tip,'aria-pressed':String(q.key===key),class:'efPoint'});
      dot.append(svgElement('title',{},tip),svgElement('circle',{cx:x,cy:y,r:q.key===key?8:5.8,
        fill:s.down_N>=0?s.drag_N<0?'#029f89':'#3b82df':s.drag_N<0?'#b89648':'#e67547'}));
      dot.onclick=()=>focus(q.key);
      dot.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();focus(q.key)}}
   }
   el.replaceChildren(svg)
 }
 function axles(el,sel,d){
   const a=d.reference,b=d.candidate,pair=!!a;
   const bars=sel?[...(pair?[['A',sel.a]]:[]),['B',sel.b]]:[...(pair?[['A',a]]:[]),['B',b]];
   const axes=['front_down_N','rear_down_N'];
   const span=Math.max(1,...bars.flatMap(([,r])=>axes.map(k=>Math.abs(r?.[k]||0))));
   const v=sel?value(sel):d.delta_loads||b;
   el.append(node('b',(sel?sel.name:'整车')+'　·　等效轴荷贡献 (N)','efTitle'));
   for(const k of axes){
      const group=node('section',null,'efBars');
      group.append(add(node('header'),node('b',titles[k]),node('strong',(pair?'Δ ':'')+signed(v[k])+' N')));
      for(const [role,s] of bars){
          const bar=node('i'),n=s?.[k]||0;
          bar.className=n<0?'efNeg':'efPos';
          bar.style.width=Math.abs(n)/span*50+'%';
          bar.style.left=(n<0?50+n/span*50:50)+'%';
          group.append(add(node('div'),node('span',role),add(node('div',null,'efTrack'),bar),node('b',s?signed(n):'未安装')))
      }
      el.append(group)
   }
   el.append(add(node('div',null,'efFoot'),node('span','← 升力 / 减载'),node('span','0'),node('span','下压 / 增载 →')))
 }
 function story(el,sel,d,balance){
    const a=d.reference,b=d.candidate,pair=!!a;
    const q=sel?value(sel):d.delta_loads||b;
    const head=add(node('header'),node('b',sel?.name||'整车合计'),node('small',pair?'B − A　'+q.tradeoff:'当前方案 B'));
    el.append(head);
    const stats=node('div',null,'efStats');
    if(balance){
      const effect=q.balance_effect_pp;
      stats.append(stat(pair?'前轴变化':'前轴贡献',signed(q.front_down_N)+' N','含阻力矩'),
          stat(pair?'后轴变化':'后轴贡献',signed(q.rear_down_N)+' N','含阻力矩'),
          stat('阻力引起的轴荷转移',signed(q.height_transfer_N)+' N','正值由前轴移向后轴'),
          stat('整车前轴占比'+(pair?'变化贡献':''),pair?(effect==null?'—':signed(effect)+' pp'):share(b.balance_pct),
            pair&&effect!=null?'正值表示平衡前移':'仅双轴非负且合计 ≥ 1 N'));
      el.append(stats);
      const split=d.delta_loads?.front_gain_pct;
      el.append(node('p',(pair?'A '+share(a.balance_pct)+'   →   ':'')+'B '+share(b.balance_pct)+'　整车前轴占比'+
          (pair&&split!=null?'。净增载中前轴占 '+share(split)+'。':'')))
    }else{
      const ratio=efficiency(q,pair),valid=ratio!=null;
      stats.append(stat(pair?'新增下压力':'下压力',signed(q.down_N)+' N','负值为'+(pair?'减载':'升力')),
        stat(pair?'新增阻力':'阻力',signed(q.drag_N)+' N',signed(q.drag_W/1000,3)+' kW 气动功率'),
        stat(pair?'增量效率':'下压 / 阻力',valid?signed(ratio):'—',valid?'每 1 N '+(pair?'增阻':'阻力')+'对应的下压 (N)':(pair?'增阻':'阻力')+'不足 1 N'),
        stat(pair?'前轴 / 后轴变化 (N)':'前轴 / 后轴 (N)',signed(q.front_down_N)+' / '+signed(q.rear_down_N),'含俯仰力矩'));
      el.append(stats);
      const ratioText=r=>r?.efficiency==null?'—':number(r.efficiency);
      el.append(node('p','整车下压 / 阻力　'+(pair?'A '+ratioText(a)+'　→　':'')+'B '+ratioText(b)))
    }
 }
 function setup({d,pair,deck,state,actions,chart,slots,summary,legend,grid,insight,menu,focus,paint,update}){
    const b=d.candidate,a=d.reference,sum=d.delta_loads||b;
    const controls=node('div',null,'efControls');
    const select=(id,label,items)=>menu(id,label,items.map(k=>[k,titles[k]]));
    const metric=select('efMetric','着色分量',['down_N','pressure_down_N','viscous_down_N','front_down_N','rear_down_N']);
    metric.options[0].textContent='总下压力';
    const local=menu('efLocal','着色方式',[['integral',pair?'分区差值　B − A':'分区合计'],['density','局部受力']]);
    const order=select('efOrder','按绝对值排序',[...fields,...pair&&sum.balance_effect_pp!=null?['balance_effect_pp']:[]]);
    const sort=add(node('label'),'按影响排序　',order);
    const component=add(node('label','分量'),metric);
    const coloring=add(node('label','着色方式'),local);
    controls.append(component,coloring,sort);actions.prepend(controls);
    for(const ctrl of [metric,local,order])ctrl.onchange=update;
    let prev='';
    function render(){
       const mode=state.mode,balance=mode==='balance',car=mode==='loads3d';
       if(prev!==mode){order.value=balance?'front_down_N':'down_N';prev=mode}
       component.hidden=coloring.hidden=metric.hidden=local.hidden=!car;sort.hidden=car;
       const k=car?metric.value:order.value;
       const ranked=d.rows.slice().sort((p,q)=>Math.abs(value(q)[k])-Math.abs(value(p)[k]));
       const sel=ranked.find(q=>q.key===state.key),q=sel?value(sel):sum;
       state.local=car&&local.value==='density';
       state.metric=k;
       state.values=Object.fromEntries(ranked.map(s=>[s.key,value(s)[k]]));
       state.span=Math.max(.0001,...Object.values(state.values).map(Math.abs));
       const warning=[a,b].some(r=>r?.quality==='QUALITY_WARNING');
       summary.classList.add('forceSummary');
       const title=balance?'轴荷平衡':car?titles[k]+(pair&&!state.local?'变化':'分布'):'空力效率';
       summary.replaceChildren(node('b',title),node('span',pair?(state.local?'A / B':'B − A'):'单方案'),
          node('span',b.speed_kmh+' km/h　·　0°　·　第 '+b.end_step+' 步','condition'),
          node('span',warning?'质量警告':'仅供趋势分析','warn'));
       deck.classList.toggle('loadView',car);
       legend.replaceChildren();chart.replaceChildren();
       if(car){
          for(const [i,s] of slots.entries()){
             const run=s.data.r,v=sel?run.regions.find(r=>r.key===sel.key):run;
             s.pane.querySelector('.rgProbe').hidden=true;s.canvas.hidden=false;s.cut.hidden=true;s.pane.classList.remove('flowCut');
             s.head.replaceChildren(node('b',(pair&&!i?'A　':'B　')+run.name),node('span',v?signed(v[k])+' N':'未安装'));
             s.note.textContent=sel?sel.name+' · '+titles[k]+'积分':'';
             s.canvas.title='拖动旋转，滚轮缩放，点击定位部位'
          }
          const span=state.local?b.q_Pa*(k==='viscous_down_N'?.015:1):state.span;
          const unit=state.local?' Pa':' N';
          const diff=pair&&!state.local;
          legend.append(node('span',(diff?'减载':'向上')+'　−'+number(span)+unit),
            node('i',null,'rgRamp'),node('span','+'+number(span)+unit+'　'+(diff?'增载':'向下')))
       }else{
          const plot=node('div',null,balance?'efAxles':'efPlot'),aside=node('div',null,'efRead');
          chart.append(plot,aside);
          if(balance)axles(plot,sel,d);else scatter(plot,ranked,state.key,pair,focus);
          story(aside,sel,d,balance);
          legend.append(node('span',balance?'横条共用零点和刻度 · 正值增加轮胎载荷 · 点击下表分解到部位':
            '每点代表一个部位 · 点击散点或表格联动 · '+(pair?'增量效率 = Δ下压力 / Δ阻力':'下压为正，升力为负')))
       }
       if(sel)legend.append(action('取消定位 ×',()=>focus('')));
       drawTable(ranked,k,car,balance);
       explain(sel,q,balance);
       paint()
    }
    function drawTable(rows,k,car,balance){
       const delta=pair?'Δ':'';
       const table=node('table'),head=node('thead'),body=node('tbody');
       const cols=balance?['front_down_N','rear_down_N','down_N','drag_N','height_transfer_N']:
         car&&!fields.includes(k)?[k,...fields]:fields;
       const names=cols.map(t=>delta+(t==='height_transfer_N'?'阻力转移':titles[t]));
       const ab=pair&&(car||balance)&&k!=='balance_effect_pp'?['A '+titles[k],'B '+titles[k]]:[];
       const extra=balance?(pair&&sum.balance_effect_pp!=null?['平衡 pp']:[]):[pair?'增量效率':'效率',delta+'功率 kW'];
       const labels=['部位',...ab,...names,...extra];
       // Keep reference and power columns available without compressing the deltas.
       const optional=new Set(car?[...ab.map((_,i)=>1+i),labels.length-1]:[]);
       for(let i=0;i<cols.length;i++)labels[1+ab.length+i]+=' N';
       const markDetails=row=>{for(const i of optional)row.cells[i].classList.add('extraValue')};
       head.append(add(node('tr'),...labels.map(t=>node('th',t))));markDetails(head.rows[0]);
       for(const r of rows){
          const v=value(r),tr=node('tr'),picked=state.key===r.key;
          const toggle=()=>focus(r.key);
          tr.classList.toggle('isPicked',picked);tr.onclick=toggle;tr.dataset.zone=r.key;
          const button=action(r.name,()=>{});button.onclick=e=>{e.stopPropagation();toggle()};button.setAttribute('aria-pressed',String(picked));
          const bar=node('i',null,v[k]>0?'up':'down');bar.style.width=100*Math.abs(v[k])/state.span+'%';
          tr.append(add(node('td'),bar,button));
          const values=ab.length?[number(r.a?.[k]),number(r.b?.[k])]:[];
          values.push(...cols.map(t=>signed(v[t])));
          if(balance){if(extra.length)values.push(signed(v.balance_effect_pp))}
          else values.push(badge(v,pair),signed(v.drag_W/1000,3));
          for(const x of values)tr.append(node('td',x));markDetails(tr);
          body.append(tr)
       }
       grid.replaceChildren(add(table,head,body))
    }
    function explain(sel,q,balance){
       const title=sel?.name||'整车合计';
       const expanded=insight.querySelector('details')?.open;
       const details=add(node('details'),node('summary','载荷明细与口径'));
       details.open=!!expanded;
       const lineStat=(label,val)=>add(node('div',null,'statLine'),node('span',label),node('strong',signed(val)+' N'));
       const [left,right]=balance?['front_down_N','rear_down_N']:['down_N','drag_N'];
       insight.replaceChildren(node('b',title),lineStat(titles[left]+(pair?'变化':''),q[left]),lineStat(titles[right]+(pair?'变化':''),q[right]));
       const gain=efficiency(q,pair);
       if(!balance){
          const text=gain==null?(pair?q.tradeoff:'阻力不足 1 N，隐藏效率。'):pair&&q.drag_N>=1?
              '每增加 1 N 阻力，'+(gain>=0?'获得 ':'减少 ')+number(Math.abs(gain))+' N 下压力。':'下压阻力比 '+number(gain);
          insight.append(node('p',text))
       }
       if(!sel)insight.append(node('p','末 100 步均值'+(pair?'差':'')+'　'+signed(d.mean_loads[left])+' / '+signed(d.mean_loads[right])+' N','minor'));
       insight.append(details);
       const note=(s,c)=>(c==='warn'?insight:details).append(node('p',s,c));
       const line=v=>fields.map(k=>titles[k]+' '+signed(v[k])).join('　')+' N';
       note((pair?'B − A　':'')+line(q));
       if(sel&&pair){
          for(const [role,r] of [['A',sel.a],['B',sel.b]])note(role+'　'+(r?line(r):'未安装，按零计差'))
       }
       if(balance){
          note('俯仰力矩 '+signed(q.pitch_Nm)+' N·m，轴距 '+number(b.wheelbase_m,3)+' m。阻力产生的力矩使后轴变化 '+signed(q.height_transfer_N)+' N，前轴取相反数。');
          note(pair&&sum.balance_effect_pp!=null?'分区平衡贡献以百分点计，求和得到整车前轴占比变化。':
              '任一轴有升力或合计不足 1 N 时隐藏前轴占比。负值表示升力，负增量表示减载。')
       }else{
          const ratio=efficiency(q,pair);
          note('垂向压力项 '+signed(q.pressure_down_N)+' N，黏性项 '+signed(q.viscous_down_N)+' N。'+
            (ratio==null?(pair?'增阻':'阻力')+'不足 1 N，隐藏比值。':(pair?'增量效率 ':'下压 / 阻力 ')+signed(ratio)+'。')+
            '气动功率 '+signed(q.drag_W/1000,3)+' kW。');
       }
       note('整车末 100 步均值'+(pair?'差':'')+'　'+line(d.mean_loads));
       if(d.opposite_sign.length)note(d.opposite_sign.map(k=>titles[k]).join('、')+'的末步与均值方向相反，慎判趋势。','warn');
       note('分区取末步，按表面位置与零件近邻归属。部位变化包含气流相互作用。','minor');
       for(const r of [a,b])if(r)for(const msg of r.notes)note(msg,'warn')
    }
    function resize(){
       const el=chart.querySelector('.efPlot');
       if(el&&el.dataset.small!==String(el.clientWidth<520))render()
    }
    return {render,controls,resize}
 }
 return {setup,modes}
})();
