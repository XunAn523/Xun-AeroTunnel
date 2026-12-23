export const $=id=>document.getElementById(id);
export const text=(id,t)=>$(id).textContent=t;
const icons={
overview:'M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z',
wind:'M3 8h11a3 3 0 1 0-3-3 M2 12h17a2.5 2.5 0 1 0-2-4 M4 16h10a3 3 0 1 1-3 3',
surface:'M3 6l9-4 9 4-9 4z M3 11l9 4 9-4 M3 16l9 4 9-4',
mesh:'M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5v10 M16.5 4.5l-9 5v10 M3 12l9 5 9-5',
graph:'M3 3v18h18 M6 15l4-5 4 3 6-8 M16 5h4v4',
download:'M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5',
camera:'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
help:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M9.4 9a2.7 2.7 0 1 1 4.3 2.2c-1.2.8-1.7 1.1-1.7 2.4 M12 17h.01',
spin:'M16 6c3 .9 5 2.7 5 5 0 3-4 6-9 6s-9-3-9-6c0-2.6 3-5 7-5.5 M7 3l3.5 2.5L8 9 M14 14l-3 3 3 3',
full:'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6',
close:'M5 5l14 14M5 19L19 5',arrow:'M4 12h16 M14 6l6 6-6 6',
bars:'M4 20v-9 M9 20V5 M14 20V9 M19 20V2'
};
export const data=JSON.parse($('packed').textContent);$('packed').remove();
export const m=data.meta, num=(n,d=1)=>Number(n).toFixed(d);
export const scales={speed:['#403b9a','#2272b6','#008d83','#cc8822','#b3442a'],cp:['#17397c','#2582c3','#8dcae1','#f1f0de','#ed9961','#c33239']};
export function array(s,kind=Float32Array){
  const raw=atob(s),a=new Uint8Array(raw.length);
  for(let i=0;i<raw.length;i++)a[i]=raw.charCodeAt(i);
  return new kind(a.buffer)
}
export const row=(l,n)=>'<div class="kv"><span>'+l+'</span><b>'+n+'</b></div>';
const signed=(n,d)=>(n>0?'+':'')+num(n,d);
function metric(label,key,unit,precision,extra){
  const a=m.stats[key],up=a.drift>=0,d=data.series[key].slice(-200);
  const max=Math.max(...d),min=Math.min(...d);
  const path=d.map((v,i)=>[i*300/(d.length-1),33-30*(v-min)/(max-min||1)].join(',')).join(' ');
  return '<div class="metric card" title="末 100 步均值，Δ 为相对上一个 100 步的变化。曲线为末 200 步。"><div class="row"><h3>'+label+' <small>'+unit+'</small></h3><span class="val">'+num(a.mean,precision)+'</span></div>'+
  '<div class="subrow"><span>'+extra+'</span><span class="delta '+(up?'up':'down')+'">Δ '+signed(a.drift,precision)+'</span></div>'+
  '<svg class="spark" viewBox="0 0 300 36" preserveAspectRatio="none" aria-hidden="true"><polyline vector-effect="non-scaling-stroke" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.55" stroke="'+(up?'#139152':'#d45043')+'" points="'+path+'"/></svg></div>'
}
export function initialize(){
  document.querySelectorAll('[data-icon]').forEach(e=>{
    if(e.title)e.setAttribute('aria-label',e.title);
    e.insertAdjacentHTML('afterbegin','<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="'+icons[e.dataset.icon]+'"/></svg>')
  });
  if(m.preview)return;
  const s=m.stats;
  $('stats').innerHTML=metric('阻力系数','Cd','Cd',4,num(s.drag_N.mean)+' N')+metric('升力系数','Cl','Cl',4,num(s.lift_N.mean)+' N')+
    metric('前轴增载','front_down_N','N',1,'Cl,f '+signed(s['Cl(f)'].mean,4))+metric('后轴增载','rear_down_N','N',1,'Cl,r '+signed(s['Cl(r)'].mean,4));
  text('foot','OpenFOAM v2412   /   '+m.case+'   ·   第 '+m.step_window.join('–')+' 步均值   ·   Δ 与前 100 步比较');
  if(!m.floor_geometry)$('historic').innerHTML='<a class="tag blue" href="../cayman-qv8oi07i/Cayman.html">112 mm 旧版 · 新算例 ↗</a>';
  const u=m.underbody;
  text('wallHeight',num(1000*m.mesh_clearance_m,2)+' mm');
  text('height',num(1000*m.clearance_m,2)+' mm');
  text('sectionHelp','点柱形图定位。采样窗口宽 1 m，高 '+num(u.height_m*1000,0)+' mm。上方数值为平均流速，流量只计窗口内的纵向分量。');
  const select=(i)=>{
    const station=u.stations[i];
    text('readout',num(station.mean_speed_mps,2));text('position','X = '+num(station.x_m)+' m');
    text('flux',num(station.partial_Q_m3s,3)+' m³/s');
    Array.from($('stations').children).forEach((b,j)=>{b.classList.toggle('active',i===j);b.setAttribute('aria-pressed',i===j)});
  };
  const max=Math.max(...u.stations.map(s=>s.mean_speed_mps));
  u.stations.forEach((a,i)=>{
    let b=document.createElement('button');
    if(a.available===false){b.disabled=true;b.textContent=num(a.x_m)+' —';b.title='采样窗口与几何干涉';$('stations').appendChild(b);return}
    b.title='X = '+num(a.x_m)+' m   ·   '+num(a.mean_speed_mps,2)+' m/s';
    b.innerHTML='<span style="height:'+Math.round(a.mean_speed_mps/max*48)+'px"></span>'+num(a.x_m);
    b.onclick=()=>{select(i);window.dispatchEvent(new CustomEvent('stationselect',{detail: i}))};$('stations').appendChild(b)
  });
  select(3);
  const pass=Object.values(m.loads_pass).every(Boolean);
  text('quality',(pass?'载荷达标':'载荷未完全稳定')+' · '+(m.residual_pass?'残差达标':'残差未达标')+'。'+(m.checkMesh_allGeometry?'':'扩展几何检查存在凹单元。'));
  $('metrics').innerHTML=row('体网格单元',m.cells.toLocaleString('en-US'))+row('近壁 y⁺ 30–100 面积',num(m.area_fraction_30_100*100)+'%');
  $('velocityScale').style.background='linear-gradient(90deg,'+scales.speed.join(',')+')';
  const detail=()=>row('求解器','OpenFOAM v2412 · SST')+row('流速 / 偏航角',num(m.speed_mps||30,2)+' m/s · 0°')+row('地面 / 轮面','移动地面 · 旋转壁面')+row('参考面积',num(m.area_m2,5)+' m²')+row('车底流线',data.low.length+' 条')+row('最低点高度',num(1000*m.clearance_m,2)+' mm')+(m.floor_agreement?row('底盘高度误差中位数',num(m.floor_agreement.median_abs_mm,2)+' mm'):'')+row('表面多边形',m.wall_faces.toLocaleString('en-US'))+
    row('最大偏斜度',num(m.peak_skewness,3))+row('最大非正交角',num(m.peak_nonorthogonality_deg,2)+'°')+
    row('扩展检查凹单元',(m.face_plane_diagnostic.flagged||0).toLocaleString('en-US'))+row('末百步最大流量不平衡',m.max_flux_error_100.toExponential(2))+
    row('压力初始残差中位数',m.median_residuals.p.toExponential(2))+
    ['Cd','Cl','Cl(f)','Cl(r)'].map(k=>row(k+' 漂移 / 标准差',signed(s[k].drift,5)+' / '+num(s[k].sd,5))).join('')+
    (m.floor_agreement?'<p class="note rule">底盘误差来自原始 OBJ 与求解壁面上相应位置的 '+m.floor_agreement.samples+' 个高度差绝对值。详情见高度对照表。</p>':'')+'<p class="note rule">稳态迭代步不代表时间。车身封闭、轮胎和轮拱简化，未做实车对标。正升力向上，轴荷为负代表该轴减载。</p>';
  const help='<p>拖动旋转，滚轮缩放，右键平移，双击恢复初始视角。在压力视图悬停查看局部 Cp 和表压。</p><p>选择「底盘气流」可从下方查看，保留通过车底前、中、后三个检查位置的流线。可分别控制车身周围和车底通道。标记仅指示气流走向，运动速度不代表真实时间。</p><p>上方卡片显示末 100 步均值。Δ 是与前一百步的差，绿色为上升，红色为下降。曲线各自缩放，横轴为末 200 步。</p>';
  const links=[['逐步载荷与残差','iterations.csv'],['车底截面采样','underbody.csv'],['数值复核','summary.json'],['压力图','pressure.png'],['完整 OpenFOAM 算例','case.zip']];
  if(m.floor_geometry)links.splice(2,0,['底盘原始高度对照','height_checks.csv'],['封闭计算表面 STL','geometry.zip']);
  const dialogs={help:['视图操作',help],details:['计算工况与质量',detail()],files:['导出数据',links.map(([l,n])=>'<a href="'+n+'" download>'+l+'<small>'+n+' ↓</small></a>').join('')]};
  document.querySelectorAll('[data-dialog]').forEach(b=>b.onclick=()=>{
    const [title,html]=dialogs[b.dataset.dialog];text('dialogTitle',title);$('dialogContent').innerHTML=html;$('dialog').showModal()
  });
  $('close').onclick=()=>$('dialog').close();
  $('dialog').onclick=e=>{if(e.target===$('dialog'))$('dialog').close()};
}
export function indicators(mode,view){
  document.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('active',b.dataset.mode===mode);b.setAttribute('aria-pressed',b.dataset.mode===mode)});
  document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
  const scale=$('scale'),d=Number(scale.dataset.delta);
  scale.replaceChildren();
  scale.classList.toggle('cpScale',mode==='cp'&&!m.preview);
  if(m.preview)scale.textContent=typeof m.preview==='string'?m.preview:'几何预览 · 未求解';
  else if(mode!=='cp')scale.textContent='表面网格　'+m.wall_faces.toLocaleString('en-US')+' 个面';
  else{
    const label=document.createElement('b'),ramp=document.createElement('div');
    label.textContent=d?'ΔCp · B − A':'压力系数 Cp';
    ramp.className='ramp';
    // The renderer maps zero to the fourth stop for both Cp and ΔCp.
    const factor=Number(scale.dataset.factor)||1;
    const ticks=(d?[-d,-d*2/3,-d/3,0,d/2,d]:[-1.5,-1,-.5,0,.5,1]).map(v=>v*factor);
    const percent=v=>d?50+50*v/d/factor:100*(1.5+v/factor)/2.5;
    ramp.style.background='linear-gradient(90deg,'+scales.cp.map((c,i)=>c+' '+percent(ticks[i])+'%').join(',')+')';
    for(const n of d?[-d,-d/2,0,d/2,d].map(v=>v*factor):ticks){
      const tick=document.createElement('span');
      tick.textContent=(d&&n>0?'+':'')+String(+n.toFixed(4)).replace('-','−');
      tick.style.left=percent(n)+'%';if(!n)tick.className='zero';
      ramp.append(tick)
    }
    const marker=document.createElement('i');marker.hidden=true;ramp.append(marker);
    scale.append(label,ramp);
    if(d){const key=document.createElement('small');key.textContent='灰色未匹配';scale.append(key)}
  }
  $('tip').style.display='none';
}
export function pressureProbe(value,x,y,span){
  const tip=$('tip'),marker=$('scale').querySelector('.ramp i');
  if(marker){
    marker.hidden=!Number.isFinite(value);
    if(!marker.hidden)marker.style.left=Math.min(100,Math.max(0,span?50+50*value/span/(+$('scale').dataset.factor||1):40*(1.5+value/(+$('scale').dataset.factor||1))))+'%'
  }
  if(value==null){tip.style.display='none';return}
  const q=m.dynamic_pressure_Pa??(m.density_kg_m3*m.speed_mps**2/2);
  tip.textContent=Number.isFinite(value)?(span?'ΔCp ':'Cp ')+value.toFixed(3)+(Number.isFinite(q)?'  /  '+Math.round(q*value)+' Pa':''):'未匹配';
  tip.style.display='block';
  tip.style.left=Math.max(2,Math.min($('stage').clientWidth-tip.offsetWidth-3,x+12))+'px';
  tip.style.top=Math.max(2,Math.min($('stage').clientHeight-tip.offsetHeight-3,y+10))+'px'
}
export function sceneCondition(){
  return [Number.isFinite(m.speed_mps)?+(3.6*m.speed_mps).toFixed(1)+' km/h':'',Number.isFinite(m.yaw_deg)?m.yaw_deg+'° 偏航':''].filter(Boolean).join('　·　')
}
export function chooseFlows(view){
  if(view==='base'){
    $('lowFlow').checked=true;$('flow').checked=false;
  }else if(view==='home'){
    $('lowFlow').checked=$('flow').checked=true;
    if(+$('density').value<15){$('density').max=data.low.length+data.lines.length;$('density').value=36}
  }
}
export function counts(){
  const active=$('flow').checked?data.lines.length:0;
  const low=$('lowFlow').checked?data.low.length:0;
  const n=Math.min(active+low,+$('density').value);
  const below=low?Math.min(low,Math.max(n-active,Math.round(n*(active?.38:1)))):0;
  const slider=$('density');
  if(active+low>0)slider.max=active+low;
  $('density').disabled=$('motion').disabled=!n;text('count',n);
  text('visibleCount','车底 '+below+' / '+data.low.length);
  return [n-below,below];
}
