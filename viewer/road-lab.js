'use strict';
// The existing right-hand inspectors own both panels. No extra page or dialog.
const roadLab=(()=>{
 const by=id=>document.getElementById(id),last=()=>windows().at(-1)?.tunnel;
 const create=(tag,id,cls)=>Object.assign(document.createElement(tag),{id,className:cls});
 const motion=create('details','roadMotion','gpuLab roadLab');
 const flex=create('details','roadFlex','gpuLab roadLab');
 const profile=create('details','roadConfig','');
 const presets=[
   ['整车参数',[['mass_kg','质量 kg'],['front_pct','前轴配重 %'],['cg_mm','重心高度 mm'],['pitch_inertia','俯仰惯量 kg·m² (0 自动)'],['roll_inertia','侧倾惯量 kg·m² (0 自动)'],['unsprung_kg','单轮非簧载 kg']]],
   ['轮心弹簧与阻尼',[['front_rate','前轮刚度 N/mm'],['rear_rate','后轮刚度 N/mm'],['front_damper','前阻尼 N·s/m'],['rear_damper','后阻尼 N·s/m'],['tyre_rate','轮胎刚度 N/mm'],['arb_rate','防倾耦合 N/mm'],['bump_mm','压缩限位 mm'],['droop_mm','回弹限位 mm']]],
   ['动作输入',[['road_mm','路面凸起 mm'],['acceleration','峰值加速度 m/s²']]],
   ['等效翼梁与支架',[['wing_E_GPa','翼梁弹性模量 GPa'],['wing_I_cm4','翼梁截面惯性矩 cm⁴'],['wing_c_mm','翼梁外缘距 mm'],['bracket_E_GPa','支架弹性模量 GPa'],['bracket_I_cm4','支架惯性矩 cm⁴'],['bracket_area_mm2','支架截面积 mm²'],['bracket_c_mm','支架外缘距 mm']]]
 ];
 profile.innerHTML='<summary>车型参数档案</summary><small id="rigSource"></small>'+presets.map(([s,rows])=>
   '<details><summary>'+s+'</summary>'+rows.map(([k,v])=>'<label>'+v+'<input type="number" step="any" required data-rig="'+k+'"></label>').join('')+'</details>').join('')+
   '<div class="labPair"><button id="rigReload">重读档案</button><button id="rigSave">保存到此车型</button></div>';
 motion.innerHTML=`<summary>车辆动态 <small>七自由度</small></summary>
 <label>参照 A<select id="ridePair"><option value="">沿用当前视图</option></select></label>
 <label>对齐<select id="rideAlign"><option value="time">相同时间</option><option value="distance">相同行驶距离</option></select></label>
 <label>动作<select id="rideAction"><option value="brake">直线制动</option><option value="launch">直线加速</option><option value="steady">匀速巡航</option><option value="bump">双轮过凸起</option><option value="left">左轮过凸起</option></select></label>
 <label><span id="rideSpeedCaption">制动初速 km/h</span><input id="rideSpeed" type="number" min="0" max="240" step=".1"></label>
 <label>轮胎接触<select id="rideContact"><option value="point">单点接触</option><option value="envelope">滚圆包络</option></select></label>
 <label>禁止载荷外推<input id="rideStrict" type="checkbox"></label>
 <div class="labPair"><button id="ridePlay">播放响应</button><button id="rideEnd">恢复车模</button></div>
 <label><span id="rideSeekCaption">时间</span> <b id="rideTime">0.00 s</b><input id="rideSeek" type="range" step="any" min="0" max="240" value="0" aria-label="车辆响应时间"></label>
 <label>位移显示<select id="rideGain"><option value="1">实际比例</option><option value="2">放大 2 倍</option><option value="4">放大 4 倍</option></select></label>
 <output id="rideFocus"></output><output id="rideSource" role="status"></output><canvas width="512" height="144" id="rideTrace" hidden></canvas>
 <div id="rideValues" class="labValues"></div><output id="rideWarnings"></output>
 <small>轮载含静重。轮胎着色反映相对静载，红色为零载。改件间隙按已校验 STL 的离散点预检。车身灰色为姿态预览，橙箭头向下、蓝箭头向上。轮胎按包络近似。底部载荷表仍为原算例。气动力按归档、同组插值或平方外推，姿态未反馈到流场。</small>`;
 flex.innerHTML=`<summary>改装工程预览 <small>受力与形变</small></summary>
 <label>车速 km/h<input id="flexSpeed" type="number" value="108" min="0" max="240" step=".1"></label>
 <label>形变显示<select id="flexGain"><option value="0">关闭</option><option value="1">实际比例</option><option value="30">放大 30 倍</option><option value="100" selected>放大 100 倍</option><option value="300">放大 300 倍</option></select></label>
 <label>自动复核干涉<input id="flexCollision" type="checkbox"></label>
 <label>动态预检<select id="draftAction">${byIn(motion,'rideAction').innerHTML}</select></label>
 <button id="draftRide" type="button">检查草稿动态间隙</button>
 <output id="draftState" role="status"></output><div id="draftGaps" class="labValues"></div>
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
   const el=by(id);
   if(el.children.length===rows.length*2){
     rows.flat().forEach((v,i)=>{if(el.children[i].textContent!==v)el.children[i].textContent=v});return
   }
   el.replaceChildren(...rows.flatMap(([k,v])=>[Object.assign(document.createElement('span'),{textContent:k}),Object.assign(document.createElement('b'),{textContent:v})]))
 }
 const names={still:'静止 · 被动气动力按零计',coefficient:'同配置 · 多车速系数插值',archive:'归档 CFD · 末百步均值',square:'同方案速度平方估算',estimate:'原车基准 + 孤立平板估算',unavailable:'无气动力估计'};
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
   roadDock.close();dragCursor=focus=null;by('rideFocus').textContent='';
   document.querySelector('.right').classList.remove('roadAnimating');
   rapid('');
   ++seq;clearTimeout(timer);clearTimeout(fitTimer);session=null;estimate=null;pause();elapsed=0;
   for(const w of windows()){w.tunnel.pose?.(null);w.tunnel.beam?.(null)}
   gpuPanel.stripState();
   by('rideSource').removeAttribute('data-run');
   by('rideSeek').value=0;by('rideTime').textContent='0.00 s';by('rideTrace').hidden=true;
   for(const id of ['rideValues','rideSource','rideWarnings'])by(id).replaceChildren()
 }
 let custom=null,catalog=[],dragCursor=null,focus=null,loadTicket=0;
 function restorePair(redraw=true){
   if(!custom)return;
   const old=custom;custom=null;
   split=old.split;by('ridePair').value='';
   by('dual').disabled=old.disabled;
   if(redraw)draw()
 }
 async function choices(){
   const n=++loadTicket;
   const all=(await tool('engineering_cases')).items;
   if(n!==loadTicket||!motion.open)return;
   catalog=all;const select=by('ridePair');
   select.replaceChildren(new Option('沿用当前视图',''));
   const vid=car(),main=custom?.ids[1]||frameTag();
   for(const same of [true,false]){
     const group=document.createElement('optgroup');group.label=same?'同车型':'跨车型 · 仅并列';
     for(const x of all.filter(x=>x.run_id!==main&&(x.vehicle_id===vid)===same))
       group.append(new Option(x.name+' · '+x.speed_kmh+' km/h',x.run_id));
     if(group.children.length)select.append(group)
   }
   select.value=custom?.ids[0]||''
 }
 async function compare(tag){
   stop();await gpuPanel.command({mode:'off'});
   if(!tag){restorePair();return}
   if(!catalog.length)await choices();
   const b=custom?.ids[1]||frameTag(),a=catalog.find(x=>x.run_id===tag),right=catalog.find(x=>x.run_id===b);
   if(!a||!right||tag===b)throw Error('请选择两个不同的已发布算例');
   custom={ids:[tag,b],labels:{[tag]:'A · '+a.name,[b]:'B · '+right.name},split:custom?.split??split,disabled:custom?.disabled??by('dual').disabled};
   by('dual').disabled=true;split=true;by('ridePair').value=tag;draw();
   const token=seq;
   for(let i=0;i<120&&seq===token;i++){
     if(windows().length===2&&windows().every((w,k)=>w.frameElement.dataset.id===custom?.ids[k])){
       await simulate(false);return
     }
     await new Promise(done=>setTimeout(done,75))
   }
   if(seq===token)throw Error('双视图尚未加载完成')
 }
 function trace(d,x){
   const c=by('rideTrace'),ctx=c.getContext('2d'),w=c.width,h=c.height;
   c.hidden=false;
   if(!dragCursor||dragCursor.d!==d){
     const layer=document.createElement('canvas');layer.width=w;layer.height=h;
     const ink=layer.getContext('2d'),peak=Math.max(2,d.peak_travel_mm*1.05),mid=h*.5;
     ink.fillStyle='#bc573733';
     for(const e of d.timeline)ink.fillRect(w*e.start_s/6,0,Math.max(3,w*(e.end_s-e.start_s)/6),h);
     ink.fillStyle='#90887988';ink.fillRect(0,mid,w,2);
     for(const [idx,color] of [[0,'#e47e26'],[2,'#189491']]){
       ink.strokeStyle=color;ink.lineWidth=3;ink.beginPath();
       d.frames.forEach(v=>ink.lineTo(w*v.t/6,mid-mid*(v.travel_mm[idx]+v.travel_mm[idx+1])/(2*peak)));ink.stroke()
     }
     dragCursor={d,layer}
   }
   ctx.clearRect(0,0,w,h);ctx.drawImage(dragCursor.layer,0,0);
   ctx.fillStyle='#928779';ctx.fillRect(w*x/6,0,3,h)
 }
 function seek(value){
   if(!session)return;
   const {items,ids,distance,max}=session;
   if(windows().map(w=>w.frameElement.dataset.id).join()!==ids||motion.hidden||!motion.open){stop();return}
   const x=Math.min(max,Math.max(0,value/6*max));
   const arr=items.map(([t,d],j)=>{
     const f=roadDock.at(d,x,distance?'distance_m':'t');
     const mark=focus?.j===j?focus.item:null;
     t.pose(d,{...f,focus:mark},mark?.point_m?1:+by('rideGain').value);
     return f
   });
   const d=items.at(-1)[1],f=arr.at(-1);
   by('rideSeek').value=240*x/max;by('rideTime').textContent=distance?fmt(x,2)+' m':fmt(f.t,4)+' s';
   trace(d,f.t);roadDock.update(arr);
   const rows=[['速度 / 加速度',fmt(f.kmh)+' km/h · '+fmt(f.accel)+' m/s²'],['俯仰 / 侧倾',fmt(f.pitch_deg,2)+'° / '+fmt(f.roll_deg,2)+'°'],
     ['压缩 · 前左 / 右',f.travel_mm.slice(0,2).map(v=>fmt(v)).join(' / ')+' mm'],
     ['压缩 · 后左 / 右',f.travel_mm.slice(2,4).map(v=>fmt(v)).join(' / ')+' mm'],
     ['当前气动依据',roadDock.label[f.basis]],['前 / 后下压力',d.values?fmt(f.front_N)+' / '+fmt(f.rear_N)+' N':'无数据'],
     ['原车底部离地',fmt(f.gap_mm)+' mm'],['全程最小离地',fmt(d.min_body_gap_mm)+' mm']];
   if(d.min_part_gap_mm!=null)rows.push(['改件最低离地 · 近似',fmt(d.min_part_gap_mm)+' mm']);
   for(const [key,val] of Object.entries(f.wing_mm))rows.push(['翼梁挠度 '+key.slice(9),fmt(val,3)+' mm']);
   rows.push(['轮载 · 前左 / 右',f.normal_N.slice(0,2).map(x=>fmt(x,0)).join(' / ')+' N'],
      ['轮载 · 后左 / 右',f.normal_N.slice(2).map(x=>fmt(x,0)).join(' / ')+' N'],
      ['全程最小单轮载荷',fmt(d.min_tyre_load_N,0)+' N']);
   if(items.length===2){
     rows.push(['A / B 俯仰',arr.map(v=>fmt(v.pitch_deg,2)+'°').join(' / ')]);
     if(session.compatible&&arr.every(v=>v.front_N!=null)){
       rows.push(['Δ 前 / 后下压力',signed(f.front_N-arr[0].front_N)+' / '+signed(f.rear_N-arr[0].rear_N)+' N'],
         ['Δ 阻力',signed(f.drag_N-arr[0].drag_N)+' N'])
     }
   }
   dataRows('rideValues',rows)
 }
 function align(){
   if(!session)return;
   const s=session;
   s.distance=by('rideAlign').value==='distance';
   s.max=s.distance?Math.min(...s.items.map(([,d])=>d.frames.at(-1).distance_m)):6;
   if(s.max<=0){s.distance=false;s.max=6;by('rideAlign').value='time'}
   by('rideSeekCaption').textContent=s.distance?'距离':'时间';by('rideSeek').ariaLabel=s.distance?'行驶距离':'车辆响应时间';
   s.jump=x=>{pause();focus=null;by('rideFocus').textContent='';elapsed=x*6/s.max;seek(elapsed)};
   s.focus=(j,t,item)=>{
     pause();focus={j,item};
     const f=roadDock.at(s.items[j][1],t);
     elapsed=s.distance?f.distance_m/s.max*6:t;
     by('rideFocus').textContent=(s.items.length===2?(j?'B · ':'A · '):'')+fmt(t,5)+' s'+
        (item?.point_m?' · 橙点为实际比例下的最小间隙点':item?' · 橙点标出对应车轮':'');
     seek(elapsed)
   };
   roadDock.open(s)
 }
 function tick(){
   if(!playing||!session)return;
   elapsed=Math.min(6,(performance.now()-started)/1000);
   seek(elapsed);
   if(elapsed>=6){pause();by('ridePlay').textContent='重新播放'}
   else if(playing)raf=requestAnimationFrame(tick)
 }
 function play(){focus=null;by('rideFocus').textContent='';if(elapsed>=6)elapsed=0;started=performance.now()-elapsed*1000;playing=true;by('ridePlay').textContent='暂停';tick()}
 function caption(){
   by('rideSpeedCaption').textContent=(({brake:'制动初速',launch:'加速末速'})[by('rideAction').value]||'车速')+' km/h'
 }
 async function simulate(autoplay=true){
   caption();
   stop();
   const token=seq,vid=car(),out=by('rideSource');
   try{
     if(!vid||!windows().length)throw Error('请先加载车型');
     syncSpeed();out.textContent='正在读取本车参数…';
     await gpuPanel.command({mode:'off'});
     if(!await load(vid)||token!==seq)return;
     const kmh=by('rideSpeed').valueAsNumber;
     if(!(kmh>=0&&kmh<=240))throw Error('请选择 0–240 km/h');
     out.textContent='计算 6 秒车辆响应…';
     const list=windows(),settings=read(),scenario=by('rideAction').value;
     const items=await Promise.all(list.map(async w=>{
       const tag=w.frameElement.dataset.id,t=w.tunnel;
       if(!t.pose)throw Error('需要 WebGL 2 才能回放车辆姿态');
       const id=vehicleOf(tag)?.vehicle_id||catalog.find(x=>x.run_id===tag)?.vehicle_id||vid;
       const args={vehicle_id:id,speed_kmh:kmh,scenario,frames:true,strict:by('rideStrict').checked,contact:by('rideContact').value,backend:by('gpuBackend').value};
       if(id===vid)args.settings=settings;
       if(isRun(tag)||tag.startsWith('flow-'))args.run_id=tag;
       return [t,await tool('vehicle_response',args)]
     }));
     if(seq!==token||list.some(w=>!windows().includes(w))||!motion.open)return;
     const d=items.at(-1)[1];
     out.dataset.run=d.run_id||'';
     const a=items[0][1],compatible=!!(a.load_group&&a.load_group===d.load_group&&a.vehicle_id===d.vehicle_id&&a.rig_version===d.rig_version);
     out.textContent=(items.length===2?(compatible?'同车同步 · 数值为 B\n':'双车独立结果 · 仅并列 · 数值为 B\n'):'')+source(d)+'\n'+d.hz+' Hz · '+d.clearance.backend.toUpperCase()+' 净空 · 橙前轴 / 青后轴'+(d.timeline.length?'\n浅红为积分事件，点击底部事件定位。':'');
     by('rideWarnings').textContent=[...new Set(items.flatMap(([,r])=>r.events))].join(' · ');
     document.querySelector('.right').classList.add('roadAnimating');
     session={items,compatible,ids:list.map(w=>w.frameElement.dataset.id).join()};
     align();seek(0);gpuPanel.stripState();if(autoplay)play()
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
 let draftToken=0;
 function clearDraft(){
   draftToken++;
   byIn(flex,'draftRide').disabled=false;
   byIn(flex,'draftState').textContent='';
   byIn(flex,'draftGaps').replaceChildren()
 }
 byIn(flex,'draftRide').onclick=async()=>{
   clearDraft();
   const n=draftToken,vid=car(),t=last(),g=t?.geometry?.(),msg=by('draftState'),btn=by('draftRide');
   try{
     const parts=draftParts();
     if(!g||!Object.keys(parts).length||!estimate)throw Error('请先勾选零件并等待预览装配完成');
     const sizes=Object.fromEntries(Object.entries(g.pieces).map(([k,v])=>[k,v.length]));
     const head=new TextEncoder().encode(JSON.stringify({parts,sizes,settings:read(),speed:by('flexSpeed').valueAsNumber,scenario:by('draftAction').value,backend:by('gpuBackend').value}));
     const body=new Blob([new Uint32Array([head.length]),head,...Object.values(g.pieces)]);
     btn.disabled=true;msg.textContent='检查 6 秒内各零件与路面、轮胎的最小间隙…';
     const r=await fetch('/api/gpu/road-fit/'+encodeURIComponent(vid),{method:'POST',body,headers:{'Content-Type':'application/octet-stream'}});
     const d=await r.json();
     if(n!==draftToken||!flex.open||tab!=='parts'||car()!==vid||g!==t.geometry())return;
     if(!r.ok)throw Error(d.detail||'草稿检查失败');
     const c=d.clearance;
     msg.textContent=[c.backend.toUpperCase()+' · '+d.hz+' Hz · '+names[d.source],d.quality==='QUALITY_WARNING'?'原档有质量警告':'','草稿离散网格 · 单点轮胎 · 仅预检',...d.events,c.reason].filter(Boolean).join('\n');
     dataRows('draftGaps',c.checks.map(x=>[(x.key==='body'?'原车底部':garageUI.label(vehicleOf(active),x.key))+(x.kind==='road'?' / 对地':' / 轮胎'),
       (x.contact?'风险 ':'')+fmt(x.mm,2)+' mm · '+fmt(x.time_s,3)+' s']))
   }catch(e){if(n===draftToken)msg.textContent=e.message}
   finally{if(n===draftToken)btn.disabled=false}
 };
 function changed(){
   if(!flex.isConnected||!flex.open||tab!=='parts')return;
   clearDraft();rapid('更新载荷中…');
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
 flex.oninput=e=>{if(e.target.id==='draftAction'){clearDraft();return}if(!profile.contains(e.target)&&e.target.id!=='flexGain')changed()};
 flex.ontoggle=()=>{
   if(flex.open){motion.open=false;flex.append(profile);changed()}
   else{clearDraft();rapid('');last()?.beam?.(null);estimate=null;clearTimeout(fitTimer)}
 };
 motion.ontoggle=async()=>{
   if(!motion.open){if(session)stop();restorePair();return}
   motion.append(profile);syncSpeed();
   const token=seq;
   try{
     const vid=car();if(vid)await load(vid);await choices();
     if(token===seq&&!session)by('rideSource').textContent='使用本车档案 · 点击播放响应'
   }catch(e){if(token===seq)by('rideSource').textContent=e.message}
 };
 motion.oninput=e=>{
   if(profile.contains(e.target))return;
   if(e.target.id==='rideAction')caption();
   if(e.target.id==='ridePair'){compare(e.target.value).catch(e=>{restorePair();by('rideSource').textContent=e.message});return}
   if(e.target.id==='rideAlign'){pause();elapsed=0;focus=null;align();seek(0);return}
   if(e.target.id==='rideSeek'){pause();focus=null;by('rideFocus').textContent='';elapsed=+e.target.value/40;seek(elapsed)}
   else if(e.target.id==='rideGain')seek(elapsed);
   else if(session)simulate(false)
 };
 by('ridePlay').onclick=()=>{if(!session)simulate();else if(playing)pause();else play()};
 by('rideEnd').onclick=()=>{stop();restorePair()};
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
     by('rideAlign').value=a.alignment==='distance'?'distance':'time';
     by('rideStrict').checked=!!a.strict;by('rideContact').value=a.contact||'point';
     if(a.reference){await choices();await compare(a.reference);if(session&&!a.paused)play()}else await simulate(!a.paused);
     if(session&&a.at_s!=null)session.focus(session.items.length-1,a.at_s,null);
     if(!session)throw Error(by('rideSource').textContent||'车辆响应未就绪');
     motion.scrollIntoView({block:'nearest'})
   }else{motion.open=false;await gpuPanel.command(a);by('gpuField').scrollIntoView({block:'nearest'})}
 }
 function connected(){
   if(session)stop();
   if(motion.open){syncSpeed();load(car()).catch(e=>by('rideSource').textContent=e.message)}
 }
 window.addEventListener('xa-assembly-ready',changed);
 return {mount,changed,command,stop,connected,rapid,scene:()=>custom,restorePair,active:()=>!!session}
})();
