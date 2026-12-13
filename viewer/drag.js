'use strict';
const dragUI=(()=>{
 const fields=[['Cd','整车 Cd',5],['CdA','阻力面积 CdA / m²',5],['drag_N','总阻力 / N',2],
   ['pressure_N','压力阻力 / N',2],['viscous_N','黏性阻力 / N',2],['Cd_pressure','压力分量 Cd',5],
   ['Cd_viscous','黏性分量 Cd',5],['power_W','克服风阻功率 / kW',3]];
 const fmt=(x,d=2)=>Number.isFinite(x)?x.toFixed(d):'—';
 function csv(set){
   const cols=['run_id','speed_kmh','yaw_deg','speed_ms','density_kg_m3','q_Pa','area_m2','projected_m2','cd_sd','cd_drift','cd_window_pass','quality','sha256'];
   const keys=fields.map(f=>f[0]);
   const rows=[['role',...cols,...keys]];
   for(const [k,v] of [['A',set.reference],['B',set.candidate]])if(v)rows.push([k,...cols.map(c=>v[c]),...keys.map(c=>v.values[c])]);
   if(set.delta)rows.push(['B-A',...cols.map(()=>''),...keys.map(c=>set.delta[c])]);
   const a=node('a');a.download='drag-'+set.candidate.run_id+'.csv';
   const body=rows.map(r=>r.map(c=>'"'+String(c??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
   a.href=URL.createObjectURL(new Blob(['\ufeff'+body],{type:'text/csv;charset=utf-8'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 function render(set){
   const box=node('section',null,'cdPanel'),a=set.reference,b=set.candidate;
   const hero=node('div',null,'cdHero');
   for(const [key,title] of [['Cd','整车 Cd'],['CdA','阻力面积 · m²'],['drag_N','总阻力 · N']]){
     const d=key==='drag_N'?2:5,x=set.delta?.[key];
     hero.append(add(node('div'),node('span',title),node('b',fmt(b.values[key],d)),node('small',a?'Δ '+(x>0?'+':'')+fmt(x,d):b.speed_kmh+' km/h · '+b.yaw_deg+'°')))
   }
   box.append(hero);
   const list=a?[a,b]:[b],peak=Math.max(...list.map(r=>r.values.drag_N),1);
   const bands=node('div',null,'cdBands');
   for(const r of list){
      const v=r.values;
      bands.append(add(node('div',null,'cdLine'),node('b',(a?r===a?'A　':'B　':'')+r.name),node('span',fmt(v.drag_N)+' N')));
      if(v.pressure_N>=0&&v.viscous_N>=0&&v.drag_N>0){
        const bar=node('div',null,'cdStack');
        for(const key of ['pressure_N','viscous_N']){
           const seg=node('span');seg.style.width=100*v[key]/peak+'%';bar.append(seg)
        }
        bands.append(bar,add(node('div',null,'cdKeys'),node('span','压力 '+fmt(v.pressure_N)+' N · '+fmt(100*v.pressure_N/v.drag_N,1)+'%'),
          node('span','黏性 '+fmt(v.viscous_N)+' N · '+fmt(100*v.viscous_N/v.drag_N,1)+'%')))
      }
   }
   box.append(bands);
   const grid=node('table'),body=node('tbody');
   const titles=a?['指标','A 参照','B 当前','Δ B − A']:['指标','当前'];
   grid.append(add(node('thead'),add(node('tr'),...titles.map(t=>node('th',t)))),body);
   const row=(name,cells)=>body.append(add(node('tr'),node('td',name),...cells.map(v=>node('td',v))));
   for(const [key,title,d] of fields){
      const div=key==='power_W'?1000:1;
      const cells=list.map(r=>fmt(r.values[key]/div,d));
      if(a)cells.push((set.delta[key]>0?'+':'')+fmt(set.delta[key]/div,d));
      row(title,cells)
   }
   for(const [key,title,d] of [['area_m2','原车参考面积 / m²',6],['projected_m2','当前投影面积 / m²',6],['cd_sd','窗口标准差 σ',6],['cd_drift','相邻窗口漂移',6]]){
     row(title,[...list.map(r=>fmt(r[key],d)),...a?['—']:[]])
   }
   box.append(add(node('div',null,'cdGrid'),grid));
   const footer=node('div',null,'cdFooter');
   const first=b.step_window[0],last=b.step_window[1];
   footer.append(node('b','整车 Cd = 总阻力 ÷ (动压 × 原车参考面积)'),
     node('div',b.speed_kmh+' km/h · '+b.yaw_deg+'° · 空气密度 '+b.density_kg_m3+' kg/m³ · 动压 '+fmt(b.q_Pa)+' Pa'),
     node('div','积分范围含车身、装配件和四轮，排除地面。第 '+first+'–'+last+' 步取均值。同车用固定面积比较，CdA = 总阻力 ÷ 动压。'));
   for(const r of list){
     footer.append(node('div',(a?r===a?'A　':'B　':'')+r.run_id+' · '+r.verified_steps+' 步核对一致 · 最大 Cd 误差 '+r.max_errors.coefficient.toExponential(2)
       +' · Cd 窗口'+(r.cd_window_pass===true?'通过':r.cd_window_pass===false?'未通过':'无判据'),r.cd_window_pass?'':'warn'))
   }
   if(list.some(r=>r.quality==='QUALITY_WARNING'))footer.append(node('div','算例有质量警告，数值仅供趋势比较。','warn'));
   const dl=action('导出阻力明细 CSV',()=>csv(set));dl.id='cdCSV';
   const regions=action('分区阻力与尾流 ↗',()=>{$('modal').close();return regionUI.open(b.run_id,a?.run_id)});
   const loads=action('下压力与效率 ↗',()=>{$('modal').close();return regionUI.open(b.run_id,a?.run_id,'efficiency')});
   footer.append(add(node('div',null,'rgLinks'),regions,loads,dl));box.append(footer);return box
 }
 async function open(run_id,reference=''){
   const wait=node('p','正在核对原始整车受力与系数记录…');
   modal('整车阻力分解',wait);
   try{
     const out=await tool('drag_report',{run_id,reference});
     if(wait.isConnected&&$('modal').open)wait.replaceWith(render(out))
   }catch(e){if(wait.isConnected){wait.textContent=e.message;wait.className='warn'}}
 }
 return {open}
})();
