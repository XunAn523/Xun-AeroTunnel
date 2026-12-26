const stlUI=(()=>{
 const zones={deck:'尾箱',roof:'车顶',front:'前杠',rear:'后杠',left:'左侧',right:'右侧',direct:'直接接触',integrated:'一体连接',auto:'自动',manual:'手动',true:'是',false:'否'};
 let timer,serial=0,inflight=false,last,pending,settle,checked=Promise.resolve();
 function chooser(label,values,current,change){
    const wrap=node('label',label),s=node('select');
    s.setAttribute('aria-label',label);
    for(const v of values)option(s,v,zones[v]||v);
    s.value=current;s.onchange=()=>change(s.value);return add(wrap,s)
 }
 function controls(p,apply){
   const box=node('div',null,'stlForm');
   for(const f of ['mount_zone','units','up','downstream','connection','anchor_mode','mirror']){
     const t=templates.custom_stl;
     box.append(chooser(t.parameters[f].label,f==='mirror'?[false,true]:t.fields[f],p[f]??t.fields[f][0],v=>{p[f]=f==='mirror'?v==='true':v;apply()}))
   }
   return box
 }
 async function library(v,key='custom_stl'){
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
       garageUI.checkpoint(v);draft[key]=p;disabledParts.delete(key);editingParts.set(v.vehicle_id,key);$('modal').close();renderParts()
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
      controls(p,detail),info,node('p','加入后通过「管理 / 复制」增加同类零件，选中副本可替换为其他 STL。手动锚点和镜像在装配区调整。','minor'),accept)
 }
 function sketch(box,p,enabled){
    const text=node('div',enabled?'等待装配检查':'选择 STL 并指定安装面','minor');text.id='stlState';
    box.replaceChildren(node('b',zones[p.mount_zone]+' · '+(p.sha256.slice(0,10)||'未导入')),text,node('small','Shift + 单击车身设锚点，保留安装面。'))
 }
 function preview(request,v){
   const ticket=++serial;clearTimeout(timer);pending=null;
   settle?.();settle=null;checked=Promise.resolve();
   if(!request||(Object.keys(request.parts).length<2&&!Object.keys(request.parts).some(k=>garageUI.custom(k)||k.includes('__')))){showLiveEdit(request);return}
   const params={...request.parts};
   const key=JSON.stringify([v.vehicle_id,params]);
   function paint(r){
      if(serial!==ticket||tab!=='parts'||vehicleOf(active)?.vehicle_id!==v.vehicle_id)return;
      const c=r?.checks?.[request.selected]||Object.values(r?.checks||{})[0];
      const message=c?'已装配 · 离地 '+Math.round(c.ground_clearance_m*1000)+' mm · 轮胎间隙下界 '+Math.round(Math.min(...Object.values(c.wheel_aabb_lower_bound_m))*1000)+' mm':r?.error||'正在检查安装面与零件干涉…';
      if($('stlState')){
        const mm=x=>Math.round(x*1000);
        const bounds=c?.bounds_m,origin=r?.mounts?.[request.selected]?.origin_m;
        const dims=bounds?' · 尺寸 '+bounds[1].map((x,i)=>mm(x-bounds[0][i])).join(' × ')+' mm':'';
        txt('stlState',message+dims+(origin?' · 中心 '+origin.map(mm).join(' / ')+' mm':''));$('stlState').className=r?.error?'warn':'minor'}
      const status=q('#parts .draftState');if(status){status.textContent=c?(request.pristine?'已载入历史装配':'装配检查通过 · 未计算'):message;status.title=message}
      for(const el of all('#fitRun,#fitSweep,#fitPreview,#fitMesh'))el.disabled=saving||!c||!!q('#parts .invalid input');
      const parts=Object.fromEntries(Object.entries(params).map(([k,p])=>[k,{...p,geometry:r?.pieces?.[k]||(k==='custom_stl'?r?.triangles:null),warning:c?'':message}]));
      for(const row of all('#parts .kitItem[data-part]')){
         row.classList.toggle('collision',!!r?.error&&r.error.includes(row.dataset.part));
         if(row.classList.contains('collision'))row.title=r.error
      }
      showLiveEdit({...request,parts})
   }
   if(last?.key===key){paint(last.value);return}
   paint(null);
   checked=new Promise(done=>{settle=done});
   timer=setTimeout(()=>{
     pending=async()=>{
       if(ticket!==serial)return;
       try{
         const value=await post('/api/part-preview?vehicle_id='+encodeURIComponent(v.vehicle_id),params);
         if(value.valid)last={key,value};
         paint(value)
       }catch(e){paint({error:e.message})}finally{if(ticket===serial){settle?.();settle=null}}
     };
     flush()
   },320)
 }
 async function flush(){
    if(inflight||!pending)return;
    inflight=true;const run=pending;pending=null;
    try{await run()}finally{inflight=false;flush()}
 }
 return {library,controls,sketch,preview,zones,whenChecked:()=>checked}
})();
