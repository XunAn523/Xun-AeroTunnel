const garageUI=(()=>{
 const base=k=>k.split('__')[0],custom=k=>base(k)==='custom_stl';
 const registry=source=>new Proxy(source,{get:(target,key)=>typeof key==='string'?target[base(key)]:target[key]});
 const memory=new Map();
 function state(v){
    const vid=v.vehicle_id;
    if(!memory.has(vid))memory.set(vid,{labels:{},locked:new Set(),undo:[],redo:[]});
    return memory.get(vid)
 }
 function snapshot(v){
    const m=state(v);
    return {parts:structuredClone(draft),disabled:[...disabledParts],labels:{...m.labels},locked:[...m.locked],pick:editingParts.get(v.vehicle_id)}
 }
 function checkpoint(v){
    const m=state(v),s=snapshot(v);
    if(JSON.stringify(m.undo.at(-1))!==JSON.stringify(s))m.undo.push(s);
    if(m.undo.length>40)m.undo.shift();m.redo=[]
 }
 function apply(v,s){
    const m=state(v);m.locked=new Set(s.locked);m.labels={...s.labels};
    draft=structuredClone(s.parts);disabledParts=new Set(s.disabled);
    editingParts.set(v.vehicle_id,s.pick||Object.keys(draft)[0]);renderParts()
 }
 function undo(v,from,to){
   const m=state(v);
   if(m[from].length){m[to].push(snapshot(v));apply(v,m[from].pop())}
 }
 function label(v,k){
    return state(v).labels[k]||templates[k].name+(k.includes('__')?' · '+k.split('__')[1].slice(-4):'')
 }
 function duplicate(v,k,mirror){
    if(!draft[k])return;
    if(Object.keys(draft).length>=32)throw Error('每套装配最多 32 件');
    const name=base(k)+'__'+crypto.randomUUID().slice(0,8),copy=structuredClone(draft[k]);
    const q=draft[k];checkpoint(v);
    if(mirror){
       if(custom(k)){
          copy.mirror=!q.mirror;
          if(['left','right'].includes(q.mount_zone))copy.mount_zone=q.mount_zone==='left'?'right':'left';
          else copy.lateral_mm=-(q.lateral_mm||0);
       }else if(base(k)==='front_canard'){
          if(q.side==='both')q.side='left';
          copy.side=q.side==='right'?'left':'right'
       }
    }
    draft[name]=copy;state(v).labels[name]=label(v,k)+(mirror?' · 镜像':' · 副本');
    editingParts.set(v.vehicle_id,name);renderParts();
    qScroll(name)
 }
 function qScroll(name){q('[data-edit="'+name+'"]')?.scrollIntoView({block:'nearest'})}
 function pick(k){
    if(tab!=='parts'||!draft[k]||!validConfiguration())return;
    editingParts.set(vehicleOf(active).vehicle_id,k);renderParts();qScroll(k)
 }
 function place([x,y,z]){
    if(tab!=='parts'||saving||!validConfiguration())return;
    const v=vehicleOf(active),k=editingParts.get(v.vehicle_id)||Object.keys(liveEdit?.parts||{})[0],p=draft[k];
    if(!p||!custom(k)||disabledParts.has(k)||state(v).locked.has(k))return;
    const side=['left','right'].includes(p.mount_zone);
    const anchor=Math.round((['front','rear'].includes(p.mount_zone)?z:x)*1000);
    const lateral=Math.round((side?z-.35:y)*1000);
    if(Math.abs(anchor)>2950||Math.abs(lateral)>600)return showError(Error('所选位置超出当前零件的可调范围，请选择其他位置。'));
    checkpoint(v);Object.assign(p,{anchor_mode:'manual',anchor_mm:anchor,lateral_mm:lateral});renderParts()
 }
 function manage(v,k){
    const m=state(v),name=node('input'),locked=m.locked.has(k);
    name.value=label(v,k);name.maxLength=50;name.id='instanceLabel';
    const bar=node('div',null,'revRow');
    bar.append(action(locked?'解锁':'锁定',()=>{checkpoint(v);if(locked)m.locked.delete(k);else m.locked.add(k);$('modal').close();renderParts()}));
    if(base(k)!=='rear_diffuser')bar.append(action('复制零件',()=>{$('modal').close();duplicate(v,k,false)}));
    if((custom(k)||base(k)==='front_canard')&&!locked)bar.append(action('镜像复制',()=>{$('modal').close();duplicate(v,k,true)}));
    bar.append(action('确定名称',()=>{checkpoint(v);m.labels[k]=name.value.trim()||templates[k].name;$('modal').close();renderParts()},'black'));
    modal('管理零件',node('p',k,'minor'),name,bar,node('p','复制件保留原始尺寸和位置。重叠时请移动副本后再检查。','minor'))
 }
 async function library(v){
    const saved=(await tool('assembly_kit_list')).items;
    const menu=node('select'),title=node('input'),status=node('section',null,'qaDetail'),buttons=node('div',null,'revRow');
    title.id='kitName';title.value=v.name+' · 组合';title.maxLength=64;
    menu.id='kitSelect';option(menu,'','当前装配');
    for(const x of saved)option(menu,x.kit_id,x.name+' · '+x.kit_id.slice(-4));
    const get=()=>saved.find(x=>x.kit_id===menu.value)||snapshot(v);
    menu.onchange=()=>{status.replaceChildren();const s=get();title.value=s.name||v.name+' · 组合';for(const k in s.parts)status.append(node('p',(s.labels[k]||templates[k].name)+(s.disabled.includes(k)?' · 已停用':'')))};
    const load=(vid,s)=>async()=>{
       $('modal').close();if(vehicleOf(active).vehicle_id!==vid)await pickCar(vid);
       const car=vehicleOf(active);if(car.vehicle_id!==vid)throw Error('车型已切换');
       if(tab!=='parts')selectTab('parts');checkpoint(car);apply(car,s);storeDraft()
    };
    buttons.append(action('保存当前套件',async()=>{
       const s=snapshot(v);delete s.pick;
       s.locked=s.locked.filter(k=>s.parts[k]);s.labels=Object.fromEntries(Object.entries(s.labels).filter(([k])=>s.parts[k]));
       const r=await tool('assembly_kit_save',{...s,name:title.value,vehicle_id:v.vehicle_id,idempotency_key:crypto.randomUUID()});
       saved.unshift(r);option(menu,r.kit_id,r.name);menu.value=r.kit_id;menu.onchange();status.prepend(node('b','已保存套件'))
    }),action('载入本车草稿',()=>load(v.vehicle_id,get())()),action('所有车型试装',async()=>{
       const s=get();status.replaceChildren();const results=[];
       const download=action('导出检查单',()=>{
          const a=node('a');a.download='assembly-audit.json';
          a.href=URL.createObjectURL(new Blob([JSON.stringify({kit:s,results,submitted:false,engineering_release:false},null,2)],{type:'application/json'}));
          a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
       });download.disabled=true;status.append(download);
       for(const car of fleet){
          if(!status.isConnected||!$('modal').open)return;
          const line=add(node('div',null,'revRow'),node('b',car.name),node('span','正在检查…'));status.append(line);
          try{
            const r=(await tool('assembly_validate',{vehicle_ids:[car.vehicle_id],parts:s.parts,disabled:s.disabled})).items[0];
            results.push({...r,profile:car.profile});line.lastChild.textContent=r.valid?'通过 · '+Object.keys(r.checks).length+' 件':r.error;
            if(!r.valid)line.lastChild.className='warn';
            line.append(action(r.valid?'载入':'调整',load(car.vehicle_id,s)))
          }catch(e){line.lastChild.textContent=e.message;results.push({vehicle_id:car.vehicle_id,error:e.message})}
       }
       download.disabled=false
    },'black'));
    modal('套件库与多车试装',menu,title,buttons,node('p','逐车重新寻找安装点。不会保存修订或提交求解。','minor'),status);menu.onchange()
 }
 function toolbar(v){
    const bar=node('div',null,'kitToolbar');
    const kits=action('套件库',()=>library(v));kits.id='kitLibrary';
    bar.append(kits,action('撤销',()=>undo(v,'undo','redo')),action('重做',()=>undo(v,'redo','undo')));
    const device=action('风道',()=>devices.editor(v));device.id='deviceOpen';device.title='风机与空气密封幕 · 独立试验';bar.append(device);
    return bar
 }
 function profile(v){
    const p=v.profile;if(!p)return node('span');
    const box=node('details',null,'qaDetail');
    box.append(node('summary','几何版本 · '+p.geometry_version.slice(0,12)),
      node('p',p.frame+'　·　'+(v.spec?.aliases||[]).join(' / ')),
      node('p','前轴中心 '+p.front_center?.join(' / ')+'　后轴中心 '+p.rear_center?.join(' / ')),
      node('p','候选安装区 '+p.mounts.map(k=>stlUI.zones[k]).join(' · ')+'，实际可用性以试装结果为准。'),
      node('p',p.credit+' · '+(p.source_sha256||'未记录来源摘要')));
    return box
 }
 return {place,registry,base,custom,state,checkpoint,label,manage,toolbar,profile,pick}
})();
window.selectDraftPart=k=>garageUI.pick(k);
window.mountDraftPoint=point=>garageUI.place(point);
