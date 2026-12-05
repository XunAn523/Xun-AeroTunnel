const stlUI=(()=>{
 const zones={deck:'尾箱',roof:'车顶',front:'前杠',rear:'后杠'};
 let timer,serial=0,inflight=false,last,pending;
 function chooser(label,values,current,change){
    const wrap=node('label',label),s=node('select');
    s.setAttribute('aria-label',label);
    for(const v of values)option(s,v,zones[v]||v);
    s.value=current;s.onchange=()=>change(s.value);return add(wrap,s)
 }
 function controls(p,apply){
   const box=node('div',null,'stlForm');
   for(const f of ['mount_zone','units','up','downstream']){
     const t=templates.custom_stl;
     box.append(chooser(t.parameters[f].label,t.fields[f],p[f],v=>{p[f]=v;apply()}))
   }
   return box
 }
 async function library(v){
    const saved=(await tool('custom_part_list')).items;
    const file=node('input');file.type='file';file.accept='.stl';file.id='stlFile';
    const menu=node('select');menu.id='stlLibrary';menu.setAttribute('aria-label','已导入零件');
    option(menu,'','从本地件库选择…');
    const append=x=>option(menu,x.artifact_id,x.name+' · '+x.sha256.slice(0,8));
    saved.forEach(append);
    const note=node('p','请选择单个封闭实体，支持二进制与 ASCII。上限 12 MiB、10 万三角面。','minor');
    const info=node('p'),p={...partDefaults('custom_stl')};
    const accept=action('加入装配',()=>{
       if(p.up[1]===p.downstream[1]){info.textContent='向上轴与向车尾轴必须垂直';return}
       if(vehicleOf(active)?.vehicle_id!==v.vehicle_id)throw Error('车型已切换，请重新选择。');
       draft.custom_stl=p;disabledParts.delete('custom_stl');editingParts.set(v.vehicle_id,'custom_stl');$('modal').close();renderParts()
    },'black');
    accept.id='stlAccept';accept.disabled=true;
    function detail(){
       const x=saved.find(x=>x.artifact_id===menu.value);accept.disabled=!x;
       if(!x){info.textContent='';return}
       Object.assign(p,{artifact_id:x.artifact_id,sha256:x.sha256});
       info.textContent=x.triangles.toLocaleString()+' 面 · 源尺寸 '+x.extents.map(y=>+(y*({m:1000,mm:1,cm:10,in:25.4})[p.units]).toFixed(2)).join(' × ')+' mm'
    }
    const upload=action('导入件库',async()=>{
      const f=file.files[0];if(!f||f.size>12582912||!f.name.toLowerCase().endsWith('.stl')){info.textContent='请选择 12 MiB 以内的 STL 文件';return}
      upload.disabled=accept.disabled=menu.disabled=true;info.textContent='检查封闭性和网格…';
      try{
        const r=await fetch('/api/part-upload?name='+encodeURIComponent(f.name),{method:'POST',body:f});
        const x=await r.json();if(!r.ok)throw Error(x.error||'导入失败');
        if(!saved.some(y=>y.artifact_id===x.artifact_id)){saved.push(x);append(x)}
        menu.value=x.artifact_id;detail()
      }catch(e){info.textContent=e.message;menu.value=''}finally{upload.disabled=menu.disabled=false}
    });upload.id='stlUpload';
    menu.onchange=detail;
    modal('自定义 STL · '+v.name,note,add(node('div',null,'stlForm'),file,upload),node('p','零件库'),menu,
      controls(p,detail),info,node('p','每套方案使用一个自定义件。按选定方向居中，在目标车身表面生成支架。可与模板件组合，替换仅更新草稿。','minor'),accept)
 }
 function sketch(box,p,enabled){
    const text=node('div',enabled?'等待装配检查':'选择 STL 并指定安装面','minor');text.id='stlState';
    box.replaceChildren(node('b',zones[p.mount_zone]+' · '+(p.sha256.slice(0,10)||'未导入')),text,node('small','自动连接 · 调整后重新检查；不提交求解。'))
 }
 function preview(request,v){
   const ticket=++serial;clearTimeout(timer);pending=null;
   if(!request?.parts.custom_stl){showLiveEdit(request);return}
   const params={...request.parts},raw=params.custom_stl;
   const key=JSON.stringify([v.vehicle_id,params]);
   function paint(r){
      if(serial!==ticket||tab!=='parts'||vehicleOf(active)?.vehicle_id!==v.vehicle_id)return;
      const c=r?.checks?.custom_stl;
      const message=c?'已装配 · 离地 '+Math.round(c.ground_clearance_m*1000)+' mm · 轮胎间隙下界 '+Math.round(Math.min(...Object.values(c.wheel_aabb_lower_bound_m))*1000)+' mm':r?.error||'正在检查 STL 安装面…';
      if($('stlState')){txt('stlState',message);$('stlState').className=r?.error?'warn':'minor'}
      const status=q('#parts .draftState');if(status){status.textContent=c?'装配检查通过 · 未计算':message;status.title=message}
      for(const el of all('#fitRun,#fitSweep'))el.disabled=saving||!c||!!q('#parts .invalid input');
      const parts={...params,custom_stl:{...raw,geometry:r?.triangles,warning:c?'':message}};
      showLiveEdit({...request,parts})
   }
   if(last?.key===key){paint(last.value);return}
   paint(null);
   timer=setTimeout(()=>{
     pending=async()=>{
       if(ticket!==serial)return;
       try{
         const value=await post('/api/part-preview?vehicle_id='+encodeURIComponent(v.vehicle_id),params);
         if(value.valid)last={key,value};
         paint(value)
       }catch(e){paint({error:e.message})}
     };
     flush()
   },320)
 }
 async function flush(){
    if(inflight||!pending)return;
    inflight=true;const run=pending;pending=null;
    try{await run()}finally{inflight=false;flush()}
 }
 return {library,controls,sketch,preview,zones}
})();
