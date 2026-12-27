'use strict';
const gpuPanel=(()=>{
 const get=id=>document.getElementById(id);
 const sources='<option value="gpu">GPU 近似</option><option value="steady">稳态 CFD</option><option value="replay">瞬态回放</option>';
 const box=document.createElement('section');
 box.className='gpuLab';box.id='gpuLab';
 box.innerHTML=`<h4>三维流场 <small id="gpuRenderer"></small></h4>
 <label>场图层<select id="gpuField">
 <option value="off">关闭</option><option value="smoke">实时烟雾 · WebGPU</option><option value="slice">速度切面</option><option value="speed">速度体渲染</option>
 <option value="slow">低速等值边界</option><option value="reverse">回流区 · Ux &lt; 0</option>
 <option value="curl">涡量等值边界</option><option value="q">Q 等值边界</option></select></label>
 <label hidden>切面方向<select id="gpuAxis"><option value="0">X · 横截面</option><option value="1">Y · 纵截面</option><option value="2">Z · 水平面</option></select></label>
 <label hidden>位置<input id="gpuPosition" type="range" min="1" max="99" value="56"></label>
 <label hidden><span id="gpuIsoLabel">阈值</span><input id="gpuThreshold" type="range"></label>
 <label hidden>不透明度<input id="gpuAlpha" type="range" min="10" max="100" value="72"></label>
 <div id="jetControls" hidden>
  <label>速度场<select id="sourceDetail">${sources}</select></label>
  <output id="sourceNotes"></output>
  <label>来流<select id="jetPreset"><option value="zones">全截面 · 自适应风洞</option><option value="rake">车头 · 五束烟线</option><option value="floor">底盘 · 低位</option><option value="tail">车尾 · 上沿</option><option value="sheet">全宽 · 烟幕</option><option value="point">自定义 · 单束</option><option value="nose">定位 · 车头</option><option value="under">定位 · 底盘</option><option value="wheel">定位 · 左前轮</option><option value="back">定位 · 左后轮</option><option value="wing">定位 · 翼前</option></select></label>
  <label>纵向 X<input type="range" id="jetX" min="1" max="99" value="6"></label>
  <label>横向 Y<input type="range" id="jetY" min="1" max="99" value="45"></label>
  <label>高度 Z<input type="range" id="jetZ" min="1" max="99" value="37"></label>
  <label>半径 <span id="jetMm"></span><input type="range" id="jetR" min="30" max="500" step="5" value="75"></label>
  <label>烟雾衰减<input type="range" id="jetDecay" min="0" max="90" value="18"></label>
  <label>播放速度<select id="jetRate"><option value="0.25">0.25 ×</option><option value="0.5">0.5 ×</option><option selected value="1">1 ×</option><option value="2">2 ×</option><option value="3">3 ×</option></select></label>
  <div class="labPair"><button id="jetPause" aria-pressed="false">暂停</button><button id="jetReset">重新释放</button></div>
  <label>对齐方式<select id="flowSync"><option value="time">输运时间</option><option value="length">来流行进车长</option></select></label>
  <label>时刻 <b id="flowAt"></b><input type="range" id="flowSeek" min="0" max="500" step=".1" value="0" aria-label="输运时间毫秒"></label>
  <div class="labPair"><button id="flowPrev">上一步</button><button id="flowNext">下一步</button></div>
  <output id="jetStatus"></output>
  <details id="jetMetrics"><summary>渲染性能与画质</summary>
  <label>固定分辨率<input id="flowFixed" type="checkbox"></label>
  <label>跳过空白烟区<input id="flowSkip" type="checkbox" checked></label>
  <output id="flowMetrics"></output></details>
 </div>
 <button id="gpuOverview" hidden>查看完整流场</button>
 <div id="gpuGradient" hidden></div><output id="gpuLegend"></output>
 <output id="gpuReadout" role="status"></output>
 <details><summary>压力着色 · Cp / ΔCp</summary>
 <label>色标倍率<input type="range" min="20" max="300" step="5" value="100" id="gpuRange"><output id="gpuRangeText">1×</output></label>
 <label>突出区域<select id="gpuSign"><option value="0">全部</option><option value="1">正值</option><option value="-1">负值</option></select></label>
 <label>不透明度<input id="gpuOpacity" type="range" min="15" max="100" value="100"></label>
 <label>等值线<input type="checkbox" id="gpuContours"></label>
 <button id="gpuReset">重置着色</button></details>`;
 get('lines').prepend(box);
 const panel=document.createElement('section');
 panel.className='gpuLab';panel.id='gpuCompute';
 panel.innerHTML=`<h4>图形与载荷复核</h4><output id="gpuFrames"></output>
 <label>后处理<select id="gpuBackend"><option value="auto">智能 · 双精度核对</option><option value="cuda">CUDA + CPU 校验</option><option value="cpu">CPU</option></select></label>
 <label>数据范围<select id="gpuScope"><option value="visible">当前视图</option><option value="vehicle">本车全部算例</option><option value="all">全部车型</option></select></label>
 <button id="gpuVerify">复核已存算例</button><output id="gpuProgress" role="status"></output>
 <div id="gpuResults"></div><small>仅末步场 · 下压为正 · 保留原质量标记。计时包括 CUDA 传输，不含读档和 CPU 校验。</small>`;
 get('computeNote').after(panel);
 const engine=get('gpuBackend'),field=get('gpuField');
 engine.value=localStorage.getItem('xa.gpuPost')||'auto';
 engine.onchange=()=>localStorage.setItem('xa.gpuPost',engine.value);
 let ticket=0;
 const val=id=>+get('gpu'+id).value;
 const views=()=>windows().map(w=>w.tunnel);
 function pressure(){
   const scale=val('Range')/100;
   get('gpuRangeText').textContent=scale+'×';
   const settings={scale,sign:val('Sign'),opacity:val('Opacity')/100,lines:get('gpuContours').checked};
   for(const t of views())t.configurePressure?.(settings)
 }
 get('gpuReset').onclick=()=>{
   get('gpuContours').checked=false;get('gpuSign').value='0';get('gpuRange').value=get('gpuOpacity').value=100;pressure()
 };
 const zones=['车头','车底','尾翼区','车尾'];
 const zoned=()=>jet()&&get('jetPreset').value==='zones';
 const maskKey='xa.flow.tunnel.mask';
 const initial=localStorage.getItem(maskKey);
 let mask=/^[01]{4}$/.test(initial)?Array.from(initial,Number):[1,1,1,1];
 let guidedWake=false;
 let flowPair=null,pairOptions=[],pairRequest=0,pairKey='',resume=null,focused='',fitRequest=0;
 function beginDraw(pair){
   ticket++;halt();
   // Avoid replaying an unbounded history if comparison begins after a long playback.
   resume=clockSet&&jet()&&(flowPair||pair)&&clockSet.step*clockSet.dt<=5&&(frozen||!pair)?Math.max(0,clockSet.step)*clockSet.dt:null;
   if(flowPair&&flowPair!==pair)guidedWake=false;
   clockSet=null;flowPair=pair;
   arrange();pairKey='';pairRequest++;
   if(jet()&&!pair&&frozen&&resume==null)freeze(false)
 }
 // Wide overviews benefit from stacked frames. Detail views can use both columns.
 function arrange(){
   const viewer=get('viewer');
   const ratio=viewer.clientWidth/Math.max(1,viewer.clientHeight);
   const target=guidedWake?1.13:focused==='all'?2.45:focused==='floor'?1.94:1.13;
   viewer.classList.toggle('flowStack',!!flowPair&&ratio<target)
 }
 function manualCamera(){guidedWake=false;focused='';cancelAnimationFrame(fitRequest)}
 function focusFlow(view){
   focused=view;arrange();cancelAnimationFrame(fitRequest);
   // Apply after both iframe resize observers have updated projection matrices.
   fitRequest=requestAnimationFrame(()=>{fitRequest=requestAnimationFrame(()=>{
     if(!zoned()||focused!==view)return;
     const pair=views(),t=pair.at(-1),plan=t?.field?.plan();
     if(plan?.views[view]&&pair.every(v=>v.framePart)){
       const spec=plan.views[view];
       const poses=windows().map(w=>w.tunnel.framePart({...spec,height:spec.height*(w.innerHeight<=115?1.3:w.innerHeight<=180?1.12:1)}));
       const dist=o=>Math.hypot(...o.position.map((x,i)=>x-o.target[i]));
       const fit=poses.reduce((a,b)=>dist(a)>dist(b)?a:b);
       setCamera({...fit,spin:false,flowView:true})
     }
   })})
 }
 function filter(){
   localStorage.setItem(maskKey,mask.join(''));
   for(const t of views())t.field?.filter(mask);
   stripState()
 }
 // Match a published modification only to its own baseline at identical conditions.
 // Keep this visual pair local to the scene. Never replace the user's reference or draft.
 function matches(a,b){
   return a.run_id===b.flow_baseline_id&&a.vehicle_id===b.vehicle_id&&a.speed_kmh===b.speed_kmh
 }
 async function choices(id){
   const select=get('flowPair');
   if(!select||pairKey===id)return;
   pairKey=id;const request=++pairRequest;
   pairOptions=[];select.disabled=true;
   select.replaceChildren(new Option('检查对照…',''));
   try{
     const all=(await tool('engineering_cases')).items;
     if(request!==pairRequest)return;
     const current=all.find(r=>r.run_id===id);
     if(current)for(const r of all){
       if(matches(r,current))pairOptions.push([r,current]);
       if(matches(current,r))pairOptions.push([current,r])
     }
     if(launchPair&&jet()){
       launchPair=false;
       const match=pairOptions.find(([,b])=>b.run_id===id);
       if(match&&!liveEdit&&!roadLab.active()&&!flowPair){guidedWake=true;compareFlow(id);return}
     }
     const base=flowPair?'退出同步':pairOptions.length?'双车对比':'缺同工况对照';
     select.replaceChildren(new Option(base,''));
     for(const [a,b] of pairOptions){
       const name=id===b.run_id?'原车 ↔ 当前改装':b.scheme;
       const repeated=pairOptions.filter(p=>p[1].scheme===b.scheme).length>1;
       select.add(new Option(name+(repeated?' · '+b.run_id.slice(-5):'')+' · '+a.speed_kmh+' km/h',b.run_id))
     }
     if(flowPair){
       const selected=Array.from(select.options).find(o=>o.value===flowPair.ids[1]);
       if(selected){selected.textContent='双车同步';select.value=selected.value}
       else select.add(new Option('双车同步','active',true,true))
     }
     select.title=flowPair?'A 原车与 B 改装共用视角、喷口和时钟。仅切换三维画面，载荷表仍为工作台所选方案。':
        pairOptions.length?'选择同车型、同工况的原车和已求解改装方案':'没有同车型、同工况的原车与改装算例';
     select.disabled=!pairOptions.length&&!flowPair
   }catch{
     if(request===pairRequest){
       select.replaceChildren(new Option(flowPair?'退出同步':'对照不可用',''));
       select.disabled=!flowPair;
       if(flowPair)select.add(new Option('双车同步','active',true,true))
     }
   }
 }
 function compareFlow(id){
   if(!id){if(flowPair)draw();return}
   const pair=pairOptions.find(([,b])=>b.run_id===id);
   if(!pair||!jet()||liveEdit||roadLab.active())return;
   const [a,b]=pair;
   draw({source:pairKey,ids:[a.run_id,b.run_id],labels:{[a.run_id]:'A · 原车',[b.run_id]:'B · '+b.scheme}})
 }
 function zoneBar(){
   const row=document.createElement('div');
   new ResizeObserver(()=>{if(focused&&zoned()&&clockSet)focusFlow(focused)}).observe(get('viewer'));
   row.id='flowZones';row.hidden=true;row.role='group';row.ariaLabel='气流显示区域';
   row.innerHTML='<select id="flowSource" aria-label="气流速度场来源">'+sources+'</select><button type="button" id="wholeFlow" title="显示完整连续来流，保留当前视角">全域</button>'+zones.map((s,i)=>'<label><input type="checkbox" data-zone="'+i+'">'+s+'</label>').join('')+
     '<select id="flowFocus" aria-label="聚焦气流区域" title="只切换视角，不改变勾选"><option value="">聚焦</option><option value="all">全车流场</option><option value="nose">车头绕流</option><option value="floor">车底仰视</option><option value="wing">尾翼近景</option><option value="wake">车尾回流</option></select>'+

     '<div class="flowColors" title="相对来流速度 |U| / U∞，玫红为纵向回流 Ux < 0"><span>慢</span><i></i><span>快</span><b></b>回流<em></em>旋转区</div>';
   row.querySelector('#wholeFlow').onclick=()=>{
     mask=[1,1,1,1];
     row.querySelectorAll('[data-zone]').forEach(input=>input.checked=true);filter()
   };
   row.querySelectorAll('[data-zone]').forEach((input,i)=>{
     input.checked=!!mask[i];input.onchange=()=>{guidedWake=false;mask=mask.slice();mask[i]=Number(input.checked);filter()}
   });
   row.querySelector('#flowSource').onchange=e=>{changeSource(e.target.value);display()};
   row.querySelector('#flowFocus').onchange=e=>{guidedWake=false;focusFlow(e.target.value);e.target.value=''};
   return row
 }
 const jets={rake:[6,45,37,75],floor:[7,49,4,55],tail:[50,50,67,115],sheet:[6,50,38,340],point:[6,46,45,125]};
 const jet=()=>field.value==='smoke';
 let frozen=false;
 function nozzle(preset,origin,radius){
   get('jetPreset').value=preset;
   get('jetR').parentElement.hidden=preset==='zones';
   const settings=(jets[preset]||jets.point).slice();
   for(const k of ['X','Y','Z'])get('jet'+k).parentElement.hidden=!jets[preset];
   if(origin)origin.forEach((v,i)=>settings[i]=Math.round(v*100));
   if(radius!=null)settings[3]=1000*radius;
   ['X','Y','Z','R'].forEach((k,i)=>get('jet'+k).value=settings[i])
 }
 function changeSource(source){
   if(source!=='gpu')guidedWake=false;
   get('sourceDetail').value=get('flowSource').value=source;
   get('flowSync').disabled=source==='replay';
   if(source==='replay')get('flowSync').value='time';
   freeze(false);resume=null;clockSet=null;recoveries=0
 }
 function jetOptions(){
   const preset=get('jetPreset').value;
   return {external:true,source:get('sourceDetail').value,fixed:get('flowFixed').checked,skip:get('flowSkip').checked,mask,anchor:jets[preset]||preset==='zones'?null:preset,origin:['X','Y','Z'].map(k=>+get('jet'+k).value/100),shape:preset==='zones'?'zones':preset==='rake'?'rake':preset==='sheet'?'sheet':'point',
     radius:+get('jetR').value/1000,decay:+get('jetDecay').value/10,paused:frozen,rate:+get('jetRate').value}
 }
 function freeze(value){
   frozen=value;get('jetPause').textContent=frozen?'继续':'暂停';get('jetPause').setAttribute('aria-pressed',String(value))
 }
 nozzle('zones');
 let pendingFrame,clockSet=null,recoveries=0;
 function halt(){
   cancelAnimationFrame(pendingFrame);
   if(clockSet)clockSet.last=0
 }
 function report(){
   const c=clockSet;if(!c||!jet())return;
   const states=c.fields.map(f=>f.live());
   if(states.some(x=>!x))return;
   stripState();
   const box=get('flowSeek');
   box.step=c.end?1000*c.dt:.1;
   box.max=c.end?1000*c.duration:Math.max(500,Math.ceil(1000*c.step*c.dt/500)*500);
   if(!box.matches(':active'))box.value=1000*c.step*c.dt;
   const scrub=get('replayScrub');
   if(c.end){
     scrub.max=c.end;if(!scrub.matches(':active'))scrub.value=Math.max(0,c.step);
     scrub.setAttribute('aria-valuetext',(c.dt*Math.max(0,c.step)*1000).toFixed(2)+' ms')
   }
   const label=c.step<0?'稳态引流':c.end?'物理时间':c.distance?'车长同步':'时间同步';
   get('flowAt').textContent=(c.distance&&states.length===2?'B ':'')+(Math.max(0,c.step)*c.dt).toFixed(4)+' s';
   get('jetStatus').textContent=label+' · '+(c.goal!=null?'定位中':frozen?'已暂停':(c.actual??+get('jetRate').value).toFixed(2)+' ×')+
      (c.short?' · 已同步降速':'')+'\n'+states.map((r,i)=>(states.length===2?['A ','B '][i]:'')+
      (r.error||r.clock.toFixed(4)+' s · '+(r.clock*r.speed/r.length).toFixed(2)+' 车长 · '+'体积烟雾')).join('\n');
   const measure=r=>c.distance?r.clock*r.speed/r.length:r.clock*1000;
   const offset=states.length===2?' · 差 '+Math.abs(measure(states[0])-measure(states[1])).toFixed(c.distance?5:3)+(c.distance?' 车长':' ms'):'';
   const total=states.reduce((sum,r)=>sum+r.bytes,0)/1048576;
   get('flowMetrics').textContent='慢放 1× = '+1000/c.scale+' 物理秒 / 秒'+offset+'\n'+
     (states.length===2?'两侧资源估计 '+total.toFixed(1)+' MiB\n':'')+states.map((r,i)=>{
     const tm=r.gpuMs;
     return (states.length===2?['A ','B '][i]:'')+r.width+' × '+r.height+' · '+r.fps.toFixed(1)+' FPS · '+(r.bytes/1048576).toFixed(1)+' MiB（估计）\n'+
      'P50 / 95 / 99　'+[r.p50,r.p95,r.p99].map(x=>x.toFixed(1)).join(' / ')+' ms\n'+
      '首帧提交 '+(r.firstMs||0).toFixed(1)+' ms · >50 ms '+r.hangs+' 帧\n'+
      (tm&&tm.draw!=null?'GPU 输运 / 深度 / 绘制　'+[tm.update,tm.depth,tm.draw].map(x=>x.toFixed(2)).join(' / ')+' ms':'GPU 计时未就绪或不支持')+
       '\n深度重绘 '+r.redraws+' 次 · 检查点 '+r.checkpoints
   }).join('\n')
 }
 function pulse(t){
   const c=clockSet;
   if(!c||!jet())return;
   const bad=c.fields.find(f=>f.live()?.error);
   if(bad){
     if(!recoveries++){for(const f of c.fields)f.recover();clockSet=null;display();return}
     const err=bad.live().error;
     for(const f of c.fields)f.hide();clockSet=null;field.value='off';controls('off');
     if(flowPair)draw();
     stripState();get('gpuReadout').textContent='GPU 已降级到基础车模 · '+err;return
   }
   if(!c.fields.every(f=>f.dynamic()&&f.live()?.running))return;
   if(document.hidden||!get('viewer').getBoundingClientRect().width||get('scenePane').hidden){
     c.last=0;pendingFrame=requestAnimationFrame(pulse);return
   }
   const seeking=c.goal!=null,leading=c.step<0;
   const dt=leading?c.leadDt:c.dt,scale=leading?20000:c.scale;
   if(!seeking&&frozen){report();return}
   const wall=c.last?t-c.last:0;
   if(!seeking&&c.last&&wall<1000/c.fps-1){pendingFrame=requestAnimationFrame(pulse);return}
   c.last=t;
   if(!seeking){
     c.carry+=Math.max(0,wall)*Number(get('jetRate').value)/scale;
     c.short=c.carry>32*dt;
     c.carry=Math.min(c.carry,dt*32);
   }
   const target=seeking?c.goal:Math.min(leading?0:c.end||Infinity,c.step+Math.min(16,Math.floor(c.carry/dt+1e-6)));
   const done=c.fields.map((f,i)=>f.advance(t,{step:target,dt:c.dt*c.ratios[i],seeking,lead:c.lead,leadDt:c.leadDt}));
   if(done.some(n=>n==null)){c.last=0;pendingFrame=requestAnimationFrame(pulse);return}
   const actual=Math.min(...done);
   if(!seeking)c.carry=Math.max(0,c.carry-(actual-c.step)*dt);
   if(leading&&actual>=0){c.carry=0;c.start=0;c.actual=null}
   c.step=actual;
   if(guidedWake&&focused==='all'&&actual>=c.reveal)focusFlow('wake');
   if(c.end&&actual===c.end&&done.every(n=>n===actual)){
     c.goal=null;c.carry=0;freeze(true);report();return
   }
   if(seeking&&done.every(n=>n===target)){c.goal=null;c.last=0;c.carry=0;report()}
   if(t-c.updated>170){
     if(!seeking&&c.start&&t-c.start>800){
       c.actual=(c.step-c.origin)*dt*scale/(t-c.start);c.start=t;c.origin=c.step
     }
     if(!c.start){c.start=t;c.origin=c.step}
     report();c.updated=t
   }
   if(!frozen||c.goal!=null)pendingFrame=requestAnimationFrame(pulse)
 }
 function sync(entries){
   const fields=entries.map(t=>t.field),states=fields.map(f=>f?.live());
   if(!states.length||states.some(s=>!s?.running||s.source!==get('sourceDetail').value)){
     for(const f of fields)if(f?.dynamic())f.hide();
     clockSet=null;get('jetStatus').textContent='流场未就绪，请检查算例和设备';return
   }
   const b=states.at(-1),replay=b.source==='replay';
   const distance=!replay&&get('flowSync').value==='length';
   const duration=replay?Math.min(...states.map(s=>s.duration)):0;
   if(replay){
     const courant=Math.max(...states.map(s=>s.maxCo));
     const warning='先稳态引流 · 短时续算 · '+states.map(s=>s.frames).join(' / ')+' 帧 · '+(duration*1000).toFixed(1)+' ms · 最大 Co '+courant.toFixed(2)+(courant>1?' 偏高':'')+' · 仅供观察';
     get('sourceNotes').textContent=warning;
     get('flowSource').title=warning;
   }
   if(distance&&states.some(r=>!(Number.isFinite(r.length)&&r.length>0&&Number.isFinite(r.speed)&&r.speed>0))){
      get('flowSync').value='time';sync(entries);get('gpuReadout').textContent='缺少来流速度或车长，按时间同步';return
   }
   const ratios=states.map(r=>distance?r.length/r.speed*b.speed/b.length:1);
   const limit=Math.min(1/1200,...states.map((s,i)=>s.limit/ratios[i]));
   const end=replay?Math.max(72,Math.ceil(duration/limit)):0;
   const dt=replay?duration/end:limit;
   const lead=replay?Math.ceil(Math.max(...states.map(s=>2.2*s.length/s.speed))/limit):0;
   if(!clockSet||clockSet.source!==b.source||clockSet.distance!==distance||clockSet.fields.length!==fields.length||
      fields.some((f,i)=>f!==clockSet.fields[i]||states[i].tick!==clockSet.step)){
      fields.forEach(f=>f.reset());
      clockSet={fields,distance,ratios,dt,source:b.source,duration,end,scale:replay?200000:20000,step:-lead,lead,leadDt:limit,goal:null,carry:0,updated:0}
   }
   // Only the explicit demo link follows the approaching front. Keep the
   // two viewports in place and let any manual camera input take over.
   if(guidedWake&&flowPair&&zoned()&&(b.source==='gpu'||replay)){
     const plan=fields.at(-1).plan();
     clockSet.reveal=-lead+Math.ceil(.74*(plan.views.wing.target[0]-plan.inlet[0])/(b.speed*limit))
   }
   if(resume!=null){clockSet.goal=Math.min(end||Infinity,Math.round(resume/dt));resume=null}
   if(frozen&&clockSet.step===-lead&&clockSet.goal==null)clockSet.goal=end?0:Math.round(.2/dt);
   if(zoned()&&clockSet.step<=0&&(focused||preset==='home'))focusFlow(focused||'all');
   clockSet.fps=computeUI.budget()===30?30:60;clockSet.last=clockSet.start=0;
   report();pendingFrame=requestAnimationFrame(pulse)
 }
 function locate(step){
   if(!clockSet)return;
   freeze(true);halt();clockSet.goal=Math.max(0,Math.min(clockSet.end||Math.round(5/clockSet.dt),step));
   pendingFrame=requestAnimationFrame(pulse)
 }
 document.addEventListener('visibilitychange',()=>{if(clockSet)clockSet.last=clockSet.start=0});
 get('flowPrev').onclick=()=>locate((clockSet?.step||0)-1);
 get('flowNext').onclick=()=>locate((clockSet?.step||0)+1);
 get('flowSeek').oninput=e=>{e.stopPropagation();if(clockSet)locate(Math.round(+e.target.value/1000/clockSet.dt))};
 get('jetPause').onclick=()=>{
   if(frozen&&clockSet?.end&&clockSet.step===clockSet.end){
     for(const f of clockSet.fields)f.reset();
     clockSet.step=-clockSet.lead;clockSet.last=0
   }
   freeze(!frozen);halt();
   if(clockSet){clockSet.goal=null;clockSet.start=0;report();if(!frozen)pendingFrame=requestAnimationFrame(pulse)}
 };
 get('jetReset').onclick=()=>{if(guidedWake)focusFlow('all');freeze(false);clockSet=null;views().forEach(t=>t.field?.reset());display()};
 const iso={slow:[.05,1.25,.05,.75,'U∞'],curl:[1,500,1,60,'s⁻¹'],q:[10,10000,10,500,'s⁻²']};
 function controls(mode){
   const t=iso[mode];
   get('jetControls').hidden=!jet();
   get('jetDecay').parentElement.hidden=mode!=='smoke';
   for(const id of ['gpuAxis','gpuPosition'])get(id).parentElement.hidden=mode!=='slice';
   get('gpuAlpha').parentElement.hidden=mode==='off';
   get('gpuOverview').hidden=mode==='off';
   get('gpuThreshold').parentElement.hidden=!t;
   if(t)Object.assign(get('gpuThreshold'),{min:t[0],max:t[1],step:t[2],value:t[3]});
   get('gpuGradient').hidden=!['slice','speed','slow','curl','q'].includes(mode)
 }
 async function display(){
   halt();
   if(!zoned()&&focused){
      manualCamera();
      preset='home';camera=null;spin=false;markCamera();
      apply('camera',{preset,spin})
   }
   if(!jet()){clockSet=null;resume=null;if(flowPair){draw();if(field.value!=='off')return}}
   const seq=++ticket,mode=field.value,threshold=val('Threshold'),read=get('gpuReadout');
   const txt=iso[mode]?threshold+' '+iso[mode][4]:'';
   get('gpuIsoLabel').textContent=txt;
   get('jetMm').textContent=get('jetR').value+' mm';
   const source=get('sourceDetail').value;
   const notes={steady:'归档稳态速度 · 烟雾示踪',gpu:'实时速度扰动 · 局部烟雾输运 · 仅作近似预览',replay:'OpenFOAM 短时续算 · 按物理时间插值'};
   get('sourceNotes').textContent=get('flowSource').title=notes[source];
   get('gpuLegend').textContent=jet()?
     (source==='replay'?'先用初始速度引流，再以 1/200 速度回放。':source==='gpu'?'GPU 近似 · 1/20 速度。':'稳态输运 · 1/20 速度。')+
     '淡紫烟丝追踪经过剪切区的来流，弯折和混合由速度场输运计算。蓝慢橙快，玫红为回流。载荷与表面压力沿用稳态 CFD。':mode==='off'?'':
     mode==='reverse'?'红色为纵向速度小于零的区域':mode==='q'||mode==='curl'?'高值 → 阈值 '+txt:
     '0　　　 0.6　　　1.0　　 1.35 U∞'+(mode==='slow'?' · ≤ '+txt:'');
   read.textContent=mode==='off'?'':'正在检查已归档的流场…';
   const entries=views();stripState();
   if(jet()&&entries.length!==get('viewer').querySelectorAll('iframe').length)return;
   let shared;
   if(zoned()&&entries.length===2){
      try{
        const [a,b]=await Promise.all(entries.map(t=>t.field?.prepare()));
        if(seq!==ticket)return;
        if(a&&b&&a.vehicle===b.vehicle)shared=b
      }catch(e){
        if(seq!==ticket)return;
        for(const t of entries)t.field?.hide();
        clockSet=null;read.textContent='双车流场未就绪 · '+e.message;stripState();return
      }
   }
   const failures=[];
   const info=await Promise.all(entries.map(async (t,index)=>{
     if(!t.field)return mode==='off'?'':'三维场需要 WebGL 2';
     try{return await t.field.show({mode,axis:val('Axis'),position:val('Position')/100,threshold,opacity:val('Alpha')/100,plan:shared,...jetOptions()})}
     catch(e){failures[index]=(entries.length===2?['A · ','B · '][index]:'')+e.message;return e.message}
   }));
   if(seq===ticket&&failures.length){
     for(const t of entries)t.field?.hide();
     clockSet=null;resume=null;
     read.textContent=failures.filter(Boolean).join(' / ');
     get('jetStatus').textContent=read.textContent;
     stripState();return
   }
   if(seq===ticket){
     showCounts();
     if(jet()){
       for(const t of entries)t.field?.filter(mask);
       sync(entries)
     }
   }
   if(seq===ticket)read.textContent=info.length===2&&info[0]!==info[1]?'A '+info[0]+' · B '+info[1]:info[0]||'';
   if(seq===ticket)stripState()
 }
 get('gpuOverview').onclick=()=>{
   const t=views().at(-1),b=t?.field?.bounds();
   if(!b||t.field.state()==='off')return;
   const [lo,hi]=b,target=lo.map((x,i)=>(x+hi[i])/2);
   const {position,target:prior}=t.camera(),v=position.map((x,i)=>x-prior[i]),n=Math.hypot(...v);
   const dist=Math.hypot(...hi.map((x,i)=>x-lo[i]))*1.3;
   setCamera({target,position:v.map((x,i)=>target[i]+dist*x/n),spin:false});
 };
 window.addEventListener('xa-hide-field',()=>{field.value='off';controls('off');display()});
 box.oninput=e=>{
   if(e.target.closest('details')&&!e.target.closest('#jetMetrics'))return pressure();
   if(e.target===field){recoveries=0;if(field.value!=='off')roadLab.stop();freeze(false);controls(field.value)}
   if(e.target.id==='sourceDetail')changeSource(e.target.value);
   if(e.target.id==='jetPreset')nozzle(e.target.value);
   display()
 };
 // Old vortex bookmarks open the same smoke layer. Pair only published
 // cases matched by choices(), never substitute another car or speed.
 const launchParams=new URLSearchParams(location.search);
 let launchSmoke=['smoke','vortex'].includes(launchParams.get('flow'))?launchParams.get('run'):null;
 let launchPair=!!launchSmoke&&launchParams.get('compare')==='stock';
 function showSmoke(){
   field.value='smoke';nozzle('zones');controls('smoke');
   changeSource(launchParams.get('source')==='replay'?'replay':'gpu');
   if(launchPair){
     mask=[1,1,1,1];get('flowZones').querySelectorAll('[data-zone]').forEach(el=>el.checked=true)
   }else if(!mask[3]){
     mask=mask.slice();mask[3]=1;
     get('flowZones').querySelector('[data-zone="3"]').checked=true
   }
   focused='all';
   return display()
 }
 // A single set of controls drives both the in-scene strip and the detailed flow editor.
 function strip(){
   const root=document.createElement('div');
   root.id='renderStrip';root.role='group';root.ariaLabel='三维渲染';
   root.innerHTML=`<strong id="rendererTag" title="当前三维渲染后端">三维</strong>
     <div class="renderModes"><button data-render="off" title="关闭附加体积图层">车身</button>
       <button data-render="smoke" title="开启烟雾，观察气流卷起、脱落与消散">烟雾</button></div>
     <button id="renderPause" disabled>暂停</button><button id="renderReset" hidden title="从入口重新释放烟雾">重播</button>
     <select id="flowPair" hidden aria-label="原车与改装同步对比"></select><span id="replayNote" hidden>短时续算</span><input id="replayScrub" type="range" hidden min="0" max="72" step="1" value="0" aria-label="瞬态回放时刻"><output id="renderLive">载入中</output>`;
   for(const b of root.querySelectorAll('button'))b.type='button';
   for(const b of root.querySelectorAll('[data-render]'))b.onclick=async()=>{
     const next=b.dataset.render;
     if(roadLab.active()||liveEdit)return;
     if(field.value===next&&views().every(t=>t.field?.state()===next))return;
     if(next!=='off'&&get('scenePane').hidden)return;
     field.value=next;recoveries=0;freeze(false);controls(next);
     if(next!=='off'&&get('jetPreset').value==='rake')nozzle('rake');
     await display()
   };
   root.querySelector('#replayScrub').oninput=e=>{e.stopPropagation();locate(+e.target.value)};
   root.querySelector('#flowPair').onchange=e=>compareFlow(e.target.value);
   root.querySelector('#renderReset').onclick=()=>get('jetReset').click();
   root.querySelector('#renderPause').onclick=()=>get('jetPause').click();
   const group=document.createDocumentFragment();group.append(root,zoneBar());return group
 }
 function stripState(){
   const root=get('renderStrip');
   if(!root||get('scenePane')?.hidden)return;
   const list=views(),stage=get('viewer');
   const waiting=!list.length||stage.querySelectorAll('iframe').length!==list.length;
   const stats=list.map(t=>t.stats?.()),soft=stats.some(x=>!x||x.software);
   const moving=list.some(t=>t.isMoving?.()),draft=!!liveEdit||list.some(t=>!!t.geometry?.());
   const live=list.map(t=>t.field?.live()),playing=jet()&&!waiting&&live.every(s=>s?.running);
   const state=field.value,ok=state==='off'||!waiting&&list.every(t=>t.field?.state()===state);
   const blocked=waiting?'车模载入中':moving?'恢复车模后可查看归档流场':draft?'草稿仅预览几何，请切回已计算方案':list.some(t=>!t.field)?'当前视图不支持三维流场':'';
   get('flowZones').hidden=!zoned();
   get('wholeFlow').setAttribute('aria-pressed',String(mask.every(Boolean)));
   get('flowPair').hidden=!jet();
   get('replayScrub').hidden=get('replayNote').hidden=!(playing&&clockSet?.end);
   if(!get('replayNote').hidden){
     const co=Math.max(...live.map(r=>r.maxCo));
     get('replayNote').textContent='短时续算'+(co>1?' · Co 偏高':'');
     get('replayNote').title=get('sourceNotes').textContent
   }
   if(jet()&&!waiting){
     const id=flowPair?.source||get('viewer').querySelector('iframe:last-of-type')?.dataset.id;
     if(id)choices(id)
   }
   const badge=get('rendererTag'),out=get('renderLive'),pause=get('renderPause');
   const label=waiting?'三维':playing?'WebGPU':soft?'软件绘制':'WebGL 2';
   badge.textContent=label;badge.title=stats.map(s=>s?.name||'基础视图').join(' / ');
   root.dataset.engine=playing?'webgpu':waiting||soft?'basic':'gl';
   for(const b of root.querySelectorAll('[data-render]')){
     const k=b.dataset.render;
     b.setAttribute('aria-pressed',String(ok&&state===k));
     b.disabled=k!=='off'&&!!blocked;
     if(!b.dataset.hint)b.dataset.hint=b.title;
     b.title=b.disabled?blocked:b.dataset.hint
   }
   get('renderReset').hidden=!playing||!!clockSet?.end;
   pause.disabled=!playing;pause.textContent=frozen&&playing?(clockSet?.end&&clockSet.step===clockSet.end?'重播':'继续'):'暂停';pause.setAttribute('aria-pressed',String(frozen&&playing));
   const fps=Math.min(...(playing?live:stats).map(s=>s?.fps||0));
   const speed=fps>0?Math.round(fps)+' FPS':'静止';
   const message=waiting?'载入中':moving?'车辆动态':draft?'装配预览':!ok?get('gpuReadout').textContent||'流场不可用':
      playing&&zoned()&&!mask.some(Boolean)?'请勾选气流区域':
      playing&&clockSet?.step<0?'稳态引流 '+Math.floor(100*(1+clockSet.step/clockSet.lead))+'%':
      playing&&clockSet?.end?(clockSet.step*clockSet.dt*1000).toFixed(2)+' / '+(clockSet.duration*1000).toFixed(1)+' ms':
      playing?(clockSet?.goal!=null?'同步中':frozen?'已暂停':speed)+' · '+live.at(-1).clock.toFixed(3)+' s':
      (state==='off'?'':field.selectedOptions[0].textContent+' · ')+speed;
   if(out.textContent!==message)out.textContent=message;
   const device=get('renderDevice');
   if(device&&!get('inspectTools').hidden){
     const s=stats.at(-1),last=live.at(-1);
     let name=s?.name?.replace(/^ANGLE \([^,]+,\s*/,'').replace(/\s*\(0x[0-9a-f]+\).*$/i,'').replace(/\s+Direct3D.*/,'');
     if(!name)name=waiting?'正在读取设备…':'基础绘制';
     const surface=waiting?'—':soft?'软件绘制':'WebGL 2';
     const size=playing?last.width+' × '+last.height:null;
     const canvas=windows().at(-1)?.document.querySelector('#stage canvas');
     const actual=size||(canvas?canvas.width+' × '+canvas.height:'—');
     const values={renderDevice:name,renderSurface:surface,renderPixels:actual,renderSpeed:waiting?'—':playing&&frozen?'已暂停':speed,
       renderVolume:!ok?'未就绪':playing?'WebGPU · 烟雾':state==='off'?'未开启':field.selectedOptions[0].textContent};
     for(const [id,text] of Object.entries(values))if(get(id).textContent!==text)get(id).textContent=text
   }
   out.title=[blocked||message,playing&&get('sourceNotes').textContent,playing?live.map(s=>s.width+' × '+s.height+' · '+'烟雾').join(' / '):badge.title].filter(Boolean).join(' · ')
 }
 function monitor(){
   stripState();
   if(jet())report();
   const states=views().map(t=>t.stats?.());
   const text=states.map(s=>!s?'软件绘制':(s.software?'软件 WebGL 2':'WebGL 2')+' · '+(s.fps?Math.round(s.fps)+' FPS':'静止')).join(' / ');
   get('gpuRenderer').textContent=text;
   get('gpuFrames').textContent=states.map(s=>s?s.name+' · '+s.triangles.toLocaleString()+' 三角面 · '+s.draws+' 次绘制'+(s.fps?' · '+s.fps.toFixed(1)+' FPS · P95 '+s.p95.toFixed(1)+' ms':' · 静止'):'软件回退').join('\n')
 }
 window.addEventListener('xa-assembly-ready',stripState);
 setInterval(()=>{if(!document.hidden&&(!get('scenePane')?.hidden||!get('lines').hidden||!get('computePanel').hidden))monitor()},800);
 function connect(){
   pressure();monitor();
   if(launchSmoke&&get('viewer').querySelector('iframe')?.dataset.id===launchSmoke){
     launchSmoke=null;
     if(field.value==='off'&&!get('scenePane').hidden){showSmoke();return}
   }
   if(field.value!=='off')display()
 }
 async function api(path,body){
   const res=await fetch('/api/gpu/'+path,{method:'POST',body,headers:{'Content-Type':typeof body==='string'?'application/json':'application/octet-stream'}});
   const json=await res.json();
   if(!res.ok)throw Error(json.detail||'复核失败');
   return json
 }
 function line(root,text,tag='div'){
   const n=document.createElement(tag);n.textContent=text;root.append(n);return n
 }
 const num=n=>Number(n).toFixed(2);
 get('gpuVerify').onclick=async function(){
   const root=get('gpuResults'),progress=get('gpuProgress'),scope=get('gpuScope').value;
   const backend=engine.value,vehicle=vehicleOf(active)?.vehicle_id;
   root.replaceChildren();this.disabled=true;progress.textContent='读取已发布算例目录…';
   let ids;
   try{
     ids=scope==='visible'?windows().map(w=>w.frameElement.dataset.id):
       (await tool('engineering_cases')).items.filter(r=>scope==='all'||r.vehicle_id===vehicle).map(r=>r.run_id)
   }catch(e){progress.textContent=e.message;this.disabled=false;return}
   const list=[...new Set(ids)];
   if(!list.length){progress.textContent='请先选择有归档结果的车型。';this.disabled=false;return}
   let done=0,ok=0;
   for(const id of list){
     progress.textContent='读取 '+(done+1)+' / '+list.length+' · '+id;
     try{
       const [v]=await api('loads?backend='+backend,JSON.stringify([id]));
       const d=line(root,'','details');
       line(d,v.name+' · '+v.speed+' km/h','summary');
       const a=v.totals;
       line(d,v.backend.toUpperCase()+' · CPU '+num(v.cpu_ms)+' ms'+(v.cuda_ms==null?'':' / CUDA '+num(v.cuda_ms)+' ms'));
       line(d,'阻力 '+num(a.drag_N)+' N · Cd '+a.Cd.toFixed(5));
       line(d,'前 / 后轴 '+num(a.front_down_N)+' / '+num(a.rear_down_N)+' N');
       line(d,'力闭合差 '+v.closure_N.toExponential(2)+' N · '+v.quality,'small');
       if(v.reason)line(d,v.reason,'small');
       for(const r of v.regions)line(d,r.name+'　阻 '+num(r.drag_N)+' · 下压 '+num(r.down_N)+' N','small');
       d.open=list.length===1;ok++
     }catch(e){line(root,id+' · '+e.message)}
     done++
   }
   progress.textContent=ok+' / '+list.length+' 通过末步复核';this.disabled=false
 };
 function fit(vehicle){
   const d=document.createElement('details');d.className='gpuLab';d.id='gpuFit';
   d.innerHTML=`<summary>装配间隙与干涉</summary>
   <label>前轴压缩 mm<input type="number" min="-100" max="100" value="0"></label>
   <label>后轴压缩 mm<input type="number" min="-100" max="100" value="0"></label>
   <button>检查当前组合</button>
   <output role="status"></output>
   <small>车身接触含安装面。悬架仅对离地及轮胎包络做小俯仰预检，未计转向。正式装配仍须校验。</small>`;
   const btn=d.querySelector('button'),out=d.querySelector('output');
   try{
     const saved=JSON.parse(localStorage.getItem('xunaero.ride.'+vehicle.vehicle_id))?.candidate;
     if(saved&&!saved.table?.length)[...d.querySelectorAll('input')].forEach((x,i)=>{
        const v=saved[i?'rear_mm':'front_mm'];if(Number.isFinite(v))x.value=v
     })
   }catch{}
   let old=null;
   const clear=()=>{out.replaceChildren();old=null};
   d.oninput=clear;
   d.ontoggle=()=>{if(d.open)observe()};
   function observe(){
     if(!d.isConnected||!d.open)return;
     if(old&&!views().some(t=>t.geometry?.()===old))clear();
     setTimeout(observe,600)
   }
   btn.onclick=async()=>{
     const t=views().at(-1),m=t?.geometry?.();
     clear();
     if(!m||!Object.keys(m.pieces).length)return line(out,'请先勾选零件，等待预览装配完成。');
     old=m;btn.disabled=true;
     const names=Object.keys(m.pieces),arrays=Object.values(m.pieces),{xyz,index}=m.stock;
     const [front,rear]=[...d.querySelectorAll('input')].map(x=>x.valueAsNumber);
     const zones=names.map(k=>draft[k]?.mount_zone||'').join(',');
     const header=new Uint32Array([xyz.length,index.length,names.length,...arrays.map(x=>x.length)]);
     const blob=new Blob([header,xyz,index,...arrays]);
     out.textContent='检查中…';
     try{
       const result=await api('fit/'+encodeURIComponent(vehicle.vehicle_id)+'?front='+front+'&rear='+rear+'&zones='+encodeURIComponent(zones)+'&backend='+engine.value,blob);
       if(old!==m||t.geometry()!==m)return clear();
       out.textContent=result.backend.toUpperCase()+' · '+(result.reason||'预检完成');
       result.parts.forEach((p,i)=>{
         line(out,garageUI.label(vehicle,names[i])+' · 离地 '+num(p.ground_mm)+' mm','b');
         line(out,'轮胎包络余量 '+num(p.tyre_mm)+' mm · 车身相交 '+p.crossings+' 面');
         line(out,'顶点距车身 '+num(p.vertex_mm)+' mm'+(p.drop_mm==null?'':' · 向下安装距离 '+num(p.drop_mm)+' mm'));
         if(p.pairs.length)line(out,'与 '+p.pairs.map(j=>garageUI.label(vehicle,names[j])).join('、')+' 相交');
         if(p.degenerate||p.duplicates)line(out,'预检排除 '+p.degenerate+' 个退化面、'+p.duplicates+' 个重叠面');
         if(p.anchor&&garageUI.custom(names[i])){
           const apply=line(out,'采用建议安装中心 · '+p.anchor.map(n=>Math.round(1000*n)).join(' / ')+' mm','button');
           apply.disabled=garageUI.state(vehicle).locked.has(names[i]);
           apply.onclick=()=>{
             if(t.geometry()!==m)return clear();
             editingParts.set(vehicle.vehicle_id,names[i]);garageUI.place(p.anchor)
           }
         }
         if(Math.min(p.tyre_mm,p.ground_mm)<0)line(out,'请检查轮胎或地面干涉','strong')
       })
     }catch(e){out.textContent=e.message}finally{btn.disabled=false}
   };
   return d
 }
 async function command(args){
   field.value=args.mode;
   if(jet()){changeSource(args.source||'gpu');nozzle(args.emitter==='tunnel'||!args.emitter?'zones':args.emitter,args.origin,args.radius_m)}
   if(args.alignment&&jet())get('flowSync').value=args.alignment;
   freeze(!!args.paused);controls(field.value);await display();
   if(jet()&&clockSet?.end&&args.at_s>clockSet.duration){
     freeze(true);halt();report();throw Error('超出回放长度 '+clockSet.duration+' 秒')
   }
   if(jet()&&clockSet&&args.at_s!=null)locate(Math.round(args.at_s/clockSet.dt));
   if(jet()&&!views().some(t=>t.field?.state()===args.mode))throw Error(get('gpuReadout').textContent||'请先加载算例')
 }
 return {fit,connect,command,strip,stripState,beginDraw,manualCamera,paired:()=>!!flowPair}
})();
