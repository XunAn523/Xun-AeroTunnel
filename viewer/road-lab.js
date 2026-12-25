'use strict';
// The existing right-hand inspectors own both panels. No extra page or dialog.
const roadLab=(()=>{
 const by=id=>document.getElementById(id),last=()=>windows().at(-1)?.tunnel;
 const create=(tag,id,cls)=>Object.assign(document.createElement(tag),{id,className:cls});
 const motion=create('details','roadMotion','gpuLab roadLab');
 const flex=create('details','roadFlex','gpuLab roadLab');
 const profile=create('details','roadConfig','');
 const presets=[
   ['整车参数',[['mass_kg','质量 kg'],['front_pct','前轴配重 %'],['cg_mm','重心高度 mm'],['unsprung_kg','单轮非簧载 kg']]],
   ['轮心弹簧与阻尼',[['front_rate','前轮刚度 N/mm'],['rear_rate','后轮刚度 N/mm'],['front_damper','前阻尼 N·s/m'],['rear_damper','后阻尼 N·s/m'],['tyre_rate','轮胎刚度 N/mm'],['arb_rate','防倾耦合 N/mm'],['bump_mm','压缩限位 mm'],['droop_mm','回弹限位 mm']]],
   ['动作输入',[['road_mm','路面凸起 mm'],['acceleration','峰值加速度 m/s²']]],
   ['等效翼梁与支架',[['wing_E_GPa','翼梁弹性模量 GPa'],['wing_I_cm4','翼梁截面惯性矩 cm⁴'],['wing_c_mm','翼梁外缘距 mm'],['bracket_E_GPa','支架弹性模量 GPa'],['bracket_I_cm4','支架惯性矩 cm⁴'],['bracket_area_mm2','支架截面积 mm²'],['bracket_c_mm','支架外缘距 mm']]]
 ];
 profile.innerHTML='<summary>车型参数档案</summary><small id="rigSource"></small>'+presets.map(([s,rows])=>
   '<details><summary>'+s+'</summary>'+rows.map(([k,v])=>'<label>'+v+'<input type="number" step="any" required data-rig="'+k+'"></label>').join('')+'</details>').join('')+
   '<div class="labPair"><button id="rigReload">重读档案</button><button id="rigSave">保存到此车型</button></div>';
 motion.innerHTML=`<summary>车辆动态 <small>七自由度</small></summary>
 <label>动作<select id="rideAction"><option value="brake">直线制动</option><option value="launch">直线加速</option><option value="steady">匀速巡航</option><option value="bump">双轮过凸起</option><option value="left">左轮过凸起</option></select></label>
 <label>目标速度 km/h<input id="rideSpeed" type="number" min="0" max="240" step=".1"></label>
 <div class="labPair"><button id="ridePlay">播放响应</button><button id="rideEnd">恢复车模</button></div>
 <label>时间 <b id="rideTime">0.00 s</b><input id="rideSeek" type="range" min="0" max="240" value="0" aria-label="车辆响应时间"></label>
 <label>位移显示<select id="rideGain"><option value="1">实际比例</option><option value="2">放大 2 倍</option><option value="4">放大 4 倍</option></select></label>
 <output id="rideSource" role="status"></output><canvas width="512" height="144" id="rideTrace" hidden></canvas>
 <div id="rideValues" class="labValues"></div><output id="rideWarnings"></output>
 <small>轮载含静重。改件最低离地按已归档的壁面中心估算。车身灰色为姿态预览，橙箭头向下、蓝箭头向上。轮胎按包络近似。底部载荷表仍为原算例。气动力按速度平方缩放，未随姿态重算。</small>`;
 flex.innerHTML=`<summary>改装工程预览 <small>受力与形变</small></summary>
 <label>车速 km/h<input id="flexSpeed" type="number" value="108" min="0" max="240" step=".1"></label>
 <label>形变显示<select id="flexGain"><option value="0">关闭</option><option value="1">实际比例</option><option value="30">放大 30 倍</option><option value="100" selected>放大 100 倍</option><option value="300">放大 300 倍</option></select></label>
 <label>自动复核干涉<input id="flexCollision" type="checkbox"></label>
 <output id="flexSource" role="status"></output><div id="flexValues" class="labValues"></div>
 <output id="beamNotes"></output><small>橙色线框为未变形轮廓，青至橙表示位移增大。仅双支架翼使用等效梁，材料与截面为可编辑示例，不作强度认证。</small>`;
 by('gpuLab').before(motion);motion.append(profile);
 const controls=[...profile.querySelectorAll('[data-rig]')];
 const rigs=new Map();
 let key='',seq=0,session=null,timer,playing=false,raf,elapsed=0,started=0,estimate=null,fitTimer;
 const car=()=>fleetUI.scene()?.vehicle_id||vehicleOf(active)?.vehicle_id;
 const frameTag=()=>windows().at(-1)?.frameElement.dataset.id||active;
 function activeSpeed(){
   const n=last()?.speedKmh;
   return n>0&&n<=240?Math.round(n*10)/10:108
 }
 function syncSpeed(){
   const speed=by('rideSpeed');
   if(speed.dataset.tag!==frameTag()&&last()){
     speed.dataset.tag=frameTag();speed.value=activeSpeed()
   }
 }
 let rapidText='';
 function rapid(text=rapidText){
   rapidText=text;
   const bar=by('rapidSummary'),note=document.querySelector('.kitReport section small');
   if(bar){bar.textContent=text;bar.hidden=!text}
   if(note){
     if(!note.dataset.initial)note.dataset.initial=note.textContent;
     note.textContent=text||note.dataset.initial;note.classList.toggle('labLive',!!text)
   }
 }
 const fmt=(x,d=1)=>Number.isFinite(x)?x.toFixed(d):'—';
 const signed=n=>n==null?'—':(n>0?'+':'')+fmt(n,2);
 function dataRows(id,rows){
   by(id).replaceChildren(...rows.flatMap(([k,v])=>[Object.assign(document.createElement('span'),{textContent:k}),Object.assign(document.createElement('b'),{textContent:v})]))
 }
 const names={archive:'归档 CFD · 末百步均值',square:'同方案速度平方估算',estimate:'原车基准 + 孤立平板估算',unavailable:'无气动力估计'};
 function source(x){
   return names[x.source]+(x.source==='square'?' · 基于 '+x.source_kmh+' km/h':'')+
     (x.quality==='QUALITY_WARNING'?' · 原算例有质量警告':'')+
     (x.unsupported?.length?'\n缺少可靠模型或支点无效 · '+x.unsupported.join('、'):'')+
     (x.source==='estimate'?'\n未计遮挡、失速及零件间相互作用。':'')
 }
 function read(){
   const o={};
   for(const el of controls){
     if(!el.validity.valid||!Number.isFinite(el.valueAsNumber))throw Error('请填写完整的车型参数');
     o[el.dataset.rig]=el.valueAsNumber
   }
   return o
 }
 function rigText(r){
   by('rigSource').textContent=r.dirty?'本次预览参数，尚未保存':r.saved?'当前车型的已存参数':'演示值，非原厂标定。请按实际车辆调整。'
 }
 async function load(vid,refresh=false){
   const r=!refresh&&rigs.get(vid)||await tool('vehicle_rig_get',{vehicle_id:vid});
   if(car()!==vid)return false;
   if(refresh||!rigs.has(vid))rigs.set(vid,r);
   const saved=rigs.get(vid);
   if(key!==vid||refresh){
     controls.forEach(el=>el.value=saved.settings[el.dataset.rig]);
     key=vid;rigText(saved)
   }
   return true
 }
 function pause(){
   if(playing)elapsed=Math.min(6,(performance.now()-started)/1000);
   playing=false;cancelAnimationFrame(raf);
   by('ridePlay').textContent=session?'继续播放':'播放响应'
 }
 function stop(){
   document.querySelector('.right').classList.remove('roadAnimating');
   rapid('');
   ++seq;clearTimeout(timer);clearTimeout(fitTimer);session=null;estimate=null;pause();elapsed=0;
   for(const w of windows()){w.tunnel.pose?.(null);w.tunnel.beam?.(null)}
   by('rideSource').removeAttribute('data-run');
   by('rideSeek').value=0;by('rideTime').textContent='0.00 s';by('rideTrace').hidden=true;
   for(const id of ['rideValues','rideSource','rideWarnings'])by(id).replaceChildren()
 }
 function trace(d,i){
   const c=by('rideTrace'),ctx=c.getContext('2d'),w=c.width,h=c.height;
   c.hidden=false;ctx.clearRect(0,0,w,h);
   const peak=Math.max(2,d.peak_travel_mm*1.05),mid=h*.5;
   function line(color,points,thick){
     ctx.strokeStyle=color;ctx.lineWidth=thick;ctx.beginPath();points.forEach(([x,y],n)=>n?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.stroke()
   }
   ctx.fillStyle='#bc573733';
   d.frames.forEach((v,n)=>{if(v.normal_N.some(x=>x<=0))ctx.fillRect(n*w/240,0,Math.ceil(w/240),h)});
   line('#90887988',[[0,mid],[w,mid]],2);
   for(const [idx,color] of [[0,'#e47e26'],[2,'#189491']]){
     line(color,d.frames.map((v,n)=>[w*n/240,mid-mid*(v.travel_mm[idx]+v.travel_mm[idx+1])/(2*peak)]),3)
   }
   line('#928779',[[w*i/240,0],[w*i/240,h]],3)
 }
 function seek(value){
   if(!session)return;
   const {items,ids}=session;
   if(windows().map(w=>w.frameElement.dataset.id).join()!==ids||motion.hidden||!motion.open){stop();return}
   const i=Math.max(0,Math.min(240,Math.round(value*40)));
   for(const [t,d] of items)t.pose(d,d.frames[i],+by('rideGain').value);
   const d=items.at(-1)[1],f=d.frames[i];
   by('rideSeek').value=i;by('rideTime').textContent=fmt(i/40,2)+' s';
   trace(d,i);
   const duo=items.length===2;
   const rows=[['速度 / 加速度',fmt(f.kmh)+' km/h · '+fmt(f.accel)+' m/s²'],['俯仰 / 侧倾',fmt(f.pitch_deg,2)+'° / '+fmt(f.roll_deg,2)+'°'],
     ['压缩 · 前左 / 右',f.travel_mm.slice(0,2).map(v=>fmt(v)).join(' / ')+' mm'],
     ['压缩 · 后左 / 右',f.travel_mm.slice(2).map(v=>fmt(v)).join(' / ')+' mm'],
     ['前 / 后下压力',d.values?fmt(f.front_N)+' / '+fmt(f.rear_N)+' N':'无数据'],
     ['原车底部离地',fmt(f.gap_mm)+' mm'],['全程最小离地',fmt(d.min_body_gap_mm)+' mm']];
   if(d.min_part_gap_mm!=null)rows.push(['改件最低离地 · 近似',fmt(d.min_part_gap_mm)+' mm']);
   rows.push(['轮载 · 前左 / 右',f.normal_N.slice(0,2).map(x=>fmt(x,0)).join(' / ')+' N'],
      ['轮载 · 后左 / 右',f.normal_N.slice(2).map(x=>fmt(x,0)).join(' / ')+' N'],
      ['全程最小单轮载荷',fmt(d.min_tyre_load_N,0)+' N']);
   if(duo)rows.push(['A / B 俯仰',items.map(([,x])=>fmt(x.frames[i].pitch_deg,2)+'°').join(' / ')]);
   dataRows('rideValues',rows)
 }
 function tick(){
   if(!playing||!session)return;
   elapsed=Math.min(6,(performance.now()-started)/1000);
   seek(elapsed);
   if(elapsed>=6){pause();by('ridePlay').textContent='重新播放'}
   else if(playing)raf=requestAnimationFrame(tick)
 }
 function play(){if(elapsed>=6)elapsed=0;started=performance.now()-elapsed*1000;playing=true;by('ridePlay').textContent='暂停';tick()}
 async function simulate(autoplay=true){
   stop();
   const token=seq,vid=car(),out=by('rideSource');
   try{
     if(!vid||!windows().length)throw Error('请先加载车型');
     await gpuPanel.command({mode:'off'});
     if(!await load(vid)||token!==seq)return;
     const kmh=by('rideSpeed').valueAsNumber;
     if(!(kmh>=0&&kmh<=240))throw Error('请选择 0–240 km/h');
     out.textContent='计算 6 秒车辆响应…';
     const list=windows(),settings=read(),scenario=by('rideAction').value;
     const items=await Promise.all(list.map(async w=>{
       const tag=w.frameElement.dataset.id,t=w.tunnel;
       if(!t.pose)throw Error('需要 WebGL 2 才能回放车辆姿态');
       const id=vehicleOf(tag)?.vehicle_id||vid;
       const args={vehicle_id:id,speed_kmh:kmh,scenario,frames:true};
       if(id===vid)args.settings=settings;
       if(isRun(tag)||tag.startsWith('flow-'))args.run_id=tag;
       return [t,await tool('vehicle_response',args)]
     }));
     if(seq!==token||list.some(w=>!windows().includes(w))||!motion.open)return;
     const d=items.at(-1)[1];
     out.dataset.run=d.run_id||'';
     out.textContent=(items.length===2?'双车同步 · 数值为 B\n':'')+source(d)+'\n橙线前轴 · 青线后轴 · 平均压缩量'+(d.min_tyre_load_N<=0?'\n出现零轮载，曲线浅红区为回放捕捉到的离地时段。':'');
     by('rideWarnings').textContent=[...new Set(items.flatMap(([,r])=>r.events))].join(' · ');
     document.querySelector('.right').classList.add('roadAnimating');
     session={items,ids:list.map(w=>w.frameElement.dataset.id).join()};
     seek(0);if(autoplay)play()
   }catch(e){if(seq===token){stop();out.textContent=e.message}}
 }
 function draftParts(){
   return Object.fromEntries(Object.entries(draft).filter(([k])=>!disabledParts.has(k)).map(([k,v])=>{
     const {geometry,...rest}=v;return [k,rest]
   }))
 }
 function showFlex(d){
   const x=d.values,a=d.delta;
   rapid(a?names[d.source]+' · 相对原车 Δ N\n前 '+signed(a.front_down_N)+'　后 '+signed(a.rear_down_N)+'　阻 '+signed(a.drag_N):'当前组合没有可比的原车载荷');
   by('flexSource').dataset.run=d.run_id||'';
   by('flexSource').textContent=source(d);
   const rows=[['相对同车原车',a?(d.base_kmh===d.speed_kmh?'同速参照':'原车按速度缩放'):'不可比']];
   for(const [i,k] of ['front_down_N','rear_down_N','drag_N'].entries()){
     rows.push([['前轴','后轴','阻力'][i],x?fmt(x[k])+' N · Δ '+signed(a?.[k]):'—'])
   }
   let note=[];
   for(const [key,w] of Object.entries(d.wings)){
     rows.push(['翼面载荷来源',({wall:'末步壁面力',wall_square:'末步力按速度缩放',plate:'孤立平板近似'})[w.source]],
      ['翼组下压力',fmt(w.down_N,2)+' N'],['支点左 / 右',w.support_N.map(n=>fmt(n)).join(' / ')+' N'],
      ['翼梁最大挠度',fmt(w.peak_mm,3)+' mm'],['翼梁弯曲应力',fmt(w.bending_MPa,2)+' MPa'],
      ['支架最大应力',fmt(Math.max(...w.bracket_MPa),2)+' MPa']);
     if(!w.valid_small_deflection)note.push('超出小变形假设，已停止变形显示');
     else if(Math.max(...w.support_x_mm.map(Math.abs),w.peak_mm)*+by('flexGain').value>80)note.push('画面位移放大已限制在 80 mm 内')
   }
   dataRows('flexValues',rows);by('beamNotes').textContent=note.join(' · ');
   last()?.beam?.(+by('flexGain').value?d:null,+by('flexGain').value)
 }
 async function refreshFlex(){
   if(!flex.isConnected||!flex.open||tab!=='parts')return;
   const token=++seq,vid=car(),out=by('flexSource');
   estimate=null;clearTimeout(fitTimer);
   try{
     out.textContent='正在匹配同车型档案…';
     const kmh=by('flexSpeed').valueAsNumber;
     if(!(kmh>=0&&kmh<=240))throw Error('车速应为 0–240 km/h');
     if(!await load(vid)||token!==seq)return;
     const d=await tool('engineering_preview',{vehicle_id:vid,speed_kmh:kmh,settings:read(),parts:draftParts()});
     if(seq!==token||car()!==vid||!flex.open||tab!=='parts')return;
     estimate=d;showFlex(d);
     if(by('flexCollision').checked)fitTimer=setTimeout(function check(){
       const g=by('gpuFit');
       if(!g||token!==seq||!flex.open||!last()?.geometry?.())return;
       const btn=g.querySelector('button');
       if(btn.disabled){fitTimer=setTimeout(check,240);return}
       g.open=true;btn.click()
     },450)
   }catch(e){if(seq===token){last()?.beam?.(null);out.textContent=e.message;rapid(e.message);by('flexValues').replaceChildren();by('beamNotes').textContent=''}}
 }
 function changed(){
   if(!flex.isConnected||!flex.open||tab!=='parts')return;
   rapid('更新载荷中…');
   ++seq;clearTimeout(timer);estimate=null;last()?.beam?.(null);
   by('flexSource').removeAttribute('data-run');
   by('flexSource').textContent='草稿更新中…';by('flexValues').replaceChildren();by('beamNotes').textContent='';
   timer=setTimeout(refreshFlex,190)
 }
 function mount(v){
   if(flex.dataset.vid!==v.vehicle_id){
     flex.dataset.vid=v.vehicle_id;byIn(flex,'flexSpeed').value=activeSpeed();flex.open=false;
   }
   if(flex.open){flex.append(profile);setTimeout(changed,0)}
   return flex
 }
 function byIn(root,id){return root.querySelector('#'+id)}
 byIn(flex,'flexGain').onchange=()=>{if(estimate)showFlex(estimate)};
 flex.oninput=e=>{if(!profile.contains(e.target)&&e.target.id!=='flexGain')changed()};
 flex.ontoggle=()=>{
   if(flex.open){motion.open=false;flex.append(profile);changed()}
   else{rapid('');last()?.beam?.(null);estimate=null;clearTimeout(fitTimer)}
 };
 motion.ontoggle=async()=>{
   if(!motion.open){if(session)stop();return}
   motion.append(profile);
   try{
     const vid=car();if(vid)await load(vid);
     syncSpeed();
     if(!session)by('rideSource').textContent='使用本车档案 · 点击播放响应'
   }catch(e){by('rideSource').textContent=e.message}
 };
 motion.oninput=e=>{
   if(profile.contains(e.target))return;
   if(e.target.id==='rideSeek'){pause();elapsed=+e.target.value/40;seek(elapsed)}
   else if(e.target.id==='rideGain')seek(elapsed);
   else if(session)simulate(false)
 };
 by('ridePlay').onclick=()=>{if(!session)simulate();else if(playing)pause();else play()};
 by('rideEnd').onclick=stop;
 profile.oninput=()=>{
   try{
     const r=rigs.get(car());if(!r)return;
     r.dirty=true;r.settings=read();rigText(r);if(motion.open)stop();else changed()
   }catch(e){by('rigSource').textContent=e.message}
 };
 by('rigReload').onclick=async()=>{try{await load(car(),true);if(motion.open)stop();else changed()}catch(e){by('rigSource').textContent=e.message}};
 by('rigSave').onclick=async()=>{
   try{
     const vid=car(),saved=await tool('vehicle_rig_save',{vehicle_id:vid,settings:read()});
     if(car()===vid){rigs.set(vid,saved);rigText(saved)}
   }catch(e){by('rigSource').textContent=e.message}
 };
 async function command(a){
   stop();if(a.mode==='off'){motion.open=false;flex.open=false;await gpuPanel.command(a);return}
   if(a.mode==='flex'){
     selectTab('parts');flex.open=true;flex.append(profile);
     if(a.speed_kmh!=null)by('flexSpeed').value=a.speed_kmh;
     changed();
     for(let i=0;i<80&&!estimate&&flex.open;i++)await new Promise(resolve=>setTimeout(resolve,80));
     if(!estimate)throw Error(by('flexSource')?.textContent||'装配预览未就绪');
     flex.scrollIntoView({block:'nearest'});return
   }
   if(speedUI.scene()&&['fleetLab','speeds'].includes(tab))desk.openLayers();
   else selectTab('lines');
   if(a.mode==='dynamics'){
     motion.open=true;motion.append(profile);by('rideAction').value=a.scenario;syncSpeed();by('rideSpeed').value=a.speed_kmh??activeSpeed();
     await simulate(!a.paused);if(!session)throw Error(by('rideSource').textContent||'车辆响应未就绪');
     motion.scrollIntoView({block:'nearest'})
   }else{motion.open=false;await gpuPanel.command(a);by('gpuField').scrollIntoView({block:'nearest'})}
 }
 function connected(){
   if(session)stop();
   if(motion.open){syncSpeed();load(car()).catch(e=>by('rideSource').textContent=e.message)}
 }
 window.addEventListener('xa-assembly-ready',changed);
 return {mount,changed,command,stop,connected,rapid,active:()=>!!session}
})();
