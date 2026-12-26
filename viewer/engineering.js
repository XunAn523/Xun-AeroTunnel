const engineeringUI=(()=>{
 let epoch=0,chosen,inspected,report,field,linked=true,diff=false,span=.1,saved;
 const measures=[['前轴下压力','front_down_N','N'],['后轴下压力','rear_down_N','N'],['总下压力','down_N','N'],['风阻','drag_N','N'],['Cd','Cd',''],['Cl','Cl',''],['CdA','CdA','m²'],['俯仰力矩','pitch_Nm','N·m'],['克服风阻功率','power_W','W']];
 const number=(x,n=2)=>x==null?'—':x.toFixed(n),sign=(x,n)=>x==null?'—':(x>0?'+':'')+number(x,n);
 const root=()=>$('engineering');
 function table(head,rows){
   const t=node('table');for(const row of [head,...rows])t.append(add(node('tr'),...row.map(x=>node(row===head?'th':'td',x))));
   return t
 }
 function loads(r,full=false){
   return table(['气动载荷','A','B','Δ B − A'],measures.slice(0,full?9:5).map(([name,k,unit])=>{
     const n=unit==='N'||unit==='W'?2:4;
     return [name+' '+unit,number(r.reference.values[k],n),number(r.candidate.values[k],n),sign(r.delta?.[k],n)]
   }))
 }
 function pressure(r){
   if(r.pressure_error)return node('p',r.pressure_error,'warn');
   if(!r.pressure)return node('p',r.reason+'。保留两侧各自的压力场与载荷，不计算差值。','warn');
   return table(['壁面分区','匹配 m²','覆盖','均值 ΔCp','均值 Δp / Pa','均值 |ΔCp|'],Object.entries(r.pressure.regions).map(([name,s])=>
     [name+(s.coverage<(r.pressure.coverage_hint??.8)?' *':''),number(s.matched_m2,2),number(s.coverage*100,1)+'%',sign(s.mean_dcp,4),sign(s.mean_dp_Pa,2),number(s.mean_abs_dcp,4)]))
 }
 function ready(w,id){
   if(tab!=='engineering'||!report||id!==report.candidate.run_id)return;
   const scale=w.document.getElementById('scale');
   if(!scale)return;
   const active=diff&&field;
   scale.dataset.delta=active?span:'';
   w.tunnel.difference(active||null,span);
   w.applyAction('mode',mode)
 }
 function color(){
   if(diff)setMode('cp');
   for(const f of all('#viewer iframe'))if(f.contentWindow?.tunnel)ready(f.contentWindow,f.dataset.id);
   $('engDiff').textContent=diff?'B · ΔCp':'B · Cp';
   $('engDiff').classList.toggle('on',diff);$('engSpan').disabled=!diff
 }
 function close(){
   ++epoch;report=field=null;
   if(saved){for(const [k,v] of Object.entries(saved))$(k).checked=v;saved=null}
   inspected=null;speedUI.resetView();drawFleet()
 }
 async function open(){
   const request=++epoch;
   root().replaceChildren(node('p','正在读取已核验算例…'));
   const rows=(await tool('engineering_cases')).items;
   if(epoch!==request)return;
   if(rows.length<2){root().replaceChildren(node('p','需要两份已发布的算例。'));return}
   saved={flow:$('flow').checked,lowFlow:$('lowFlow').checked};
   $('flow').checked=$('lowFlow').checked=false;
   const lookup=id=>rows.find(x=>x.run_id===id),a=node('select'),b=node('select');
   a.id='engA';b.id='engB';
   for(const s of [a,b]){
     s.setAttribute('aria-label',s===a?'参照 A':'候选 B');
     for(const r of rows){
        const item=r.speed_kmh+' km/h · '+r.name;
        const same=rows.some(other=>other!==r&&other.name===r.name&&other.speed_kmh===r.speed_kmh);
        option(s,r.run_id,item+(same?' · '+r.run_id.slice(-5):''));
        s.lastElementChild.title=item+' · '+r.run_id
     }
   }
   const url=new URLSearchParams(location.search),ids=chosen||[url.get('a'),url.get('b')];chosen=null;
   if(ids.some(id=>id&&!lookup(id))){root().replaceChildren(node('p','指定算例已不可用，请核对原件与清单。','warn'));return}
   const cur=lookup(active)||lookup(stockTag())||rows[0];
   const first=lookup(ids[0])||(cur.baseline_id!==cur.run_id&&lookup(cur.baseline_id))||cur;
   const other=lookup(ids[1])||(cur!==first&&cur)||rows.find(x=>x.vehicle_id===first.vehicle_id&&x.speed_kmh===first.speed_kmh&&x!==first)||rows.find(x=>x!==first);
   a.value=first.run_id;b.value=other.run_id;
   const bar=node('div',null,'engBar'),buttons=node('div',null,'engBar'),body=node('div',null,'engBody');
   const sync=action('联动视角',()=>{linked=!linked;sync.classList.toggle('on',linked);if(linked&&windows().length===2)windows()[1].tunnel.setCamera(windows()[0].tunnel.camera())});
   sync.classList.toggle('on',linked);
   const toggle=action('B · Cp',()=>{diff=!diff;color()});toggle.id='engDiff';toggle.title='切换 B 原始压力和 B − A 压力差';
   const range=node('select');range.id='engSpan';range.setAttribute('aria-label','ΔCp 色标范围');
   for(const x of [.02,.05,.1,.25,.5,1])option(range,x,'± '+x);
   range.value=String(span);range.onchange=()=>{span=+range.value;color()};
   const html=action('导出工程报告',()=>download(true),'on'),json=action('JSON',()=>download(false));html.id='engReport';
   const flip=action('交换 A / B',()=>{const temp=a.value;a.value=b.value;b.value=temp;return run()});
   bar.append(node('b','A　参照方案'),flip,a,node('b','B　当前方案'),b);
   const pin=action('固定到复盘',async()=>{
     if(!report)return;
     pin.disabled=true;
     try{await reviewUI.pin([report.reference.run_id,report.candidate.run_id],{mode,diff:diff&&mode==='cp',span,linked,label:mode==='mesh'?'表面网格':diff?'B − A · ΔCp ±'+span:'Cp −1.5 至 +1'})}
     finally{pin.disabled=!report}
   });
   pin.title='保存当前视角与两张截图至本机对象存储，返回后保存项目版本';pin.id='pinReview';
   buttons.append(sync,toggle,range,pin,node('span','', 'engStatus'),node('div',null,'space'),html,json);
   root().replaceChildren(bar,buttons);desk.sheet('压力与轴荷明细',body);
   async function run(){
      const i=++epoch,one=lookup(a.value),two=lookup(b.value);
      for(const pick of [a,b])pick.title=pick.selectedOptions[0]?.title||'';
      buttons.querySelector('.qaWhy')?.remove();report=field=null;diff=false;toggle.disabled=html.disabled=json.disabled=range.disabled=true;
      toggle.textContent='B · Cp';toggle.classList.remove('on');
      const status=buttons.querySelector('.engStatus');status.textContent='';
      body.replaceChildren(node('p','正在核验来源、匹配壁面…'));
      if(a.value===b.value){body.replaceChildren(node('p','请选择两个不同算例。'));inspected=null;speedUI.resetView();drawFleet();return}
      const ids=[one.run_id,two.run_id],labels={};pin.hidden=!reviewUI.canPin(ids);pin.disabled=true;
      [one,two].forEach((row,j)=>labels[row.run_id]=(j?'B · ':'A · ')+row.name+' · '+row.speed_kmh+' km/h');
      inspected=two;
      $('flow').checked=$('lowFlow').checked=false;
      speedUI.showScene(ids,labels,two.run_id,two.speed_kmh,two.scheme,true);$('dual').disabled=true;drawFleet();
      try{
        const early=await tool('comparison_diagnostics',{reference:a.value,candidate:b.value});if(i!==epoch)return;
        body.replaceChildren(add(node('div',null,'engTables'),loads({...early,delta:early.diagnostic.delta}),node('p','已读取载荷，正在核验压力场…','minor')),node('div',early.diagnostic.conclusion,'engNote'));
        const response=await fetch('/api/pressure?'+new URLSearchParams({reference:a.value,candidate:b.value,backend:$('gpuBackend').value}));
        const r=await response.json();if(i!==epoch)return;
        if(!response.ok)throw Error(r.error||'壁面不可用');
        if(r.pressure){
          const raw=atob(r.pressure.field);delete r.pressure.field;
          field=new Float32Array(Uint8Array.from(raw,c=>c.charCodeAt(0)).buffer);
          status.textContent=(r.pressure.interpolation==='cuda'?'CUDA':'CPU')+' · 匹配 '+number(100*r.pressure.regions['整车'].coverage,1)+'% · 灰色未匹配';
          toggle.disabled=false
        }else status.textContent='仅并列';
        report=r;pin.disabled=html.disabled=json.disabled=false;
        body.replaceChildren(add(node('div',null,'engTables'),loads(r),pressure(r)),node('div',r.conclusion,'engNote'));
        if(r.pressure?.low_coverage?.length)body.append(node('div','* '+r.pressure.coverage_notice,'engNote warn'));
        if(r.quality_warning)body.append(node('div','质量警告 · 结果仅供趋势分析，尚未通过工程验证。','engNote warn'));
        const method=add(node('details'),node('summary','匹配方法与数据来源'),node('p',r.method),node('p',ids.join('　/　')));
        if(r.pressure)method.append(node('p','未匹配面按法向优先归类，面积单位 m²。'),table(['分区','法向不符','距离过大','未匹配'],Object.entries(r.pressure.regions).map(([k,x])=>[k,number(x.normal_excluded_m2,3),number(x.distance_excluded_m2,3),number(x.unmatched_m2,3)])));
        method.append(node('p','A　'+checkText(r.reference)),node('p','B　'+checkText(r.candidate)));body.append(method);buttons.querySelector('.qaWhy')?.remove();status.after(reviewUI.why(r.diagnostic));
      }catch(e){if(i===epoch)body.replaceChildren(node('p',e.message,'warn'),action('重试读取',run))}
   }
   a.onchange=b.onchange=()=>run().catch(showError);await run()
 }
 function checkText(v){
    const x=v.checks,mark=b=>b==null?'未知':b?'通过':'未通过';
    return [(x.cells||0).toLocaleString()+' 单元','网格 '+mark(x.checkMesh_fv),'扩展几何 '+mark(x.checkMesh_allGeometry),'残差 '+mark(x.residual_pass),'压力残差中位数 '+(x.median_residuals?.p?.toExponential(3)||'—'),'载荷稳定性 '+Object.entries(x.loads_pass||{}).map(([k,b])=>k+' '+mark(b)).join('、')].join('　·　')
 }
 function credit(v){
    const car=fleet.find(x=>x.vehicle_id===v.vehicle_id),spec=car?.spec||{};
    return '车模改自 '+(car?.profile?.credit||spec.credit||'本地导入')+' · '+(car?.profile?.source||spec.source||'')
 }
 function download(asHtml){
   const r=report;if(!r)return;
   const rows=[r.reference,r.candidate],out=node('article');
   const generated=new Date().toISOString();
   let content=JSON.stringify({generated,...r},null,2);
   if(asHtml){
     const frames=all('#viewer iframe');
     if(frames.length!==2||rows.some((r,i)=>frames[i].dataset.id!==r.run_id||!frames[i].contentWindow?.tunnel))throw Error('请等待 A、B 视图加载完成');
     out.append(node('small','XunAeroTunnel　 /　 '+generated),node('h1','整车气动对比报告'),node('strong',(r.quality_warning?'质量警告　':'')+'工程试算 · 未经实车校准，不作为定型依据'),node('p',r.conclusion));
     const pair=node('section');
     rows.forEach((row,i)=>{
       const img=node('img');img.src=frames[i].contentWindow.tunnel.capture();
       const delta=i&&diff;
       const title=(i?'B':'A')+'　'+row.name+' · '+row.speed_kmh+' km/h';
       const figure=add(node('div'),node('b',title),img,node('small',mode==='mesh'?'表面网格':delta?'ΔCp　−'+span+' 至 +'+span+'　灰色未匹配':'压力 Cp　−1.5 至 +1'));
       if(mode==='cp')figure.append(node('div',null,'scale'));pair.append(figure)
     });
     out.append(pair,node('h2','载荷与系数'),loads(r,true),node('h2','分段诊断'),reviewUI.diagnosis(r.diagnostic),node('h2','壁面压力变化'),pressure(r),node('p',r.pressure?.coverage_notice||''),node('p',r.method));
     out.append(node('h2','工况、装配与追溯'));
     rows.forEach((v,i)=>{
       const box=add(node('div',null,'source'),node('b',(i?'B　':'A　')+v.name+'　/　'+v.quality),
         node('p',[v.speed_kmh+' km/h',v.yaw_deg+'°',v.density_kg_m3+' kg/m³',v.dynamic_pressure_Pa+' Pa','参考面积 '+v.area_m2+' m²','轴距 '+v.wheelbase_m+' m','OpenFOAM '+v.solver,v.backend,v.profile_id].join('　·　')),
         node('p',checkText(v)),node('p',credit(v)),
         node('code',v.run_id+'　'+(v.assembly_id||'原车')+'　SHA-256 '+v.manifest),
         node('pre',JSON.stringify(v.parameters,null,2)));
       out.append(box)
     });
     content='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>XunAeroTunnel 工程报告</title><style>body{max-width:960px;margin:4% auto;padding:0 16px;color:#203547;font:14px/1.55 system-ui}h1,h2{border-bottom:2px solid #25455d}strong{color:#ac4813}section{display:grid;grid-template-columns:1fr 1fr;gap:10px}img{width:100%;display:block}section,table,.source{break-inside:avoid}h2{break-after:avoid}table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}th,td{padding:4px;border-bottom:1px solid #d7dfe4}td:first-child,th:first-child{text-align:left}pre,code{white-space:pre-wrap;overflow-wrap:anywhere}.scale{width:170px;height:6px;background:linear-gradient(90deg,#17397c,#2582c3,#8dcae1,#f1f0de,#ed9961,#c33239);print-color-adjust:exact}@media print{body{margin:0;font-size:11px}}</style>'+out.outerHTML+'</html>'
   }
   const link=node('a');link.download='XunAero-'+r.reference.run_id+'-'+r.candidate.run_id+(asHtml?'.html':'.json');
   link.href=URL.createObjectURL(new Blob([content],{type:asHtml?'text/html;charset=utf-8':'application/json'}));link.click();setTimeout(()=>URL.revokeObjectURL(link.href),60000)
 }
 async function select(ids,delta=false,view=null){
   if(tab==='engineering')selectTab('loads');
   chosen=ids;await selectTab('engineering');
   if(!report||report.reference.run_id!==ids[0]||report.candidate.run_id!==ids[1])throw Error('未能加载指定算例');
   if(view){
      if([.02,.05,.1,.25,.5,1].includes(view.span)){span=view.span;$('engSpan').value=String(span)}
      if(typeof view.linked==='boolean'&&view.linked!==linked)q('#engineering .engBar+.engBar button')?.click();
      setMode(view.mode==='mesh'?'mesh':'cp');
      const n=epoch;
      for(let i=0;i<100&&n===epoch;i++){
         const frames=all('#viewer iframe');
         if(frames.length===2&&frames.every((f,i)=>f.dataset.id===ids[i]&&f.contentWindow?.tunnel)){
           frames.forEach((f,j)=>{const camera=view.cameras?.[j];if(camera)f.contentWindow.tunnel.setCamera(camera)});
           break
         }
         await new Promise(resolve=>setTimeout(resolve,60))
      }
      if(n!==epoch)return
   }
   if(delta){
     if(!field)throw Error(report.pressure_error||report.reason);
     diff=true;color()
   }
 }
 return {scene:()=>inspected,select,ready,open,close,linked:()=>tab!=='engineering'||linked}
})();
