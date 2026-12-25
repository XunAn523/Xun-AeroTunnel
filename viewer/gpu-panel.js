'use strict';
const gpuPanel=(()=>{
 const get=id=>document.getElementById(id);
 const box=document.createElement('section');
 box.className='gpuLab';box.id='gpuLab';
 box.innerHTML=`<h4>三维流场 <small id="gpuRenderer"></small></h4>
 <label>场图层<select id="gpuField">
 <option value="off">关闭</option><option value="smoke">实时烟雾 · WebGPU</option><option value="tracers">实时粒子 · WebGPU</option><option value="slice">速度切面</option><option value="speed">速度体渲染</option>
 <option value="slow">低速等值边界</option><option value="reverse">回流区 · Ux &lt; 0</option>
 <option value="curl">涡量等值边界</option><option value="q">Q 等值边界</option><option value="particles">固定轨迹回放</option></select></label>
 <label hidden>切面方向<select id="gpuAxis"><option value="0">X · 横截面</option><option value="1">Y · 纵截面</option><option value="2">Z · 水平面</option></select></label>
 <label hidden>位置<input id="gpuPosition" type="range" min="1" max="99" value="56"></label>
 <label hidden><span id="gpuIsoLabel">阈值</span><input id="gpuThreshold" type="range"></label>
 <label hidden>不透明度<input id="gpuAlpha" type="range" min="10" max="100" value="72"></label>
 <label hidden>粒子密度<input id="gpuDensity" type="range" min="5" max="100" value="45"></label>
 <div id="jetControls" hidden>
  <label>喷口<select id="jetPreset"><option value="rake">车头 · 五束烟线</option><option value="floor">底盘 · 低位</option><option value="tail">车尾 · 上沿</option><option value="sheet">全宽 · 烟幕</option><option value="point">自定义 · 单束</option></select></label>
  <label>纵向 X<input type="range" id="jetX" min="1" max="99" value="6"></label>
  <label>横向 Y<input type="range" id="jetY" min="1" max="99" value="45"></label>
  <label>高度 Z<input type="range" id="jetZ" min="1" max="99" value="37"></label>
  <label>半径 <span id="jetMm"></span><input type="range" id="jetR" min="30" max="500" step="5" value="75"></label>
  <label>粒子上限<select id="jetCount"><option value="32768">32,768</option><option value="131072" selected>131,072</option><option value="262144">262,144</option><option value="524288">524,288</option><option value="1048576">1,048,576</option></select></label>
  <label>烟雾衰减<input type="range" id="jetDecay" min="0" max="90" value="18"></label>
  <label>播放速度<select id="jetRate"><option value="0.25">0.25 ×</option><option value="0.5">0.5 ×</option><option selected value="1">1 ×</option><option value="2">2 ×</option><option value="3">3 ×</option></select></label>
  <div class="labPair"><button id="jetPause" aria-pressed="false">暂停</button><button id="jetReset">重新释放</button></div>
  <output id="jetStatus"></output>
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
 const jets={rake:[6,45,37,75],floor:[7,49,4,55],tail:[50,50,67,115],sheet:[6,50,38,340],point:[6,46,45,125]};
 const jet=()=>['smoke','tracers'].includes(field.value);
 let frozen=false;
 function nozzle(preset,origin,radius){
   get('jetPreset').value=preset;
   const settings=jets[preset].slice();
   if(origin)origin.forEach((v,i)=>settings[i]=Math.round(v*100));
   if(radius!=null)settings[3]=1000*radius;
   ['X','Y','Z','R'].forEach((k,i)=>get('jet'+k).value=settings[i])
 }
 function jetOptions(){
   const preset=get('jetPreset').value;
   return {origin:['X','Y','Z'].map(k=>+get('jet'+k).value/100),shape:preset==='rake'?'rake':preset==='sheet'?'sheet':'point',
     radius:+get('jetR').value/1000,count:+get('jetCount').value,decay:+get('jetDecay').value/10,paused:frozen,rate:+get('jetRate').value}
 }
 function freeze(value){
   frozen=value;get('jetPause').textContent=frozen?'继续':'暂停';get('jetPause').setAttribute('aria-pressed',String(value))
 }
 get('jetPause').onclick=()=>{freeze(!frozen);display()};
 get('jetReset').onclick=()=>{freeze(false);views().forEach(t=>t.field?.reset());display()};
 const iso={slow:[.05,1.25,.05,.75,'U∞'],curl:[1,500,1,60,'s⁻¹'],q:[10,10000,10,500,'s⁻²']};
 function controls(mode){
   const t=iso[mode];
   get('jetControls').hidden=!jet();
   get('jetCount').parentElement.hidden=mode!=='tracers';
   get('jetDecay').parentElement.hidden=mode!=='smoke';
   for(const id of ['gpuAxis','gpuPosition'])get(id).parentElement.hidden=mode!=='slice';
   get('gpuAlpha').parentElement.hidden=['off','particles'].includes(mode);
   get('gpuDensity').parentElement.hidden=mode!=='particles';
   get('gpuOverview').hidden=mode==='off';
   get('gpuThreshold').parentElement.hidden=!t;
   if(t)Object.assign(get('gpuThreshold'),{min:t[0],max:t[1],step:t[2],value:t[3]});
   get('gpuGradient').hidden=!['slice','speed','slow','curl','q'].includes(mode)
 }
 async function display(){
   const seq=++ticket,mode=field.value,threshold=val('Threshold'),read=get('gpuReadout');
   const txt=iso[mode]?threshold+' '+iso[mode][4]:'';
   get('gpuIsoLabel').textContent=txt;
   get('jetMm').textContent=get('jetR').value+' mm';
   get('gpuLegend').textContent=mode==='off'?'':jet()?'稳态速度场 · 蓝慢橙快 · 1× 约为实际流速的 1/20，自动限制步长。仅示踪，不改变气动力。':mode==='particles'?'蓝色较慢，橙色较快 · 稳态回放 1× 为实际速度的 1/20':
     mode==='reverse'?'红色为纵向速度小于零的区域':mode==='q'||mode==='curl'?'高值 → 阈值 '+txt:
     '0　　　 0.6　　　1.0　　 1.35 U∞'+(mode==='slow'?' · ≤ '+txt:'');
   read.textContent=mode==='off'?'':'正在读取末步场，首次需从归档提取…';
   const entries=views();
   const info=await Promise.all(entries.map(async t=>{
     if(!t.field)return mode==='off'?'':'三维场需要 WebGL 2';
     try{return await t.field.show({mode,axis:val('Axis'),position:val('Position')/100,threshold,opacity:val('Alpha')/100,density:val('Density')/100,...jetOptions()})}
     catch(e){return e.message}
   }));
   if(seq===ticket)showCounts();
   if(seq===ticket)read.textContent=info.length===2&&info[0]!==info[1]?'A '+info[0]+' · B '+info[1]:info[0]||''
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
   if(e.target.closest('details'))return pressure();
   if(e.target===field){if(field.value!=='off')roadLab.stop();freeze(false);controls(field.value)}
   if(e.target.id==='jetPreset')nozzle(e.target.value);
   display()
 };
 function monitor(){
   if(jet())get('jetStatus').textContent=views().map(t=>t.field?.live?.()).filter(Boolean).map(r=>r.error||('输运 '+r.clock.toFixed(3)+' s · '+(r.count?r.count.toLocaleString()+' 粒子':'体积烟雾')+' · 分辨率 '+Math.round(r.quality*100)+'%')).join(' / ');
   const states=views().map(t=>t.stats?.());
   const text=states.map(s=>!s?'软件绘制':(s.software?'软件 WebGL 2':'WebGL 2')+' · '+(s.fps?Math.round(s.fps)+' FPS':'静止')).join(' / ');
   get('gpuRenderer').textContent=text;
   get('gpuFrames').textContent=states.map(s=>s?s.name+' · '+s.triangles.toLocaleString()+' 三角面 · '+s.draws+' 次绘制'+(s.fps?' · '+s.fps.toFixed(1)+' FPS · P95 '+s.p95.toFixed(1)+' ms':' · 静止'):'软件回退').join('\n')
 }
 setInterval(()=>{if(!document.hidden&&(!get('lines').hidden||!get('computePanel').hidden))monitor()},1000);
 function connect(){
   pressure();monitor();if(field.value!=='off')display()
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
   if(jet()){nozzle(args.emitter||'rake',args.origin,args.radius_m);get('jetCount').value=args.count||131072}
   freeze(!!args.paused);controls(field.value);await display();
   if(jet()&&!views().some(t=>t.field?.state()===args.mode))throw Error(get('gpuReadout').textContent||'请先加载算例')
 }
 return {fit,connect,command}
})();
