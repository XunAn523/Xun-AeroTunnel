"""Canonical workbench commands, shared by HTTP and MCP."""
from app.store import *
from app.worker import tail
import base64,inspect,asyncio,functools,math,struct
from typing import Literal
from pydantic import validate_call,ConfigDict
from starlette.concurrency import run_in_threadpool
from typing import Any
OPS={}
def op(desc):
    def register(fn):
        fn.__annotations__['return']=dict[str,Any]
        name=fn.__name__
        valid=validate_call(config=ConfigDict(extra='forbid',allow_inf_nan=False))(fn)
        @functools.wraps(fn)
        async def call(**args):
            started=time.monotonic();audit=True
            try:
                out=await valid(**args) if inspect.iscoroutinefunction(fn) else await run_in_threadpool(valid,**args)
                return out
            except Exception as exc:
                if type(exc).__module__.startswith(('psycopg','botocore')):
                    audit=False
                    raise ValueError('存储服务暂不可用，未确认保存，请稍后刷新') from exc
                await run_in_threadpool(event,'error',name,{'error':str(exc)[:350]});raise
            finally:
                safe={k:(v.model_dump() if hasattr(v,'model_dump') else v) for k,v in args.items() if k not in ('token','api_key','image','external_token','agent_context','text','query','title','name')}
                if audit:await run_in_threadpool(event,'call',name,{'params':safe,'seconds':round(time.monotonic()-started,3)})
        call.__doc__=desc
        OPS[name]=call
        return fn
    return register
Project=str
Kind=str
Mode=Literal['solve','mesh']
@op('查看工作台默认项目、支持的车型和工具')
def project_get()->dict:
    project=dict(project_id='cayman-987-2',vehicle='2011 Cayman S 987.2',baseline_id=BASE,tools=list(OPS),profile=PROFILE)
    if PG:
        from app.vehicles import vehicle_list
        project['vehicles']=[{k:v[k] for k in ('vehicle_id','name','baseline_id','templates')} for v in vehicle_list()['items']]
    return project
@op('读取原车 A 的真实基线')
def baseline_get(vehicle_id:str='cayman-987-2')->dict:
    if not PG or vehicle_id=='cayman-987-2':return res.summary(BASE)
    from app.vehicles import vehicle_list
    v=next((v for v in vehicle_list()['items'] if v['vehicle_id']==vehicle_id),None)
    if not v or not v['baseline_id']:raise ValueError('该车型尚无核验结果')
    return res.summary(v['baseline_id'])
@op('列出可比较的已完成算例')
def case_list(vehicle_id:str='')->dict:
    if PG:
        from app.fleet import directory
        return {'items':directory([vehicle_id] if vehicle_id else None)}
    return {'items':res.runs()}
@op('复核文件、归档、工况及基线一致性')
def case_verify(run_id:str=BASE)->dict:
    if PG:
        from app.publication import require_evidence
        require_evidence([run_id])
    data=res.verify(run_id,True)
    if not res.imported(run_id) and data['profile']!=res.verify(BASE)['profile']:raise ValueError('INCOMPARABLE_RUNS')
    return data
@op('冻结工况、网格、坐标与参考面积')
def profile_get(vehicle_id:str='cayman-987-2')->dict:
    p=dict(profile_id=PROFILE,solver='OpenFOAM v2412 / steady SST',heading='+X',up='+Z',speed_mps=30,yaw_deg=0,
            rolling_road=True,rotating_wheels=True,area_m2=1.992355,wheelbase_m=2.415,ranks=12,iterations=1000,window=[901,1000],quality='pilot')
    if PG and vehicle_id!='cayman-987-2':
        from app.vehicles import lookup
        g=lookup(vehicle_id)['geometry']
        p.update(area_m2=g['area_m2'],wheelbase_m=g['wheelbase_m'],profile_id='road-108-v1')
    return p
@op('列出参数模板。数值范围按默认值、下限、上限排列')
def template_list()->dict:return TEMPLATES
@op('查看零件模板及默认参数')
def template_get(template_id:str,vehicle_id:str='cayman-987-2')->dict:
    k=template_id.removesuffix('.v1')
    if k not in TEMPLATES:raise ValueError('UNKNOWN_TEMPLATE')
    if vehicle_id!='cayman-987-2':
        if not PG:raise ValueError('请启动多车型工作台')
        from app.vehicles import lookup
        lookup(vehicle_id)
        note={'custom_stl':'需要自定义件库的 artifact_id 和 sha256。按指定的安装面重新定位支架。','rear_wing':'后缘按车长回退，沿车身向前搜索左右安装面。高度相对中心车尾面。','rear_diffuser':'根据底板射线确定入口高度，以 length_mm 和 angle_deg 控制坡面。','front_canard':'按车长的 7.8% 从车头向后定位。position_x_mm 为兼容原模板的值，实际偏移等于该值加 1891 mm。'}[k]
        return dict(**TEMPLATES[k],vehicle_id=vehicle_id,fit=note,derived_inputs={},
                    defaults={n:v[0] for n,v in TEMPLATES[k]['fields'].items()},template_id=k+'.v1')
    return dict(**TEMPLATES[k],defaults={n:v[0] for n,v in TEMPLATES[k]['fields'].items()},template_id=k+'.v1',
        derived_inputs={'entry_x_mm':'2060 − length_mm','exit_height_mm':'200 + length_mm × tan(angle_deg)'} if k=='rear_diffuser' else {})
@op('从原车、修订或已完成算例派生独立设计')
def design_create(name:str='改装方案',parent_revision_id:str='',from_run:str=BASE,project_id:Project='',idempotency_key:str='')->dict:
    if project_id and PG:
        if from_run==BASE and project_id!='cayman-987-2':from_run=baseline_get(project_id)['case']
        if res.summary(from_run).get('vehicle_id','cayman-987-2')!=project_id:raise ValueError('车型与算例不符')
        if parent_revision_id and get('revision',parent_revision_id).get('vehicle_id','cayman-987-2')!=project_id:raise ValueError('车型与版本不符')
    if res.imported(from_run) and parent_revision_id and get('revision',parent_revision_id).get('vehicle_id')!=res.summary(from_run)['vehicle_id']:raise ValueError('车型不匹配')
    def create(c):
        if parent_revision_id:
            d=get('revision',parent_revision_id,c)
            return revision(c,name,d['parts'],parent_revision_id,d['disabled'])
        return revision(c,name,res.summary(from_run).get('variant',{}).get('parameters',{}),from_run)
    return once(idempotency_key,['create',name,parent_revision_id,from_run],create)
@op('获取当前方案或指定修订')
def design_get(design_id:str='',revision_id:str='')->dict:
    return get('revision',revision_id) if revision_id else get('design',design_id)
@op('列出方案或指定方案的完整修订历史')
def design_list(design_id:str='')->dict:
    return {'items':[x for x in all_of('revision' if design_id else 'design') if not design_id or x['design_id']==design_id]}
@op('将旧修订恢复为新的当前修订，原记录保留')
def design_restore(design_id:str,expected_revision:int,revision_id:str,idempotency_key:str='')->dict:
    def apply(c):
        d=get('design',design_id,c);old=get('revision',revision_id,c)
        if d['revision']!=expected_revision or old['design_id']!=design_id:raise ValueError('STALE_REVISION')
        return revision(c,d['name'],old['parts'],revision_id,old['disabled'],d)
    return once(idempotency_key,['restore',design_id,expected_revision,revision_id],apply)
@op('创建独立实例。支持 rear_wing、rear_diffuser、front_canard、custom_stl。重复实例可用 front_canard__b.v1 等，后缀限小写字母和数字')
def part_add(design_id:str,expected_revision:int,template_id:str,parameters:dict|None=None,mount_id:str='',idempotency_key:str='',project_id:Project='')->dict:
    if project_id and get('design',design_id).get('vehicle_id','cayman-987-2')!=project_id:raise ValueError('车型与版本不符')
    k=template_id.removesuffix('.v1')
    if template_key(k) not in TEMPLATES or (mount_id and mount_id!=TEMPLATES[k]['mount']):raise ValueError('INVALID_MOUNT')
    return change('add',design_id,expected_revision,k,parameters if parameters is not None else {},key=idempotency_key)
@op('仅更新选中的参数，单位 mm 和度')
def part_update(design_id:str,expected_revision:int,part_id:Kind,parameters:dict,idempotency_key:str='')->dict:
    return change('update',design_id,expected_revision,part_id,parameters,key=idempotency_key)
@op('从新版本移除选定零件')
def part_remove(design_id:str,expected_revision:int,part_id:Kind,idempotency_key:str='')->dict:
    return change('remove',design_id,expected_revision,part_id,{},key=idempotency_key)
@op('切换零件是否参与装配')
def part_set_enabled(design_id:str,expected_revision:int,part_id:Kind,enabled:bool,idempotency_key:str='')->dict:
    return change('toggle',design_id,expected_revision,part_id,{},enabled,key=idempotency_key)
@op('生成版本化 STL 与组件，返回网格预览引用')
def assembly_preview(revision_id:str)->dict:
    d=prepare(revision_id)
    return {**d,'preview':'/assembly/'+d['assembly_id']+'/body.stl'}
@op('实体布尔组合、封闭性检查。求解壁面将在建网后另行检查')
def assembly_check(revision_id:str)->dict:return prepare(revision_id)
@op('导出实际装配或单个零件 STL')
def geometry_export(assembly_id:str,part_id:str='body')->dict:
    a=get('assembly',assembly_id)
    if part_id not in ['body','fl','fr','rl','rr',*a['parts']]:raise ValueError('UNKNOWN_PART')
    file=part_id+'.stl'
    return {'url':'/assembly/'+assembly_id+'/'+file,'sha256':sha(ASSEMBLIES/assembly_id/file),'units':'m'}
@op('提交异步作业，mesh 仅建网，solve 从装配到 1000 步比较。默认复用已验证结果')
def run_submit(assembly_id:str,revision_id:str='',baseline_id:str='',profile_id:str='',
          mode:Mode='solve',compare_to:str='',idempotency_key:str='',force_recompute:bool=False)->dict:
    a=get('assembly',assembly_id)
    base=a.get('baseline',BASE)
    if baseline_id and baseline_id!=base:raise ValueError('基线不匹配')
    if profile_id and profile_id!=('road-108-v1' if a.get('vehicle_id') else PROFILE):raise ValueError('工况不匹配')
    return queue(assembly_id,revision_id,mode,compare_to or base,idempotency_key,force_recompute)
@op('读取作业、真实阶段和迭代步数')
def job_get(job_id:str)->dict:return get('job',job_id)
@op('列出排队中、活动和历史任务')
def job_list()->dict:
    jobs=all_of('job')
    if PG:
        with sql() as c:
            for payload,stage,step,name in c.execute("""select j.payload,j.stage,j.step,v.name from job j join vehicle v on v.id=j.vehicle_id
                where j.state='running' and not exists(select 1 from record r where r.kind='job' and r.id=j.id)"""):
                jobs.insert(0,dict(payload,stage=stage,step=step,name=name,mode='solve'))
        dependencies={d['job_id']:d for d in all_of('pending_fit')}
        for j in jobs:
            if j['job_id'] in dependencies:j['followup']=dependencies[j['job_id']]
    return {'items':jobs}
@op('按游标读取任务日志。cursor=-1 从末尾读取')
def job_log(job_id:str,cursor:int=-1,stage:str='')->dict:
    from app.progress import logs
    return logs(job_get(job_id),stage,cursor)
@op('修改本机后续风洞批次的并行网格、MPI、AmgX 异步与任务重叠策略。不会重启求解或创建任务')
def compute_tune(parallel_mesh:bool,mpi:Literal['auto','baseline','tuned','8','16','20','24'],cuda:Literal['auto','sync','async'],overlap:bool)->dict:
    from app.accel import update
    return update(parallel_mesh,mpi,cuda,overlap)

@op('读取硬件负载、排队原因、各并行通道与本车型智能调度建议')
def compute_get(vehicle_id:str='')->dict:
    from app.schedule import monitor
    return monitor(vehicle_id)

@op('读取已核验风洞训练集版本、质量分层、车型计数和本机下载地址')
def dataset_get()->dict:
    if not PG:raise ValueError('需要本机 V2 服务')
    from app.dataset import status
    return status()

if PG:
    @op('读取已发布算例第 1000 步原始场，分区积分下压力、阻力代价、空力效率、前后轴贡献与平衡变化、尾流低速面积与逆向壁面剪切。reference 可选同车型同工况算例。只做后处理')
    def region_report(run_id:str,reference:str='')->dict:
        from app.regions import report
        return report(run_id,reference)

    @op('只读核验已发布算例的整车阻力系数 Cd、阻力面积 CdA、压力和黏性分量、动压与窗口质量。reference 可选同工况参照 run_id')
    def drag_report(run_id:str,reference:str='')->dict:
        from app.drag import report
        return report(run_id,reference)

    @op('按历史 run_id 和前后整轴刚度 N/mm 只读回放静态挠度，不求解新流场')
    def suspension_replay(run_id:str,front_rate:float,rear_rate:float)->dict:
        from app.ride import replay
        return replay(run_id,front_rate,rear_rate)

    @op('列出当前车型可比较的历史装配、独立证据及联合批次')
    def performance_options(vehicle_id:str)->dict:
        from app.performance import options
        return options(vehicle_id)

    @op('只读性能曲线。parts 为被动件字典，device 为空走常规风洞，或传含 state 的风道参数。ref_state=stock 与原车对比，off 与同装配停机对比。区分实算和估算')
    def performance_curve(vehicle_id:str,speeds_kmh:list[float],parts:dict,disabled:list[str]|None=None,
                          reference:str='',device:dict|None=None,ref_state:str='stock',estimate:bool=True,proof_id:str='',conditions:dict|None=None)->dict:
        from app.performance import curve
        return curve(vehicle_id,speeds_kmh,parts,disabled,reference,device,ref_state,estimate,proof_id,conditions)

    @op('统一多车速 CFD 预检，返回 plan_id 和新算、缓存及共享任务数。姿态 CPU 工况传 conditions.candidate 和可选 reference。height_mm 车高变化、pitch_deg 抬头正、yaw_deg 或 crosswind_ms、mode=fixed/table/elastic。front_mm/rear_mm 正为压缩，table 为 speed_kmh/front_mm/rear_mm 数组，弹性用 front_rate/rear_rate 整轴 N/mm。风道 0–200，普通 20–240 km/h')
    def performance_plan(vehicle_id:str,speeds_kmh:list[float],parts:dict,disabled:list[str]|None=None,reference:str='',
                         device:dict|None=None,ref_state:str='stock',backend:str='cpu',conditions:dict|None=None)->dict:
        from app.performance import plan
        return plan(vehicle_id,speeds_kmh,parts,disabled,reference,device,ref_state,backend,conditions=conditions)

    @op('用户确认后仅提交列出的 CFD 车速，plan_id 来自 performance_plan。联合工况与训练集隔离')
    def performance_submit(vehicle_id:str,speeds_kmh:list[float],parts:dict,disabled:list[str]|None=None,reference:str='',
                           device:dict|None=None,ref_state:str='stock',backend:str='cpu',plan_id:str='',idempotency_key:str='',conditions:dict|None=None)->dict:
        from app.performance import plan
        return plan(vehicle_id,speeds_kmh,parts,disabled,reference,device,ref_state,backend,True,idempotency_key,plan_id,conditions)

    @op('按联合试验 batch_id 查询多速度工况、任务 ID 和实时进度')
    def performance_batch(batch_id:str)->dict:
        from app.performance import batch_detail
        return batch_detail(batch_id)

    @op('只读逐项收敛回放。指定正式算例，读取末50/100/200步载荷、漂移与力矩')
    def diagnostics_replay(run_id:str)->dict:
        from app.convergence import replay
        return replay(run_id)

    @op('检查风道与抽吸装置。params 支持 parts 被动件、 position_pct、length_mm、width_mm、gap_mm、fan_pa、jet_pa、speed_kmh、efficiency、resolution、exhaust（both/left/right）、curtains（all/lateral/ends/front/rear）、state。只预览')
    def device_preflight(vehicle_id:str,params:dict|None=None)->dict:
        from app.device import preflight
        return preflight(vehicle_id,params or {})

    @op('只读风机试验预检、历史 A–E 工况、可比差值、缺失工况。不会提交任务')
    def study_budget(vehicle_id:str,params:dict|None=None)->dict:
        from app.device import budget
        return budget(vehicle_id,params or {})

    @op('确认后提交单次独立主动气动试验。params.state 为 stock 原车、off 停机、extract 抽吸、curtain 气幕、both 联动。可带 parts 被动件，禁止自动批量提交')
    def device_submit(vehicle_id:str,params:dict,expected_group:str='',idempotency_key:str='')->dict:
        from app.device import submit
        return submit(vehicle_id,params,idempotency_key,expected_group)

    @op('读取主动风道试验进度、每台风机流量与反力、能耗及同条件对照')
    def device_result(job_id:str)->dict:
        from app.device import result
        return result(job_id)

    @op('只读工程复盘。selection 可传 vehicle_ids、schemes、speeds_kmh、references、pins。mode 为 stock、fixed 或 previous。example=true 选原车、尾翼和尾翼加风刃')
    def study_review(selection:dict|None=None)->dict:
        from app.projects import review
        return review(selection or {})

    @op('保存工程项目快照。新项目不传 project_id，更新需要 expected_version。绝不补算')
    def project_snapshot_save(name:str,selection:dict,notes:str='',project_id:str='',expected_version:int=0,idempotency_key:str='')->dict:
        from app.projects import save
        return save(name,selection,notes,project_id,expected_version,idempotency_key)

    @op('列出工程项目与当前版本，支持查询归档')
    def project_snapshot_list(archived:bool=False)->dict:
        return dict(items=[x for x in all_of('engineering_head') if x.get('archived',False)==archived])

    @op('读取固定的工程复盘版本，不替换历史算例。version 为 0 时取最新')
    def project_snapshot_get(project_id:str,version:int=0)->dict:
        from app.projects import load
        return load(project_id,version)

    @op('归档或恢复工程项目，不删除历史数据')
    def project_snapshot_archive(project_id:str,expected_version:int,archived:bool,idempotency_key:str='')->dict:
        from app.projects import archive
        return archive(project_id,expected_version,archived,idempotency_key)

    @op('将固定版本的跨车型工程报告导出到本机对象存储，支持 html、csv、json')
    def project_report(project_id:str,version:int=0,format:Literal['html','csv','json']='html')->dict:
        from app.projects import publish
        return publish(project_id,version,format)

    @op('在多辆已登记车上分别试装一份组合。仅检查几何，不提交求解。支持模板名__实例号')
    def assembly_validate(vehicle_ids:list[str],parts:dict,disabled:list[str]|None=None)->dict:
        from app.garage import validate
        return validate(vehicle_ids,parts,disabled or [])

    @op('保存独立的多件装配套件，保留启停、名称与锁定状态。不计算')
    def assembly_kit_save(vehicle_id:str,name:str,parts:dict,disabled:list[str]|None=None,labels:dict|None=None,locked:list[str]|None=None,idempotency_key:str='')->dict:
        from app.garage import save
        return save(vehicle_id,name,parts,disabled or [],labels or {},locked or [],idempotency_key)

    @op('读取可复用装配套件，可选 kit_id')
    def assembly_kit_list(kit_id:str='')->dict:
        return dict(items=[get('assembly_kit',kit_id)] if kit_id else all_of('assembly_kit'))

    @op('读取已验证的自定义 STL 件库，包含原始包围盒、artifact_id 和 sha256，配合 assembly_transfer 使用')
    def custom_part_list()->dict:
        return dict(items=all_of('custom_part'))

    @op('将已上传的 STL 原件导入自定义件库，校验网格，不建网、不启动计算')
    def custom_part_import(artifact_id:str)->dict:
        from app import objects
        from app.custom import register
        h,name,kind,size=objects.info(artifact_id)
        if kind not in ('vehicle_upload','custom_part') or not name.lower().endswith('.stl') or size>12582912:raise ValueError('请选择已上传的 STL 零件')
        return register(objects.read(artifact_id),name)

    @op('同车载荷分段与稳定性诊断。末100步对半复核，保留质量警告。跨车仅并列')
    def comparison_diagnostics(reference:str,candidate:str)->dict:
        from app.diagnostics import read
        return read(reference,candidate)

    @op('两份已核验算例的工程报告，返回前后轴载荷、压力分区、结论、质量与来源。跨车或工况不匹配仅并列')
    def engineering_report(reference:str,candidate:str)->dict:
        from app.engineering import report
        return report(reference,candidate)

    @op('同车同工况末步壁面 ΔCp 与压差统计，按 B 三角面匹配面积加权')
    def pressure_compare(reference:str,candidate:str)->dict:
        r=engineering_report(reference,candidate)
        return {k:r[k] for k in ('pressure','pressure_error','reason','method','quality_warning','engineering_release')}

    @op('列出已发布且载荷完整的可对比算例，含车型、速度与方案')
    def engineering_cases()->dict:
        from app.fleet import directory,incompatibility
        rows=directory()
        stock={r['run_id']:r for r in rows if r['scheme_id']=='stock'}
        items=[]
        for r in rows:
            item={k:r[k] for k in ('vehicle_id','run_id','name','scheme','speed_kmh','backend','warning','baseline_id')}
            a=stock.get(r['baseline_id'])
            matched=(a and r['scheme_id']!='stock' and a['vehicle_id']==r['vehicle_id']
                     and a['speed_mps']==r['speed_mps'] and not incompatibility(a,r))
            item['flow_baseline_id']=a['run_id'] if matched else None
            items.append(item)
        return dict(items=items)

    @op('查询所有车型仿真队列、依赖、阶段耗时和设备负载')
    def task_center(offset:int=0,limit:int=100,detail_id:str='')->dict:
        from app.center import snapshot
        return snapshot(offset,limit,detail_id)

    @op('调整排队中单项任务，hold 暂停、resume 恢复、promote 优先、normal 普通。不会打断运行中的任务')
    def job_control(job_id:str,action:Literal['hold','resume','promote','normal'],idempotency_key:str='')->dict:
        from app.center import control
        return control(job_id,action,idempotency_key)

    @op('跨车型迁移零件设计，重新求安装点，临时校验实体、轮胎和离地间隙。不建网、不排队、不保存修订')
    def assembly_transfer(vehicle_id:str,source_run:str='',parts:dict|None=None,disabled:list[str]|None=None,items:list[dict]|None=None)->dict:
        from app.vehicles import restore,vehicle_get
        from app.fleet import directory
        if sum([bool(source_run),parts is not None,items is not None])!=1:raise ValueError('请选择一个来源方案、草稿或零件实例列表')
        if items is not None:
            if disabled:raise ValueError('实例已包含启用状态')
            parts,disabled=from_instances(items)
        if source_run:
            rows=directory(run_ids=[source_run])
            if not rows:raise ValueError('来源算例不存在或尚未发布')
            parts=rows[0]['parameters']
        cfg=normalize(parts)
        if set(disabled or [])-cfg.keys():raise ValueError('无效的停用件')
        enabled={k:v for k,v in cfg.items() if k not in (disabled or [])}
        if not enabled:raise ValueError('请选择至少一个启用的零件')
        car=vehicle_get(vehicle_id)
        if not car['profile']['fixed']:restore(vehicle_id)
        out=run_py('app.refit',payload=pack(dict(vehicle_id=vehicle_id,parts=enabled)))
        result=json.loads(out.strip().splitlines()[-1])
        return dict(vehicle_id=vehicle_id,name=car['name'],source_run=source_run,parts=cfg,
                    geometry_version=car['profile']['geometry_version'],instances=items if items is not None else instances(cfg,disabled or []),
                    disabled=disabled or [],engineering_release=False,**result)

    @op('检查自包含车模尺寸方向和轮位。上传后只读试配，尚未登记车型')
    def vehicle_calibrate(artifact_id:str,spec:dict)->dict:
        from app import objects
        import tempfile
        h,name,kind,size=objects.info(artifact_id)
        ext=Path(name).suffix.lower()
        if kind!='vehicle_upload' or size>104857600 or ext not in ('.glb','.obj','.stl'):raise ValueError('请上传有效单文件车模')
        from app.vehicles import VehicleSpec
        opt=VehicleSpec.model_validate(dict(spec,front='-X',up='+Z')).model_dump(exclude_none=True)
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/('vehicle'+ext)
            src.write_bytes(objects.read(artifact_id))
            out=run_py('app.orientation',str(src),payload=pack(opt))
        return json.loads(out.strip().splitlines()[-1])

    @op('只读多车型多方案多速度对比。默认全部已发布记录。schemes 按车型传方案编号列表，references 按车型传参照编号，stock 为原车。缺失不补算')
    def fleet_matrix(vehicle_ids:list[str]|None=None,speeds_kmh:list[float]|None=None,schemes:dict[str,list[str]]|None=None,
                     references:dict[str,str]|None=None,pins:list[str]|None=None,preview_budget:bool=False)->dict:
        from app.fleet import matrix
        return matrix(vehicle_ids,speeds_kmh,schemes,references,pins,preview_budget)

    @op('查看 P6 训练批次、合格数据和按车型分组验证。指定 tag 可查原始警告及复算日志')
    def training_get(tag:str='')->dict:
        from app.campaign import status
        return status(tag)

    @op('只读预检明确选中的车型与训练预算，返回计划编号，不提交任务')
    def training_plan(vehicles:list[str],kind:Literal['rear_wing','wing_lhs','front_canard','rear_diffuser','combined']='rear_wing',
                        count:int=4,seed:int=86,speeds:list[float]|None=None,include_history:bool=True)->dict:
        from app.campaign import create
        return create(vehicles,kind,count,seed,speeds,include_history,preview=True)

    @op('按预检编号和明确车型提交一次固定范围批次，不自动补点')
    def training_submit(plan_id:str,vehicles:list[str],kind:Literal['rear_wing','wing_lhs','front_canard','rear_diffuser','combined']='rear_wing',
                        count:int=4,seed:int=86,speeds:list[float]|None=None,include_history:bool=True)->dict:
        from app.campaign import create
        return create(vehicles,kind,count,seed,speeds,include_history,plan_id=plan_id)

    @op('在本阶段完成后暂停、恢复或取消训练批次，不终止求解器')
    def training_control(action:Literal['pause','resume','cancel'])->dict:
        from app.campaign import control
        return {'state':control(action)}

    @op('只在验证达标且参数位于插值区间时估计风阻和前后轴下压力，属于代理模型估计，非 CFD 实测')
    def surrogate_predict(vehicle_id:str,parts:dict,speed_kmh:float,version:str='')->dict:
        from app.surrogate import predict
        return predict(vehicle_id,parts,speed_kmh,version)

@op('预检零偏航车速序列与压力后端（智能、GAMG、OGL、PETSc4FOAM、AmgX），返回复用、共享和新算点数')
def study_plan(vehicle_id:str,speeds_kmh:list[float],parts:dict,disabled:list[str]|None=None,reference:str='',backend:Literal['auto','cpu','petsc','ogl','amgx']='auto')->dict:
    from app.speed import plan
    return plan(vehicle_id,speeds_kmh,parts,disabled or [],reference,backend=backend)
@op('为同一套装配提交零偏航多车速 OpenFOAM 作业。每个车速独立求解，含同速原车基线')
def study_submit(vehicle_id:str,speeds_kmh:list[float],parts:dict,disabled:list[str]|None=None,reference:str='',idempotency_key:str='',backend:Literal['auto','cpu','petsc','ogl','amgx']='auto',execution_id:str='')->dict:
    from app.speed import plan
    return plan(vehicle_id,speeds_kmh,parts,disabled or [],reference,True,idempotency_key,backend,execution_id=execution_id)
@op('按车速读取批次状态和末百步前后轴下压力、风阻、质量提示')
def study_get(study_id:str)->dict:
    from app.speed import detail
    return detail(study_id)
@op('列出该车最近的车速曲线')
def study_list(vehicle_id:str)->dict:
    from app.speed import list_studies
    return list_studies(vehicle_id)
@op('读取作业真实阶段和可用的最新网格、求解进度')
def job_progress(job_id:str)->dict:
    from app.progress import snapshot
    return snapshot(job_get(job_id))
@op('仅取消指定作业')
def job_cancel(job_id:str)->dict:
    if job_get(job_id).get('speed_key'):
        from app.speed import cancel_one
        return cancel_one(job_id)
    return cancel(job_id)
@op('暂停批次后续派发、继续、取消或补算异常点。传 job_id 可指向单个工况')
def study_control(study_id:str,action:Literal['pause','resume','cancel','retry'],job_id:str='',idempotency_key:str='')->dict:
    from app.speed import control
    return control(study_id,action,job_id,idempotency_key)
@op('重试失败、取消或中断的作业，生成新作业')
def job_retry(job_id:str,idempotency_key:str='')->dict:
    j=job_get(job_id)
    if j['stage'] not in ('failed','interrupted','cancelled'):raise ValueError('JOB_NOT_RETRYABLE')
    if j.get('device_key'):
        from app.device import submit
        return submit(j['vehicle_id'],j['device'],idempotency_key,j['device_group'])
    if j.get('speed_key'):
        from app.speed import retry
        return retry(job_id,idempotency_key)
    if j.get('vehicle_id') and not j.get('assembly_id'):
        from app.vehicles import vehicle_solve
        return vehicle_solve(j['vehicle_id'],idempotency_key,True)
    prepare(j['revision_id'])
    return queue(j['assembly_id'],j['revision_id'],j['mode'],j['compare_to'],idempotency_key,True)
@op('获取末百步载荷和几何信息')
def result_get(run_id:str=BASE)->dict:
    if PG:
        with sql() as c:r=c.execute("select diagnostics from run where id=%s and id in (select id from case_catalog)",(run_id,)).fetchone()
        if not r:raise ValueError('算例未发布')
        return dict(values=res.values(run_id),summary=r[0])
    return {'values':res.values(run_id),'summary':res.summary(run_id)}
@op('获取网格、近壁和收敛检查')
def result_quality(run_id:str=BASE)->dict:
    m=res.summary(run_id)
    return {**res.quality(run_id),'part_checks':m.get('part_checks',{}),'y_plus':m['y_plus']}
@op('按迭代步数获取载荷序列，最多 200 步')
def load_series(run_id:str=BASE,start:int=901,end:int=1000)->dict:
    if not 1<=start<=end<=1000 or end-start>=200:raise ValueError('WINDOW_MAX_200')
    if PG:
        res.values(run_id)
        with sql() as c:return {'rows':[r[0] for r in c.execute("select extra from load_step where run_id=%s and step between %s and %s order by step",(run_id,start,end))]}
    res.summary(run_id)
    return {'rows':[r for r in res.rows(run_id) if start<=r['Time']<=end]}
@functools.lru_cache(3)
def packed(tag):
    if PG:
        from app import objects
        if re.fullmatch('car-[a-f0-9]{18}|gr86-zn8',tag):
            from app.vehicles import lookup
            lookup(tag)
            return decode(objects.cache(DATA/'vehicles'/tag/'wall.json'))
        res.values(tag)
        with sql() as c:r=c.execute("select artifact_id from run_file where run_id=%s and role='scene.json'",(tag,)).fetchone()
        if not r:raise ValueError('场景尚未发布')
        try:return json.loads(objects.read(r[0]))
        except Exception:
            if objects.ready():raise
    res.summary(tag)
    p=res.path(tag);f=p/'Cayman.html'
    res.checked(f,decode(p/'checksums.json')[f.name])
    return json.loads(f.read_text(encoding='utf8').split('type="application/json">',1)[1].split('</script>',1)[0])
@op('最近壁面压力顶点，返回坐标 m、Cp、表压 Pa 和距离 m')
def surface_probe(x_m:float,y_m:float,z_m:float,run_id:str=BASE)->dict:
    if PG:res.values(run_id)
    w=packed(run_id)['wall']
    p=list(struct.iter_unpack('<hhh',base64.b64decode(w['x'])))
    i=min(range(len(p)),key=lambda j:math.dist(p[j],(x_m*1e4,y_m*1e4,z_m*1e4)))
    xyz=[v/1e4 for v in p[i]];cp=struct.unpack_from('<f',base64.b64decode(w['cp']),i*4)[0]
    return {'method':'nearest_vertex','xyz_m':xyz,'cp':cp,'pressure_Pa':cp*packed(run_id)['meta']['dynamic_pressure_Pa'],'distance_m':math.dist(xyz,[x_m,y_m,z_m])}
@op('读取离指定位置最近的车底测站。局部流量为中央窗口内的纵向分量')
def station_get(x_m:float=0,run_id:str=BASE)->dict:
    data=result_get(run_id)['summary']['underbody']
    i=min(range(len(data['stations'])),key=lambda j:abs(x_m-data['stations'][j]['x_m']))
    return {'index':i,'width_m':data['width_m'],'height_m':data['height_m'],**data['stations'][i]}
@op('三维流线的真实轨迹资源。可指定一条读取坐标与速度')
def streamlines_get(run_id:str=BASE,underbody:bool=True,index:int=-1)->dict:
    if PG:res.values(run_id)
    lines=packed(run_id)['low' if underbody else 'lines']
    if index>=len(lines):raise ValueError('TRACK_INDEX')
    return dict(count=len(lines),resource='aero://runs/'+run_id+'/streamlines',xyz_speed=list(struct.iter_unpack('<ffff',base64.b64decode(lines[index]))) if index>=0 else [])
@op('计算真实 B − A，校验工况并生成报告')
def comparison_create(candidate:str,reference:str=BASE)->dict:return res.compare(reference,candidate)
def comp_path(cid):
    if not re.fullmatch(r'(?:cayman-[a-z0-9_]{8}|flow-[a-z0-9-]{6,40})--(?:cayman-[a-z0-9_]{8}|flow-[a-z0-9-]{6,40})',cid):raise ValueError('INVALID_COMPARISON')
    return DATA/'comparisons'/cid
@op('读取既有对比表')
def comparison_get(comparison_id:str)->dict:
    if PG:
        with sql() as c:r=c.execute("select values_json from comparison where id=%s",(comparison_id,)).fetchone()
        if not r:raise ValueError("对比不存在")
        from app.diagnostics import enrich
        return enrich(r[0])
    return decode(comp_path(comparison_id)/'compare.json')
@op('从结构化结果解读净下压力、前后轴与风阻代价')
def comparison_explain(comparison_id:str)->dict:
    d=comparison_get(comparison_id)
    return {k:d[k] for k in ['explanation','delta','status','proof']}
@op('导出对比 HTML、CSV 或 JSON')
def report_export(comparison_id:str,format:Literal['html','csv','json']='html')->dict:
    name={'html':'report.html','csv':'loads.csv','json':'compare.json'}[format]
    return {'url':f'/comparison/{comparison_id}/{name}','sha256':sha(comp_path(comparison_id)/name)}
@op('列出归档、CSV、STL、数据和报告')
def artifact_list(run_id:str=BASE)->dict:
    res.summary(run_id)
    if PG and res.imported(run_id):
        from app import objects
        objects.cache(res.path(run_id)/'checksums.json')
    return {'items':list(decode(res.path(run_id)/'checksums.json'))}
@op('获取受控文件引用')
def artifact_get(name:str,run_id:str=BASE)->dict:
    if name not in artifact_list(run_id)['items'] or Path(name).name!=name:raise ValueError('ARTIFACT_NOT_FOUND')
    return dict(url=f'/artifact/{run_id}/{name}',sha256=decode(res.path(run_id)/'checksums.json')[name])
@op('工作台帮助与单位')
def help_get()->dict:return {'tools':list(OPS),'units':'mm · ° · m/s · N','tips':'原车为 A，选择一个版本修改。下压力为正向下，负值表示减载。图层有压力 Cp 和表面网格。'}

@op('改装工程预览。按当前车型匹配已发布工况或平板近似，返回轴荷、风阻增量与尾翼双支架等效梁形变。parts 省略时沿用算例。仅预览。')
def engineering_preview(vehicle_id:str,run_id:str='',parts:dict|None=None,speed_kmh:float|None=None,settings:dict|None=None)->dict:
    from app.road_lab import preview
    return preview(vehicle_id,run_id,parts,speed_kmh,settings)

@op('四轮动态、零轮载与限位事件、同组多速度气动插值、逐步净空。strict 禁止外推，contact 可选 point 或 envelope。可选 brake 制动、launch 加速、steady 匀速、bump 路面起伏、left 左侧起伏。settings 为质量、轮心刚度、阻尼等演示参数，frames=true 附 6 秒时间轴。')
def vehicle_response(vehicle_id:str,run_id:str='',parts:dict|None=None,speed_kmh:float|None=None,
                     scenario:Literal['steady','brake','launch','bump','left']='brake',settings:dict|None=None,frames:bool=False,
                     strict:bool=False,contact:Literal['point','envelope']='point',backend:Literal['auto','cuda','cpu']='auto')->dict:
    from app.road_lab import response
    return response(vehicle_id,run_id,parts,speed_kmh,settings,scenario,frames,strict=strict,contact=contact,backend=backend)

@op('读取当前车型的车辆动态和尾翼材料参数档案。未保存时返回演示值。')
def vehicle_rig_get(vehicle_id:str)->dict:
    from app.road_lab import rig
    return rig(vehicle_id)

@op('按车型更新并保存动力学与结构参数档案，单位沿用 vehicle_rig_get。不会创建求解任务。')
def vehicle_rig_save(vehicle_id:str,settings:dict)->dict:
    from app.road_lab import rig
    return rig(vehicle_id,{**rig(vehicle_id)['settings'],**settings})
