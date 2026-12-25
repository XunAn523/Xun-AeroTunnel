'use strict';
(async()=>{
 const id=k=>document.getElementById(k),cmd=new URLSearchParams(location.search),ref=cmd.get('id');
 const path=ref.startsWith('asm-')?'/assembly/'+ref+'/wall.json':ref.startsWith('job-')?'/wall/'+ref:'/data/'+ref;
 const root=id('private');
 for(const k of 'stats foot historic wallHeight height sectionHelp readout position flux stations quality metrics velocityScale dialog dialogTitle dialogContent close spin full save count visibleCount'.split(' ')){
   const e=document.createElement('div');e.id=k;root.append(e)
 }
 for(const name of ['flow','lowFlow','floor','measure','motion','density','playback']){
    const el=document.createElement('input');el.type=name==='density'?'range':'checkbox';el.id=name;el.checked=['flow','lowFlow','floor'].includes(name);
    if(name==='density')el.value=29;
    if(name==='playback'){el.type='number';el.value=1}root.append(el)
 }
 for(const [key,names] of Object.entries({mode:['cp','mesh'],view:['home','base','top','side','rear','front']}))for(const k of names){
    const btn=document.createElement('button');btn.dataset[key]=k;root.append(btn)
 }
 try{
  const data=await fetch(path).then(r=>{if(!r.ok)throw Error('数据尚未就绪');return r.json()});
  const preview=!!data.meta.preview;
  id('packed').textContent=JSON.stringify(data);
  const js=document.createElement('script');js.src='/ui/app.js';
  await new Promise((resolve,reject)=>{js.onload=resolve;js.onerror=reject;document.body.append(js)});
  if(!window.tunnel)throw Error('无法初始化三维画面');
  const btn=(key,k)=>root.querySelector('[data-'+key+'="'+k+'"]');
  id('caption').style.display=preview?'none':'block';
  const name=(cmd.get('label')||data.meta.vehicle_name||'当前车型').replace(/ · [0-9.]+ km\/h$/,'');
  const badge=document.querySelector('.water span'),tag=name.match(/^([AB]) · /);
  document.querySelector('h1').textContent=tag?name.slice(tag[0].length):name;
  badge.hidden=!tag;
  if(tag){badge.textContent=tag[1];badge.dataset.slot=tag[1]}
  if(preview){id('caption').style.display='block';id('caption').textContent='几何预览 · 尚未求解'}
  // This frame belongs to one vehicle. Never build a draft on an already
  // modified wall. Reuse the current data only if this is the stock source.
  const viewport=id('viewport'),water=document.querySelector('.water'),heading=water.querySelector('h1');
  const originalName=heading.textContent;
  const label=document.createElement('div');label.className='liveLabel';water.append(label);
  let prepared=null,version=0,queued=0,next=null;
  window.prepareDraft=(source,fixed)=>{
    if(!prepared){
      const wall=source===ref?Promise.resolve(data.wall):fetch('/data/'+encodeURIComponent(source))
        .then(async r=>{if(!r.ok)throw Error('无法读取原车网格');return (await r.json()).wall});
      prepared=wall.then(w=>window.tunnel.prepareAssembly(w,fixed)).catch(e=>{prepared=null;throw e});
    }
    return prepared;
  };
  window.updateDraft=request=>{
    ++version;next=request;
    if(!request){
      if(queued)cancelAnimationFrame(queued);
      queued=0;
      if(!viewport.classList.contains('live'))return;
      viewport.classList.remove('live','preparing');delete viewport.dataset.count;
      heading.textContent=originalName;label.textContent='';
      window.tunnel.setAssembly(null);window.liveAssembly=null;
      if(preview)id('caption').textContent='几何预览 · 尚未求解';
      return;
    }
    if(!viewport.classList.contains('live')){
      viewport.classList.add('live','preparing');heading.textContent=request.name;
      label.textContent='正在读取原车网格…';
    }
    // Coalesce bursts of pointer/input events. A late fetch never overwrites
    // a new configuration, a return to the solved view or a different car.
    if(queued)return;
    queued=requestAnimationFrame(async()=>{
      queued=0;
      const ticket=version,{source,fixed,parts}=next;
      try{
        await window.prepareDraft(source,fixed);
        if(ticket!==version)return;
        const state=window.tunnel.setAssembly(parts,next.selected);
        window.liveAssembly={...state,version:ticket,source};
        window.parent.dispatchEvent(new Event('xa-assembly-ready'));
        viewport.classList.remove('preparing');
        const message=state.warnings[0]||(state.parts.length>1&&window.tunnel.difference?'橙色为选中件 · 点击切换':state.parts.length?'橙色为改装件':'已移除所有改装件');
        heading.textContent=next.pristine?'装配预览':'装配草稿 · 待计算';
        heading.title=next.name;
        viewport.dataset.count=state.parts.length+' 个零件　·　尺寸 mm';
        label.textContent=message;
        label.classList.toggle('warn',!!state.warnings.length);
        label.title=state.warnings.join(' / ');
      }catch(e){
        if(ticket!==version)return;
        window.liveAssembly=null;viewport.classList.add('preparing');
        label.textContent='预览失败 · '+e.message+'，调整参数后重试';
      }
    });
  };
  window.applyAction=(key,v)=>{
    if(key==='mode'&&!(preview&&v==='cp'))btn(key,v).click();
    if(key==='camera'){
        if(v.position||v.yaw!==undefined)window.tunnel.setCamera(v);
        else btn('view',v.preset).click();
        if(Boolean(v.spin)!==window.tunnel.camera().spin)id('spin').click()
    }
    if(key==='layers')for(const [k,val] of Object.entries(v)){
        if(!['flow','lowFlow','measure','floor','motion','density','playback'].includes(k))continue;
        const input=id(k);if(k==='density'||k==='playback')input.value=val;else input.checked=val;
        input.dispatchEvent(new Event('input'))
    }
    if(key==='station'&&!preview)id('stations').children[v.index]?.click();
    if(key==='save')id('save').click()
  };
  window.snapshot=()=>({camera:window.tunnel.camera(),count:id('count').textContent,visible:id('visibleCount').textContent,
     layers:Object.fromEntries(['flow','lowFlow','measure','floor','motion','density','playback'].map(k=>[k,k==='density'||k==='playback'?+id(k).value:id(k).checked]))});
  window.parent.frameReady(window,ref);
 }catch(error){id('status').hidden=false;id('status').textContent='视图加载失败 · '+error.message}
})();