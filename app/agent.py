"""Constrained Chinese design dialogue. Calls the same MCP server as desktop clients."""
from app.tools import *
from app import model
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import httpx,contextlib

ALIASES={k:t['aliases'] for k,t in TEMPLATES.items() if k!="custom_stl"}
FIELD={'span_mm':'翼展|展长','chord_mm':'弦长','height_mm':'安装高度|高度','offset_mm':'偏移','spacing_mm':'支架间距|支座间距',
       'geometric_angle_deg':'几何攻角|攻角|迎角|角度','length_mm':'长度','width_mm':'宽度','position_x_mm':'纵向位置|安装位置|位置x','entry_x_mm':'入口位置|入口x','exit_height_mm':'出口高度|出口离地',
       'angle_deg':'上扬角|坡度|角度|攻角|倾角','extension_mm':'外伸量|外伸','fins':'导流片数量|导流片','count':'每侧数量|数量'}
def parse(text,active=None,advice=None):
    t=text.strip().lower().replace('毫米','mm').replace('厘米','cm').replace('米','m')
    t=re.sub(r'(?<=\d)\s*度','°',re.sub(r'负(?=\d)','-',t))
    if not t or len(text)>1500:raise ValueError('请输入不超过 1500 字的改装要求')
    advice=advice or {};active=active or {}
    if re.search(r'停止计算|取消任务|取消计算|停止求解',t):return {'action':'cancel'}
    if re.search(r'进度|算完|状态|排队',t) and not re.search('加装|添加',t):return {'action':'status'}
    if re.search('撤销|恢复(?:到)?上|回退|回到上',t):
        if re.search('移除|去掉|拆掉|删除',t):raise ValueError('要恢复上一版，还是只移除指定零件？')
        return {'action':'undo'}
    if re.search('只看原车|回到原车|重置原车',t):return {'action':'base'}
    if re.search('尾翼|风刃|扩散',t) and re.search('哪种|哪些|参数范围|有什么|可以.*吗|如何|是什么',t):
        return {'action':'templates'}
    if re.search('前铲|前唇|尾唇|宽体|换车|侧裙|开孔|换轮胎|涡轮|双层|双片尾翼|两片尾翼|翼型|升降|联动',t):
        raise ValueError('当前模板支持固定单片尾翼、后扩散器和前风刃。请指定其中一项或多项。')
    if re.search('不要(?!计算|求解|算|跑|建网|端板)|不加|(?<!分)别加|不装|先不做|(?<!分)别装|不改',t):
        raise ValueError('请明确要保留、移除或添加的零件。当前方案未改动。')
    for speed in re.finditer(r'(\d+(?:\.\d+)?)\s*(km/h|kmh|kph|m/s|公里每小时|时速|码)',t):
        if float(speed[1])!=(30 if speed[2]=='m/s' else 108):raise ValueError('此处的快捷计算使用 108 km/h。请从「车速曲线」提交其他车速。')
    if re.search(r'偏航|侧风|逆风|地板高度|底盘高度|车身高度',t):raise ValueError('当前保留原车底盘与零偏航，车速在「车速曲线」中设置。')
    preview=bool(re.search('预览|暂时|别算|先不算|只看|不(?:用|要|再|必)?(?:计算|求解|算|跑|建网)|只建模|只装|试装|看下造型|看看样子|先看看|别跑|别求解',t))
    mesh=bool(re.search('建网|求解网格|生成网格|划分网格',t)) and not re.search('不(?:用|要|必)?建网',t)
    mode='mesh' if mesh else 'preview' if preview else 'solve'
    grouped=bool(re.search('三件|全套|三个都|套件组合',t))
    hits=sorted((m.start(),k) for k,expr in ALIASES.items() if (m:=re.search(expr,t)))
    keys=list(ALIASES) if grouped else [k for _,k in hits]
    edit=bool(re.search('换成|改成|调整|改为|调到|改到|变成|改一下|修改|改小|改大|增加到',t))
    if not keys and re.search('车底|底盘|测站|后轴附近',t):
        x=re.search(r'x\s*=?\s*([-+]?\d+\.?\d*)',t)
        return dict(action='station',x_m=float(x[1]) if x else 1.2 if '后' in t else -1.2 if '前' in t else 0.)
    if not keys and re.search('导出|下载',t):return dict(action='export')
    if not keys and re.search('攻角|翼展|支架|端板',t) and 'rear_wing' in active:keys=['rear_wing']
    if not keys and edit and len(active)==1:keys=list(active)
    if not keys and active and not edit and re.search('仅预览|只预览|求解网格|建网|生成网格|计算|求解|跑一下|算一下|执行',t) and '只看网格' not in t:
        return dict(action='resume',mode=mode)
    if not keys and re.search('网格|压力图|cp',t) and not edit:return dict(action='mode',mode='mesh' if '网格' in t else 'cp')
    if not keys and re.search('对比|比较|哪个|结果|下压力|风阻|升力|排名',t) and not edit and not re.search('加装|加个|增加|安装|装一',t):
        return dict(action='compare',previous='上' in t,rank=bool(re.search('哪个|所有|各版|排名|最好',t)))
    if not keys and advice.get('intent') in ['add','preview','update'] and len(advice.get('parts',[]))==1:
        k=advice['parts'][0]
        if re.search({'rear_wing':'车尾.*翼|尾部.*翼|后盖.*翼|车尾.*扰流板','rear_diffuser':'车尾.*扩散|后部.*扩散','front_canard':'车头.*小翼|保险杠.*小翼|车头.*导流翼'}[k],t):
            keys=[k]
    if not keys and advice.get('parts') and re.search('翼|鳍|风|导流|扰流|扩散|鸭嘴',t):
        raise ValueError('模型建议使用'+ '、'.join(TEMPLATES[k]['name'] for k in advice['parts'])+'。请用模板名称说明安装位置或数量。')
    if not keys:raise ValueError('可输入“加尾翼，翼展 1400 mm，攻角 6°”“查看车底”或“比较结果”。')
    if re.search(r'寸|英尺|inch|°\s*到|[0-9]\s*到\s*[0-9]|(?:加大|减小|增大|减少|增加)\s*\d+\s*°',t):raise ValueError('请给出单个公制尺寸或目标角度，避免单位或范围歧义')
    remove=bool(re.search('去掉|拆|移除|删除|取消尾翼',t))
    params={k:{} for k in keys}
    if len(keys)>1 and remove and re.search('加|装|改',t):raise ValueError('请分两次说明移除和增加的部件。')
    for idx,k in enumerate(keys):
        line=t
        if len(hits)>1 and len(keys)==len(hits):
            line=t[hits[idx][0] if idx else 0:hits[idx+1][0] if idx+1<len(hits) else None]
        if len(re.findall(r'[+-]?\d+\.?\d*\s*°',line))>1:raise ValueError('请指定唯一的目标角度。')
        fields=list(TEMPLATES[k]['fields'])+(['entry_x_mm','exit_height_mm'] if k=='rear_diffuser' else [])
        found=set()
        for name in fields:
            if name not in FIELD:continue
            matches=list(re.finditer('(?:'+FIELD[name]+r')\s*(?:调整|增加|调|改|设置|设)?\s*[为成至到是=:：]?\s*([+-]?\d+(?:\.\d+)?)\s*(mm|cm|m|°)?',line))
            if not matches:continue
            if len(matches)>1:raise ValueError('同一参数有多个取值，请保留一个。')
            pos=matches[0];found.add(pos.start(1));n=float(pos[1]);unit=pos[2]
            if name.endswith('_mm'):
                if unit=='°' or (not unit and 0<abs(n)<3):raise ValueError('请标注尺寸单位 mm、cm 或 m')
                n*=dict(mm=1,cm=10,m=1000).get(unit,1)
            elif unit and (unit!='°' or name in ('fins','count')):raise ValueError('角度或数量单位错误')
            params[k][name]=n
        if k=='rear_wing':
            lengths=[x for x in re.finditer(r'([+-]?\d+\.?\d*)\s*(mm|cm|m)(?!/)',line) if x.start() not in found]
            if len(lengths)==1 and 'span_mm' not in params[k]:
                pos=lengths[0]
                params[k]['span_mm']=float(pos[1])*dict(mm=1,cm=10,m=1000)[pos[2]]
                found.add(pos.start())
            if '端板' in line:
                params[k]['endplates']=not bool(re.search('无端板|去掉端板|移除端板|关闭端板|不要端板',line));remove=False
        if k=='front_canard':
            if '左侧' in line or '左边' in line:params[k]['side']='left'
            if '右侧' in line or '右边' in line:params[k]['side']='right'
            if '一对' in line or '左右' in line or '两侧' in line:params[k]['side']='both'
            if re.search('每侧两片|每侧2片|各两片|各2片',line):params[k]['count']=2
        angle='geometric_angle_deg' if k=='rear_wing' else 'angle_deg'
        deg=re.search(r'([+-]?\d+\.?\d*)\s*°',line)
        if deg:
            found.add(deg.start())
            if angle not in params[k]:params[k][angle]=float(deg[1])
        for x in re.finditer(r'([+-]?\d+\.?\d*)\s*(mm|cm|m|°)(?!/)',line):
            if x.start() not in found:raise ValueError('请明确 '+x[0]+' 对应的零件参数。')
        if any(v in line for v in ['出口高度','入口位置']) and not any(v in params[k] for v in ('entry_x_mm','exit_height_mm')):raise ValueError('请明确扩散器入口 X 或出口离地高度。')
        normalize({k:param_patch(k,params[k],active.get(k))})
    if edit and not remove and not any(params.values()):raise ValueError('请明确要改的参数和数值，例如“把攻角改到 8°”')
    if advice.get('intent')=='preview' and re.search('看看|试试|看下|造型',t) and not mesh:mode='preview'
    action='remove' if remove else 'update' if edit else 'add'
    return dict(action=action,parts=params,mode=mode,separate=bool(re.search('分别|逐件|各自|单独装',t)),
        fresh=bool(re.search('原车上|从原车|另开|原车加|基于原车',t)),previous=bool(re.search('与上一|和上一|比上一',t)))

@contextlib.asynccontextmanager
async def client():
    headers={'Authorization':'Bearer '+(DATA/'mcp.token').read_text().strip()}
    async with httpx.AsyncClient(headers=headers,trust_env=False,timeout=180) as http:
        async with streamable_http_client(HOST+'/mcp',http_client=http) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                yield session
@op('创建独立对话，默认基于 2011 Cayman S')
def conversation_start(run_id:str=BASE,revision_id:str='',folder_id:str='',vehicle_id:str='')->dict:
    if PG and (res.imported(run_id) or vehicle_id and vehicle_id!='cayman-987-2' or revision_id and get('revision',revision_id).get('vehicle_id')):
        revision=get('revision',revision_id) if revision_id else {}
        vid=vehicle_id or revision.get('vehicle_id') or res.summary(run_id).get('vehicle_id')
        car=next((x for x in vehicles.vehicle_list()['items'] if x['vehicle_id']==vid),None)
        if not car or revision and revision.get('vehicle_id')!=vid:raise ValueError('车型与装配不符')
        if run_id==BASE:run_id=car['baseline_id']
        run=next((r for r in car['runs'] if r['run_id']==run_id),None)
        if run_id and not run:raise ValueError('车型与算例不符')
        if run and run['assembly_id'] and not revision_id:
            revision_id=next((j['revision_id'] for j in all_of('job') if j.get('run_id')==run_id and j.get('revision_id')),'')
        cid=uid('chat')
        return put('conversation',cid,dict(conversation_id=cid,folder_id=folder_id,baseline=revision.get('baseline') or (run or {}).get('baseline_id') or car['baseline_id'],run_id=run_id,
                    vehicle_id=vid,active_revision_id=revision_id,history=[],jobs=[],messages=[]))
    res.summary(run_id)
    if not revision_id and run_id!=BASE and not res.imported(run_id):
        link_case(run_id)
        revision_id=get('import',run_id)['revision_id']
    if revision_id:get('revision',revision_id)
    cid=uid('chat')
    return put('conversation',cid,dict(conversation_id=cid,folder_id=folder_id,baseline=run_id if res.imported(run_id) else BASE,run_id=run_id,active_revision_id=revision_id,history=[],jobs=[],messages=[]))
@op('读取对话记录与任务结果')
def conversation_get(conversation_id:str)->dict:
    d=get('conversation',conversation_id)
    d['job_states']=[get('job',jid) for jid in d['jobs']]
    return d
@op('把中文改装要求转为可检查的计划，不启动建模或计算')
def plan_preview(text:str,revision_id:str='')->dict:
    d=get('revision',revision_id)['active'] if revision_id else {}
    advice,engine=model.proposal(text)
    return dict(plan=parse(text,d,advice),engine=engine)
def resolve_run(rid):
    if not rid:return None
    asm=get('revision',rid)['assembly_id']
    return next((r['run_id'] for r in case_list()['items'] if r['assembly_id']==asm and r.get('profile_id')!='road-speed-v1'),None)
async def execute(c,plan,call,turn,view_id):
    base=c.get("baseline") or BASE
    action=plan['action'];rid=c['active_revision_id'];tag=resolve_run(rid) if rid else c['run_id']
    prev=next((tid for old in reversed(c['history']) if (tid:=resolve_run(old))),base)
    if action in ('undo','base'):
        c.pop('comparison_id',None);c.pop('export_url',None);c.pop('preview_only',None)
    if action=='templates':
        templates=await call('template_list')
        return '模板尺寸用 mm，角度用 °。'+''.join('\n'+t['name']+'　'+ '、'.join((FIELD.get(f,f).split('|')[0]+' '+str(b[1])+'–'+str(b[2])) for f,b in t['fields'].items() if type(b[0]) in (float,int)) for t in templates.values())
    if action=='status':
        if not c['jobs']:return '本次对话暂无任务。'
        return '，'.join([j['job_id']+' '+j['stage']+' '+str(j['step'])+'/1000' for j in [await call('job_get',job_id=jid) for jid in c['jobs'][-3:]]])
    if action=='cancel':
        pending=[jid for jid in c['jobs'] if get('job',jid)['stage'] not in END]
        if len(pending)!=1:return '请在任务面板选择要取消的运行中任务。'
        await call('job_cancel',job_id=pending[0]);return '已提交取消请求。'
    if action=='undo':
        if not c['history']:return '暂无上一版，当前是原始方案。'
        c['active_revision_id']=c['history'].pop()
        if not c['active_revision_id']:c['run_id']=base
        return '已恢复上一版本，原修订仍保留。'
    if action=='base':
        if rid:c['history'].append(rid)
        c.update(active_revision_id='',run_id=base);return '已切回原车 A。'
    if action=='station':
        if not tag or c.get('preview_only'): return '这个版本还没有速度场。'
        st=await call('station_get',x_m=plan['x_m'],run_id=tag)
        if not st.get('available',True):return '该窗口受改装件影响，无法比较。'
        if view_id:await call('view_set_station',x_m=st['x_m'],view_id=view_id)
        return f"X = {st['x_m']:+.1f} m 测站的平均流速为 {st['mean_speed_mps']:.2f} m/s，中央窗口局部流量为 {st['partial_Q_m3s']:.3f} m³/s。"
    if action=='mode':
        await call('view_set_mode',mode=plan['mode'],view_id=view_id)
        return '已切换图层。'
    if action=='compare' and plan.get('rank'):
        items=[r for r in (await call('case_list',vehicle_id=c.get('vehicle_id') or 'cayman-987-2'))['items'] if r.get('profile_id')!='road-speed-v1']
        if len(items)<2:return '暂无已求解的改装方案。'
        rows=[]
        for r in items:
            v=(await call('result_get',run_id=r['run_id']))['values']
            rows.append((v['down_N'],r['name']+' / '+r['run_id'],v['drag_N']))
        return '仅按已完成的整车下压力从高到低排列，负值为减载。'+'\n'+'\n'.join(f'{name}　{force:+.2f} N，阻力 {drag:.2f} N' for force,name,drag in sorted(rows,reverse=True))+'\n尚未验证，不能据此认定实车最优。'
    if action in ('compare','export'):
        if not tag or tag==base or c.get('preview_only'):return '当前没有已求解的改装版，输入“开始计算”后再比较。'
        cmp=await call('comparison_create',candidate=tag,reference=prev if plan.get('previous') else base)
        c['comparison_id']=cmp['comparison_id']
        if action=='export':
            c['export_url']=(await call('report_export',comparison_id=c['comparison_id']))['url']
        return cmp['explanation']
    if action=='resume':
        if not rid:raise ValueError('没有可计算的版本。')
        designs=[await call('design_get',revision_id=rid)]
    else:
        independent=plan['separate'];from_a=independent or plan['fresh']
        groups=[{k:v} for k,v in plan['parts'].items()] if independent else [plan['parts']]
        designs=[]
        for i,group in enumerate(groups):
            d=await call('design_create',name=' + '.join(TEMPLATES[k]['name'] for k in group),
                parent_revision_id='' if from_a else rid,from_run=base if from_a else c['run_id'],idempotency_key=turn+f'-design{i}')
            for k,v in group.items():
                args=dict(design_id=d['design_id'],expected_revision=d['revision'],idempotency_key=turn+f'-part{i}-'+k)
                if action=='remove':d=await call('part_remove',part_id=k,**args)
                elif k in d['parts']:
                    d=await call('part_update',part_id=k,parameters=v,**args)
                    if k in d['disabled'] and action=='add':
                        d=await call('part_set_enabled',design_id=d['design_id'],expected_revision=d['revision'],part_id=k,
                                     enabled=True,idempotency_key=turn+f'-enable{i}-'+k)
                else:d=await call('part_add',template_id=k+'.v1',parameters=v,**args)
            designs.append(d)
    answers=[];c['preview_only']=False;c['parameters']=[];c.pop('export_url',None);c.pop('comparison_id',None)
    for i,d in enumerate(designs):
        ref=((prev if action=='resume' else tag) or base) if plan.get('previous') else base
        supplied=plan.get('parts',{})
        inherit=get('revision',rid)['active'] if rid and (action=='resume' or not from_a) else {}
        c['parameters'].append({k:{key:{'value':val,'source':'输入' if key in supplied.get(k,{}) else '推导' if k=='rear_diffuser' and ((key=='length_mm' and 'entry_x_mm' in supplied.get(k,{})) or (key=='angle_deg' and 'exit_height_mm' in supplied.get(k,{}))) else '继承' if k in inherit else '预设'}
            for key,val in {**{key:field[0] for key,field in TEMPLATES[k]['fields'].items()},**params}.items()} for k,params in d['active'].items()})
        if action!='resume':c['history'].append(rid)
        c['active_revision_id']=d['revision_id']
        if not d['active']:
            c.update(active_revision_id='',run_id=base)
            answers.append('已移除全部改装件，复用原车 A。');continue
        names=' + '.join(TEMPLATES[k]['name'] for k in d['active'])
        mode=plan.get('mode','solve')
        c['preview_only']=mode!='solve'
        asm=await call('assembly_preview' if mode=='preview' else 'assembly_check',revision_id=d['revision_id'])
        if mode=='preview':
            answers.append(names+' 装配已生成，仅展示几何网格，尚未求解。');continue
        job=await call('run_submit',assembly_id=asm['assembly_id'],revision_id=d['revision_id'],mode=mode,compare_to=ref,idempotency_key=turn+f'-run{i}')
        if job['job_id'] not in c['jobs']:c['jobs'].append(job['job_id'])
        if job['stage']=='completed':
            cmp=await call('comparison_create',candidate=job['run_id'],reference=ref)
            c['comparison_id']=cmp['comparison_id']
            answers.append(names+' · 复用相同装配和工况的真实结果。'+cmp['explanation'])
        else:answers.append(names+' · 已提交'+('建网检查' if mode=='mesh' else '整车试算')+'，任务 '+job['job_id']+'。')
    return '\n'.join(answers)
if PG:
    from app import history,retrieval,vehicles,fit_jobs
pending_tasks=set()
@op('对话式改装与只读问答。wait=false 可在消息保存后立即返回')
async def conversation_send(conversation_id:str,text:str,view_id:str='',request_id:str='',expected_version:int|None=None,wait:bool=True,external_token:str='',provider:Literal['local','codex']='local',
                            agent_context:dict|None=None,confirm_turn:str='')->dict:
    if not 1<=len(text.strip())<=1500:raise ValueError('输入为空或过长')
    bridge=bool(confirm_turn or provider=='codex' or text.strip().startswith('/mcp'))
    if bridge and not PG:raise ValueError('此功能需要 V2 工作台')
    if bridge and external_token:raise ValueError('不能同时使用两个外部模型通道')
    if request_id and not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',request_id):raise ValueError('Invalid request ID')
    turn=request_id or uid('turn')
    record={'id':turn,'text':text,'calls':[],'time':now()}
    if bridge:
        record['provider']='codex' if provider=='codex' and not confirm_turn and not text.strip().startswith('/mcp') else 'mcp'
        record['request_scope']=digest([record['provider'],confirm_turn,agent_context or {}])
    if PG:
        with sql(True) as db:
            if stopping(db):raise ValueError('SERVICE_STOPPING')
            state=history.begin(db,conversation_id,record,expected_version)
            c=history.detail(db,conversation_id,40 if not state else None)
            if state:
                msg=next(m for m in c['messages'] if m['id']==turn)
                return dict(turn=msg,conversation=c,state=state,turn_id=turn,conversation_id=conversation_id,version=c['version'])
    else:
        c=get('conversation',conversation_id)
        for msg in c['messages']:
            if msg['id']==turn:
                if msg['text']!=text:raise ValueError('IDEMPOTENCY_CONFLICT')
                return {'turn':msg,'conversation':c}
    async def generate(c):
        if PG:
            with sql(True) as db:
                db.execute("update turn set state='running' where id=%s and state='accepted'",(conversation_id+'.'+turn,))
                event('turn.progress',conversation_id,{'id':conversation_id,'turn_id':turn},db)
        try:
            if bridge:
                from app.chat_tools import handle
                async with client() as session:
                    await handle(session,c,record,view_id,provider,agent_context,confirm_turn)
                record['revision_id']=c['active_revision_id']
                with sql(True) as db:return {'turn':record,'conversation':history.finish(db,c,record)}
            if PG:
                from app.retrieval import answer
                answered=await vehicles.pending_answer(c,record,client) if not c.get('run_id') and c.get('vehicle_id') else False
                if not answered:answered=await asyncio.to_thread(answer,c,record,external_token)
                if answered:
                    record['revision_id']=c['active_revision_id']
                    with sql(True) as db:return {'turn':record,'conversation':history.finish(db,c,record)}
            if PG:
                vehicles.select_for_edit(c,text)
                if c.get('vehicle_id') and c['vehicle_id']!=vehicles.STOCK and re.search('出口高度|出口离地|入口位置|入口[xX]|纵向位置|安装位置|位置[xX]',text):
                    raise ValueError('该车型自动匹配安装点。扩散器请设置长度和角度，前风刃偏移可在装配面板调整。')
            current=c['active_revision_id']
            active=get('revision',current)['active'] if current else res.summary(c['run_id']).get('variant',{}).get('parameters',{})
            previous=c.pop('clarification',None)
            requested=text
            if previous and text.strip() in ('第一种','第一项','1','移除','只移除','第二种','第二项','2','撤销','恢复上一版'):
                requested=previous['remove'] if text.strip() in ('第一种','第一项','1','移除','只移除') else '撤销'
            hint,engine=await asyncio.to_thread(model.proposal,requested)
            record['engine']=engine
            record['model_intent']=hint.get('intent')
            if re.search('移除|去掉|拆掉|删除',requested) and re.search('撤销|恢复(?:到)?上|回退|回到上',requested):
                targets=[k for k,pat in ALIASES.items() if re.search(pat,requested)]
                if targets:
                    names=lambda keys:'、'.join(TEMPLATES[k]['name'] for k in keys) or '原车'
                    last=c['history'][-1] if c['history'] else ''
                    old=get('revision',last)['active'] if last else {}
                    c['clarification']={'remove':'移除'+names(targets)}
                    raise ValueError('请回复 1 或 2。\n1　只移除'+names(targets)+'，保留'+names([k for k in active if k not in targets])+'。\n2　撤销上一步，恢复'+names(old)+'。')
            plan=parse(requested,active,hint);record['plan']=plan
            async with client() as session:
                async def call(name,/,**kwargs):
                    if name.startswith('conversation_'):raise ValueError('Recursive tool')
                    t=now()
                    response=await session.call_tool(name,kwargs)
                    trace=dict(tool=name,parameters={k:v for k,v in kwargs.items() if k not in ('idempotency_key','view_id')},seconds=round(now()-t,2),ok=not response.isError)
                    record['calls'].append(trace)
                    if response.isError:raise ValueError(response.content[0].text[:320])
                    result=response.structuredContent
                    if result is None:result=json.loads(response.content[0].text)
                    trace['result']={k:result[k] for k in ('design_id','revision_id','assembly_id','job_id','stage','comparison_id','run_id','cached','status') if k in result}
                    return result
                snapshot=copy.deepcopy(c)
                try:
                    record['reply']=await execute(c,plan,call,conversation_id+'-'+turn,view_id)
                    record['parameters']=c.pop('parameters',[])
                except BaseException:
                    if c['jobs']==snapshot['jobs']:c=snapshot
                    raise
        except Exception as exc:
            while isinstance(exc,BaseExceptionGroup):exc=exc.exceptions[0]
            record.update(reply=str(exc)[:380],error=True)
        record['revision_id']=c['active_revision_id']
        if PG:
            with sql(True) as db:return {'turn':record,'conversation':history.finish(db,c,record)}
        c['messages'].append(record)
        put('conversation',conversation_id,c)
        return {'turn':record,'conversation':c}
    if wait or not PG:return await generate(c)
    task=asyncio.create_task(generate(c))
    pending_tasks.add(task)
    task.add_done_callback(pending_tasks.discard)
    return dict(state='accepted',conversation_id=conversation_id,turn_id=turn,version=c['version'])
