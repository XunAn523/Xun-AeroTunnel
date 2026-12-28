'use strict';
const agentBridge=(()=>{
 const slot='xunaero.chat.provider';
 let enabled=false,cloud=false,provider='local',rows=null,approval='',progressFor='',localLabel='本地模型';
 const access={read:'查询',view:'视图',confirm:'需确认',host:'工作台',blocked:'未开放'};
 async function read(url){
    const r=await fetch(url,{cache:'no-store'});
    if(!r.ok)throw Error('工作台服务暂不可用，请刷新后重试');
    return r.json()
 }
 function paint(){
    if(!enabled)return;
    const external=provider==='codex';
    txt('engine',external?'Codex':localLabel);
    $('modelPicker').classList.toggle('usingCodex',external);
    $('modelPicker').title=external?'Codex · 联网推理，点击切换模型':localLabel+' · 点击切换模型';
    $('modelPicker').setAttribute('aria-label','选择模型，当前为 '+$('engine').textContent);
    $('remote').hidden=!cloud||external;
    for(const b of all('[data-provider]'))b.setAttribute('aria-pressed',String(b.dataset.provider===provider))
 }
 function select(name){
    provider=name;sessionStorage.setItem(slot,provider);externalToken='';paint();closePopups();
    $('sentence').focus()
 }
 function popup(button,menu){
    const open=menu.hidden;closePopups();if(!open)return false;
    menuTrigger=button;button.setAttribute('aria-expanded','true');menu.hidden=false;return true
 }
 async function status(fresh=false){
    txt('codexStatus','正在检测本机登录…');$('pickCodex').disabled=true;
    const d=(await read('/api/agent/status'+(fresh?'?fresh=true':''))).codex;
    txt('codexStatus',d.message);$('pickCodex').disabled=!d.ready;
    $('pickCodex').title=d.model+' · '+d.message;return d
 }
 function init(health){
    enabled=!!health.chat_bridge;
    localLabel=health.model==='rules'?'本地规则':'本地 Qwen';
    $('modelPicker').disabled=!enabled;$('openMcp').hidden=!enabled;
    if(!enabled){txt('engine',localLabel);return}
    cloud=health.external;
    provider=sessionStorage.getItem(slot)==='codex'?'codex':'local';
    txt('localModelLabel',localLabel);txt('localStatus',health.model==='rules'?'仅本机处理':health.model);
    $('modelPicker').onclick=safely(async()=>{
       if(popup($('modelPicker'),$('modelMenu')))await status()
    });
    $('probeCodex').onclick=safely(()=>status(true));
    $('pickLocal').onclick=()=>select('local');
    $('pickCodex').onclick=safely(async()=>{
       closePopups();
       if(provider==='codex')return;
       const ok=await edit('在当前标签页使用 Codex',{confirm:true,label:'使用 Codex',note:
         '使用本机 Codex CLI 登录，模型推理会联网并使用账号额度。发送内容包括本次消息、当前车型及装配、工具目录、相关结果摘要和本会话最近两轮 Codex 问答。\n\n原始车模、完整日志和资料正文保留在本机。请勿在输入中粘贴密钥。可随时切回本地模型，/mcp 命令始终在本机运行。'});
       if(ok)select('codex')
    });
    $('openMcp').onclick=safely(openCatalog);
    $('filterTools').oninput=drawCatalog;
    $('toolCategory').onchange=drawCatalog;
    $('toolRefresh').onclick=safely(()=>fetchCatalog());
    paint()
 }
 async function fetchCatalog(){
    txt('toolCounts','正在读取项目 MCP…');
    rows=await read('/api/agent/tools');drawCatalog()
 }
 async function openCatalog(){
    if(!popup($('openMcp'),$('mcpMenu')))return;
    $('filterTools').value='';$('toolCategory').value='';
    $('filterTools').focus();if(rows)drawCatalog();else await fetchCatalog()
 }
 function hints(t){
    const car=vehicleOf(active),entry=jobs.find(j=>!end(j)&&j.stage!=='queued')||jobs[0];
    const rev=current||{};
    const x={vehicle_id:car.vehicle_id,run_id:speedUI.scene()?.ids.at(-1)||(isRun(active)?active:car.baseline_id),
          job_id:entry?.job_id,study_id:$('studyHistory')?.value||entry?.study_id,template_id:'rear_wing.v1',
          revision_id:rev.revision_id,design_id:rev.design_id,assembly_id:rev.assembly_id,expected_revision:rev.revision,
          comparison_id:comparison?.comparison_id,speeds_kmh:[90,108],parts:parts(),parameters:{},part_id:'rear_wing'};
    const data={};
    for(const f of t.fields){
       if(!f.required)continue;
       const v=x[f.key];
       data[f.key]=v??(f.type==='object'?{}:f.type.startsWith('[')?[]:f.type==='integer'||f.type==='number'?0:f.type==='boolean'?false:f.type.includes('|')?f.type.split('|')[0]:'')
    }
    if(['engineering_report','pressure_compare','view_compare_pressure'].includes(t.name)){
       const pair=speedUI.scene()?.ids;
       data.reference=pair?.length===2?pair[0]:ref;
       data.candidate=pair?.at(-1)||active
    }
    if(t.name==='configuration_apply')data.preview=true;
    if(t.name==='training_submit'||t.name==='training_plan'){delete data.plan_id;data.vehicles=[car.vehicle_id]}
    if(t.name==='assembly_transfer')data.parts=parts();
    if(t.name==='fleet_matrix')data.speeds_kmh=[90,108];
    if(t.name==='view_set_layout')data.tab='speeds';
    return data
 }
 function insert(t){
    const el=$('sentence'),args=hints(t);
    const cmd='/mcp '+t.name+(Object.keys(args).length?' '+JSON.stringify(args):'');
    if(el.value.trim()&&!el.value.trim().startsWith('/mcp')){
       closePopups();
       return edit('替换输入框中的草稿？',{confirm:true,note:cmd,label:'插入命令'}).then(ok=>{if(ok)fill()})
    }
    fill();
    function fill(){closePopups();el.value=cmd;sizeComposer();el.focus();el.setSelectionRange(cmd.length,cmd.length)}
 }
 function drawCatalog(){
    if(!rows)return;
    const word=$('filterTools').value.trim().toLowerCase(),filter=$('toolCategory').value,box=$('agentToolList');
    box.replaceChildren();
    const list=rows.items.filter(t=>(!filter||filter===t.access)&&(t.name+' '+t.description).toLowerCase().includes(word));
    txt('toolCounts',rows.available+' / '+rows.total+' 可在对话中调用');
    for(const t of list){
       const b=action('',()=>insert(t));b.dataset.access=t.access;
       b.disabled=['host','blocked'].includes(t.access);
       const label=add(node('span'),node('b',t.name),node('small',access[t.access]));
       b.append(label,node('span',t.description,'toolDesc'));
       if(t.fields.length)b.append(node('code',t.fields.map(f=>f.key+(f.required?'*':'')).join(' · ')));
       b.title=b.disabled?'由工作台界面管理':t.fields.map(f=>f.key+' · '+f.type).join('\n');
       box.append(b)
    }
    if(!list.length)box.append(node('p','没有匹配的工具。','minor'));
    box.scrollTop=0
 }
 function parts(){return Object.fromEntries(Object.entries(draft).filter(([k])=>!disabledParts.has(k)))}
 function options(message){
    const id=approval;approval='';
    if(!enabled)return {};
    const direct=message.startsWith('/mcp');
    if(!id&&(externalToken||provider!=='codex'&&!direct))return {};
    const ctx={vehicle_id:vehicleOf(active).vehicle_id,run_id:((engineeringUI.scene()||fleetUI.scene())?null:speedUI.scene()?.ids.at(-1))||(isRun(active)?active:''),reference:plannedReference.get(vehicleOf(active).vehicle_id)||ref,
          study_id:tab==='speeds'?$('studyHistory')?.value:'',parts:structuredClone(draft),disabled:[...disabledParts]};
    if(id)return {confirm_turn:id,agent_context:ctx};
    if(fleetUI.scene()||engineeringUI.scene()){
       ctx.inspected_run=speedUI.scene()?.ids.at(-1);
       if(speedUI.scene()?.ids.length===2)ctx.inspected_reference=speedUI.scene().ids[0]
    }
    return {provider:direct?'local':provider,agent_context:ctx}
 }
 function trace(turn,t){
    if(t.proposal){
       const card=node('div',null,'confirmMcp');
       const p=t.proposal;
       card.append(node('strong',p.tool),node('p',p.description),node('pre',JSON.stringify(p.arguments,null,2)));
       if(conversation.messages.at(-1)?.id===t.id&&!conversation.archived){
          const yes=action('确认执行',()=>{
             if(chatting||conversation.busy||conversation.messages.at(-1)?.id!==t.id)return;
             if($('sentence').value.trim())throw Error('请先保存或清空当前草稿，再确认操作。');
             approval=t.id;$('sentence').value='确认执行 '+p.tool;$('prompt').requestSubmit()
          },'confirm');
          const no=action('暂不执行',()=>{card.replaceChildren(node('span','未执行。可继续输入新要求。'))});
          card.append(add(node('div',null,'mcpActions'),no,yes))
       }else card.append(node('small',conversation.messages.some(x=>x.approved_turn===t.id)?'已确认，执行结果见后续消息':'已失效'))
       turn.append(card)
    }
    if(t.engineering_pair)turn.append(action('查看压力与报告 ›',()=>engineeringUI.select(t.engineering_pair),'sourceLink'));
    if(t.study_link)turn.append(action('查看车速曲线 ›',()=>speedUI.openStudy(t.study_link),'sourceLink'));
    if(t.job_link)turn.append(action('打开任务日志 ›',async()=>logs(await tool('job_get',{job_id:t.job_link})),'sourceLink'));
    if(t.download)turn.append(link('打开结果文件 ↗',t.download))
 }
 function pending(el,id,opts){
    progressFor=id;el.id='bridgeProgress';
    el.textContent=opts.provider==='codex'?'Codex 正在连接…':'已保存 · 正在处理…'
 }
 function events(stream){
    stream.addEventListener('turn.progress',e=>{
       const data=JSON.parse(e.data);
       if(data.turn_id===progressFor&&cid===data.id&&data.label&&$('bridgeProgress'))txt('bridgeProgress',data.label+'…')
    })
 }
 return {init,trace,options,events,pending}
})();
