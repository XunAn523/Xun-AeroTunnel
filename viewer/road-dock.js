'use strict';
// In-plane response explorer. Keep the integrator's exact event boundaries alongside display frames.
const roadDock=(()=>{
 const wheels=['前左','前右','后左','后右'],colors=['#db6b20','#138391','#8555ba','#4779be'];
 const kind={zero:'零轮载',bump:'压缩限位',droop:'回弹限位',road:'对地',wheel:'轮胎包络'};
 const label={archive:'归档',square:'平方外推',estimate:'平板估算',coefficient:'同组插值',still:'静止',unavailable:'缺失'};
 const num=(v,n=1)=>Number.isFinite(v)?v.toFixed(n):'—';
 const part=k=>k==='body'?'车底':(({rear_wing:'尾翼',front_canard:'前风刃',rear_diffuser:'扩散器',custom_stl:'自定义件'})[k.split('__')[0]]||k.split('__')[0])+(k.includes('__')?' '+k.split('__')[1]:'');
 const lines=[['normal_N','四轮轮载','N'],['load_pct','轮载 / 静载','%'],['travel_mm','悬架行程','mm'],['use_pct','行程利用率','%'],['aero','气动力','N'],['gap_mm','底部离地','mm'],['pitch_deg','俯仰角','°'],['roll_deg','侧倾角','°']];
 function metrics(){
   const list=lines.slice();
   const keys=field=>new Set(session.items.flatMap(([,d])=>Object.keys(d.frames[0][field])));
   for(const k of keys('part_mm'))list.push(['part:'+k,part(k)+' 间隙','mm']);
   for(const k of keys('wing_mm'))list.push(['wing:'+k,part(k)+' 挠度','mm']);
   return list
 }
 let session=null,prior='',mode='normal_N',tab='plot',current,observer;
 const root=()=>document.getElementById('rideDock');
 const create=(tag,text,cls='')=>{
   const el=document.createElement(tag);el.className=cls;if(text!=null)el.textContent=text;return el
 };
 function button(text,fn){const b=create('button',text);b.type='button';b.onclick=fn;return b}
 function data(d){
   if(!d.points)d.points=[...d.frames,...Object.values(d.keyframes||{})].sort((a,b)=>a.step-b.step);
   return d.points
 }
 function at(d,x,key='t'){
   const p=data(d);
   let lo=0,hi=p.length-1;
   if(x<=p[0][key]+1e-10)return p[0];
   if(x>=p[hi][key]-1e-10)return p[hi];
   while(hi-lo>1){const m=(lo+hi)>>1;if(p[m][key]<=x)lo=m;else hi=m}
   const a=p[lo],b=p[hi];if(Math.abs(a[key]-x)<1e-9)return a;
   if(Math.abs(b[key]-x)<1e-9)return b;
   const s=(x-a[key])/(b[key]-a[key]),q={...a};
   const blend=(a,b)=>a==null||b==null?null:a+(b-a)*s;
   for(const k of ['t','kmh','distance_m','accel','pitch_deg','roll_deg','h_mm','gap_mm','centre_m','front_N','rear_N','drag_N'])q[k]=blend(a[k],b[k]);
   for(const k of ['wheel_mm','travel_mm','normal_N','road_mm','load_pct','use_pct'])q[k]=a[k].map((v,i)=>blend(v,b[k][i]));
   for(const e of d.timeline)if(e.kind==='zero'&&q.t>=e.start_s&&q.t<e.end_s)q.normal_N[e.wheel]=0;
   q.wing_mm=Object.fromEntries(Object.keys(a.wing_mm).map(k=>[k,blend(a.wing_mm[k],b.wing_mm[k])]));
   q.part_mm=Object.fromEntries(Object.keys(a.part_mm).map(k=>[k,a.part_mm[k].map((v,i)=>blend(v,b.part_mm[k][i]))]));
   if(a.basis!==b.basis){
     q.basis=[a.basis,b.basis].find(t=>['coefficient','square'].includes(t))||b.basis
   }
   return q
 }
 function ordinate(f){
   if(mode.startsWith('wing:'))return [f.wing_mm[mode.slice(5)]];
   if(mode.startsWith('part:'))return f.part_mm[mode.slice(5)]||[null,null];
   if(mode==='aero')return [f.front_N,f.rear_N,f.drag_N];
   return Array.isArray(f[mode])?f[mode]:[f[mode]]
 }
 function chart(){
   const canvas=root()?.querySelector('#motionPlot');
   if(!canvas||!session||root().hidden)return;
   const width=canvas.clientWidth,height=canvas.clientHeight;
   if(width<30||height<30)return;
   const ratio=Math.min(2,window.devicePixelRatio||1);
   canvas.width=width*ratio;canvas.height=height*ratio;
   const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);
   const x0=46,w=width-54,h=height-26,key=session.distance?'distance_m':'t';
   const ds=session.items.map(x=>x[1]);
   const max=session.max;let lo=Infinity,hi=-Infinity;
   for(const d of ds)for(const f of data(d))for(const y of ordinate(f))if(Number.isFinite(y)&&f[key]<=max){lo=Math.min(lo,y);hi=Math.max(hi,y)}
   ctx.fillStyle=getComputedStyle(root()).color;ctx.font='11px "Segoe UI",sans-serif';
   if(!Number.isFinite(lo)){ctx.fillText('没有可用的气动力',x0,24);return}
   if(hi-lo<.01){lo-=1;hi+=1}
   if(mode==='normal_N'||mode==='travel_mm'){lo=Math.min(lo,0);hi=Math.max(hi,0)}
   const scaleY=y=>8+h*(hi-y)/(hi-lo),scaleX=x=>x0+w*x/max;
   for(const y of [lo,(lo+hi)/2,hi]){
      ctx.fillText(num(y,Math.abs(y)<10?2:0),2,scaleY(y)+3);
      ctx.strokeStyle='#8c837338';ctx.beginPath();ctx.moveTo(x0,scaleY(y));ctx.lineTo(width-8,scaleY(y));ctx.stroke()
   }
   for(let i=0;i<=4;i++)ctx.fillText(num(max*i/4,1)+(session.distance?' m':' s'),scaleX(max*i/4)-(i===4?33:4),height-2);
   ds.forEach((d,j)=>{
     for(const e of d.timeline){
       const l=scaleX(at(d,e.start_s)[key]),r=scaleX(at(d,e.end_s)[key]);
       ctx.fillStyle='#c6562a22';ctx.fillRect(l,4,Math.max(2,r-l),h+8)
     }
     ctx.setLineDash(ds.length===2&&!j?[4,4]:[]);
     for(let i=0;i<ordinate(d.frames[0]).length;i++){
       ctx.beginPath();ctx.strokeStyle=colors[i];ctx.lineWidth=1.6;
       let open=false;
       for(const f of data(d)){
         const v=ordinate(f)[i];if(!Number.isFinite(v)){open=false;continue}
         const x=scaleX(f[key]);if(x>width-7)break;
         if(open)ctx.lineTo(x,scaleY(v));else ctx.moveTo(x,scaleY(v));open=true
       }
       ctx.stroke()
     }
   });
   if(current)update(current)
 }
 function update(arr){
   current=arr;
   const el=root();if(!session||!el||el.hidden)return;
   const f=arr.at(-1),a=arr.length===2?arr[0]:null,mark=el.querySelector('#motionMark');
   if(!mark)return;
   const x=session.distance?f.distance_m:f.t;
   mark.style.left='calc(46px + (100% - 54px) * '+Math.min(1,x/session.max)+')';
   el.querySelector('#motionAt').textContent=num(f.t,4)+' s · '+num(f.distance_m)+' m';
   const values=ordinate(f),va=a?ordinate(a):[];
   el.querySelectorAll('[data-livevalue]').forEach((n,i)=>{
     const v=values[i],u=va[i],prec=mode.startsWith('wing:')?4:1;n.textContent=(a?num(u,prec)+' / ':'')+num(v,prec)+
       (a&&session.compatible&&Number.isFinite(u)&&Number.isFinite(v)?'  Δ '+num(v-u,prec):'')
   });
   el.querySelector('#motionBasis').textContent=arr.map((x,i)=>(a?['A ','B '][i]:'')+label[x.basis]).join('　')+
     (a&&!session.compatible?' · 仅并列':'')+(session.items.some(([,d])=>d.quality==='QUALITY_WARNING')?' · 原档警告':'');
 }
 function draw(){
   const el=root();if(!session||!el)return;
   observer?.disconnect();el.replaceChildren();
   const nav=create('div',null,'motionNav');el.append(nav);
   for(const [k,v] of [['plot','四轮与轴荷'],['events','事件'],['gap','动态间隙'],['basis','载荷依据']]){
     const b=button(v,()=>{tab=k;draw()});b.setAttribute('aria-pressed',String(k===tab));b.dataset.motion=k;nav.append(b)
   }
   const duo=session.items.length===2;
   const main=create('div',null,'motionBody');el.append(main);
   if(tab==='plot'){
     const pick=create('select');pick.id='motionMetric';pick.ariaLabel='对比指标';
     const options=metrics();
     if(!options.some(x=>x[0]===mode))mode='normal_N';
     options.forEach(([k,title,u])=>pick.add(new Option(title+' · '+u,k)));
     pick.value=mode;pick.onchange=()=>{mode=pick.value;draw()};nav.append(pick);
     const holder=create('div',null,'motionChart'),canvas=create('canvas'),mark=create('i');
     canvas.id='motionPlot';mark.id='motionMark';holder.append(canvas,mark);main.append(holder);
     const legend=create('div',null,'motionLegend');
     const head=create('div',duo?'A 虚线 / B 实线':'当前时刻');head.id='motionAt';legend.append(head);
     if(duo)legend.append(create('small','A 虚线 / B 实线'+(session.compatible?'　Δ B − A':'　仅并列')));
     const titles=mode.startsWith('part:')?['对地','轮胎包络']:mode==='aero'?['前轴','后轴','阻力']:Array.isArray(session.items[0][1].frames[0][mode])?wheels:[options.find(x=>x[0]===mode)[1]];
     titles.forEach((name,i)=>{
       const row=create('div'),b=create('b',name),v=create('span');
       b.style.borderLeft='3px solid '+colors[i];v.dataset.livevalue=i;row.append(b,v);legend.append(row)
     });
     const hint=create('small');hint.id='motionBasis';legend.append(hint);
     main.append(legend);
     canvas.onclick=e=>{const ratio=Math.min(1,Math.max(0,(e.offsetX-46)/(canvas.clientWidth-54)));session.jump(ratio*session.max)};
     observer=new ResizeObserver(chart);observer.observe(holder);chart()
   }else{
     main.classList.add('motionList');
     let n=0;
     session.items.forEach(([,d],j)=>{
       const which=duo?['A','B'][j]:'当前';
       if(tab==='basis'){
         const desc=create('div',which+' · '+d.name+' · '+(d.run_id||'无归档')+' · 参数 '+d.rig_version+' · '+(d.quality||'演示')+' · '+d.clearance.backend.toUpperCase());
         const points=d.anchors.map(x=>x.kmh+' km/h '+x.run_id).join('　');
         desc.append(create('small','同组锚点　'+(points||'无')+'　'+(d.clearance.reason||'')));
         desc.append(create('small',' · '+d.hz+' Hz · '+(d.contact==='point'?'单点':'滚圆')+' · '+(d.strict?'禁止外推':'允许外推')+' · '+d.clearance.method));
         main.append(desc);n++;
         d.corners.forEach((w,i)=>{
           const b=button(wheels[i]+' · 最低 '+num(w.min_N,2)+' N · 峰值 '+num(w.max_N)+' N · 压缩 '+num(w.compression_use_pct)+'% / 回弹 '+num(w.extension_use_pct)+'%　›',()=>session.focus(j,w.min_time_s,{wheel:i}));
           main.append(b)
         });
         d.load_sections.forEach((e,i)=>{
           const b=button(num(e.start/d.hz,4)+' s　'+label[e.basis]+'　'+(e.source_ids.join(' + ')||'无')+'　›',()=>session.focus(j,e.start/d.hz,null));main.append(b)
         })
       }else if(tab==='gap'&&d.clearance.missing.length){
         main.append(create('small',which+' · 无法检查 '+d.clearance.missing.map(part).join('、')+'，请核对几何版本或网格规模'))
       }
       if(tab!=='basis')for(const item of tab==='events'?d.timeline:d.clearance.checks){
         const t=item.start_s??item.time_s;
         const s=tab==='events'?num(item.duration_ms,3)+' ms · '+(item.kind==='zero'?'恢复 '+num(item.end_s,4)+' s':'结束 '+num(item.end_s,4)+' s'):
           num(item.mm,2)+' mm · '+(item.contact?'有干涉风险':d.clearance.backend.toUpperCase());
         const b=button('',()=>session.focus(j,t,item));
         b.className='motionJump';b.disabled=session.distance&&at(d,t).distance_m>session.max+1e-7;
         b.append(create('small',which+' · '+num(t,4)+' s'),create('b',(item.key?part(item.key)+' ':'')+(wheels[item.wheel]||'')+' '+kind[item.kind]),create('span',s+'　›'));main.append(b);n++
       }
     });
     if(!n)main.append(create('small','本次响应没有记录到零轮载、限位或干涉事件。'));
     if(tab==='gap')main.append(create('small','点击定位最小间隙点。按实际位移计算，车底分格、零件离散表面与轮胎包络均为几何预检。'))
   }
   nav.append(button('导出 CSV',download));
   if(current)update(current)
 }
 function download(){
   const rows=[['视图','车型','归档','档案版本','质量','动作','时间s','距离m','车速kmh','依据','来源','前轴N','后轴N','阻力N','前左N','前右N','后左N','后右N','车底mm','事件或最小间隙','间隙或时长','俯仰deg','侧倾deg','行程mm 前左/前右/后左/后右','各件对地及轮胎mm','翼梁挠度mm','轮胎接触','积分Hz','对齐','可比性']];
   session.items.forEach(([,d],i)=>{
     const prefix=[session.items.length===1?'当前':['A','B'][i],d.vehicle_id,d.run_id,d.rig_version,d.quality,d.scenario];
     for(const f of data(d))rows.push([...prefix,f.t,f.distance_m,f.kmh,label[f.basis],f.source_ids.join('+'),f.front_N,f.rear_N,f.drag_N,...f.normal_N,f.gap_mm,'','',f.pitch_deg,f.roll_deg,f.travel_mm.join('/'),JSON.stringify(f.part_mm),JSON.stringify(f.wing_mm),d.contact,d.hz,session.distance?'距离':'时间',session.items.length===1?'单车':session.compatible?'同组':'仅并列']);
     for(const e of [...d.timeline,...d.clearance.checks])rows.push([...prefix,e.start_s??e.time_s,...Array(12).fill(''),(e.key||'')+' '+(wheels[e.wheel]||'')+kind[e.kind],e.mm!=null?e.mm+' mm':e.duration_ms+' ms'])
   });
   const text=rows.map(r=>r.map(x=>'"'+String(x??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
   const file=document.createElement('a');file.href=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/csv'}));file.download='XunAero-response.csv';file.click();setTimeout(()=>URL.revokeObjectURL(file.href),1500)
 }
 function open(s){
   close();session=s;tab='plot';
   const list=document.getElementById('dataMenu');
   prior=list.querySelector('[aria-pressed=true]')?.dataset.data||list.firstElementChild?.dataset.data;
   const btn=button('动态响应',()=>desk.showData('rideDock'));
   btn.dataset.data='rideDock';list.prepend(btn);list.scrollLeft=0;
   desk.showData('rideDock',false)
 }
 function close(){
   if(!session)return;
   session=null;current=null;observer?.disconnect();
   document.querySelector('#dataMenu [data-data="rideDock"]')?.remove();
   if(!root().hidden)desk.showData(prior||'loads',false);
   root().replaceChildren();root().hidden=true
 }
 return {open,close,draw,update,at,label}
})();

