"""Browser sessions are explicitly registered. Commands wait for acknowledgement."""
import base64,time,re
from app.tools import op,station_get,res
from app.store import *
from typing import Literal
def current(view_id=''):
    choices=[x for x in all_of('view') if x['ts']>time.time()-18 and (not view_id or x['view_id']==view_id)]
    if not choices:raise ValueError('NO_ACTIVE_VIEW 打开工作台再操作三维窗口')
    return choices[0]
def send(view_id,action,args):
    view=current(view_id);cmd=uid('vc')
    data=dict(id=cmd,view_id=view['view_id'],action=action,args=args,ts=now())
    put('viewCommand',cmd,data)
    for i in range(340 if action in ('pressure','lab') else 100):
        ack=get('ack',cmd,missing=True)
        if ack:return ack
        time.sleep(.085)
    return {'status':'NO_ACK','id':cmd}
@op('读取活动窗口相机、图层、方案、标签页')
def view_get(view_id:str='')->dict:return current(view_id)
@op('将活动视图切换到已求解算例')
def view_set_case(run_id:str,view_id:str='')->dict:
    res.summary(run_id)
    return send(view_id,'case',{'run_id':run_id})
@op('压力或原始表面网格')
def view_set_mode(mode:Literal['cp','mesh'],view_id:str='')->dict:return send(view_id,'mode',{'mode':mode})
@op('视角、自动旋转或自定义相机坐标。相机与目标点单位 m')
def view_set_camera(preset:Literal['home','side','front','rear','top','base']='home',position:list[float]|None=None,
                    target:list[float]|None=None,spin:bool=False,view_id:str='')->dict:
    if position is not None or target is not None:
        if not(position and target and len(position)==len(target)==3 and 1<=math.dist(position,target)<=22):raise ValueError('INVALID_CAMERA')
    return send(view_id,'camera',dict(preset=preset,position=position,target=target,spin=spin))
@op('设置外围流线、低位流线、地面、动态气流、尺寸、数量、播放倍率 0.25–3')
def view_set_layers(flow:bool|None=None,lowFlow:bool|None=None,floor:bool|None=None,motion:bool|None=None,measure:bool|None=None,density:int|None=None,view_id:str='',playback:float|None=None)->dict:
    if playback is not None and not .25<=playback<=3:raise ValueError('INVALID_PLAYBACK')
    if density is not None and not 4<=density<=1000:raise ValueError('INVALID_DENSITY')
    return send(view_id,'layers',{k:v for k,v in locals().items() if k!='view_id' and v is not None})
@op('转到底盘视角并定位最近的测站')
def view_set_station(x_m:float=0,view_id:str='')->dict:
    v=current(view_id);st=station_get(x_m,v.get('run_id',BASE))
    return {**send(v['view_id'],'station',{'index':st['index']}),'station':st}
@op('控制数据面板、左右分屏、全屏请求和 Agent 栏')
def view_set_layout(tab:Literal['loads','under','lines','parts','speeds','fleetLab','engineering','jobs','history']='loads',split:bool|None=None,
                    fullscreen:bool|None=None,chat:bool|None=None,view_id:str='')->dict:
    return send(view_id,'layout',dict(tab=tab,split=split,fullscreen=fullscreen,chat=chat))
if PG:
    @op('打开指定的双三维压力视图。difference=true 将 B 切换为差值，仅同车同工况可用')
    def view_compare_pressure(reference:str,candidate:str,difference:bool=False,view_id:str='')->dict:
        from app.fleet import directory,incompatibility
        rows={r['run_id']:r for r in directory(run_ids=[reference,candidate])}
        if len(rows)!=2:raise ValueError('需要两份不同的已发布算例')
        a,b=rows[reference],rows[candidate]
        if difference and (a['vehicle_id']!=b['vehicle_id'] or incompatibility(a,b)):raise ValueError('该组合仅支持并列查看')
        return send(view_id,'pressure',dict(reference=reference,candidate=candidate,difference=difference))

@op('让当前前端保存真实三维视图并返回 PNG 引用')
def view_capture(view_id:str='')->dict:return send(view_id,'capture',{})

@op('在当前工作台控制 WebGPU 烟雾、车辆动态或装配受力预览。烟雾自动显示来流抵达后的旋转结构。速度场可选 steady 稳态、replay 短时续算回放或 gpu 近似。默认 tunnel 为全截面自适应来流。局部喷口可指定流场框内归一化 XYZ 坐标 origin。只更新显示，不提交计算。')
def view_set_lab(mode:Literal['off','smoke','dynamics','flex'],
                 emitter:Literal['tunnel','rake','floor','tail','sheet','point','nose','under','wheel','back','wing']='tunnel',
                 origin:list[float]|None=None,radius_m:float=.075,paused:bool=False,
                 scenario:Literal['steady','brake','launch','bump','left']='brake',
                 speed_kmh:float|None=None,view_id:str='',at_s:float|None=None,
                 alignment:Literal['time','length','distance']='time',strict:bool=False,reference:str='',
                 contact:Literal['point','envelope']='point',source:Literal['steady','replay','gpu']|None=None)->dict:
    if mode not in ('off','smoke','dynamics','flex'):raise ValueError('不支持的视图类型')
    if source is None:source='gpu' if mode=='smoke' else 'steady'
    if source!='steady' and mode!='smoke':raise ValueError('动态速度场仅用于烟雾')
    if source=='replay' and alignment!='time':raise ValueError('瞬态回放按物理时间对齐')
    if reference and (mode!='dynamics' or not re.fullmatch(r'(?:flow|cayman)-[a-z0-9_-]{6,40}',reference)):raise ValueError('无效参照')
    if at_s is not None and not 0<=at_s<=(6 if mode=='dynamics' else 5):raise ValueError('回放时刻超出范围')
    if alignment=='distance' and mode!='dynamics' or alignment=='length' and mode!='smoke':raise ValueError('对齐方式不适用')
    if origin is not None and emitter=='tunnel':emitter='point'
    if origin is not None and (len(origin)!=3 or not all(.01<=v<=.99 for v in origin)):raise ValueError('请指定三个 0.01–0.99 的坐标')
    if not .03<=radius_m<=.5:raise ValueError('喷口半径无效')
    if speed_kmh is not None and not 0<=speed_kmh<=240:raise ValueError('无效车速')
    return send(view_id,'lab',{k:v for k,v in locals().items() if k!='view_id'})
