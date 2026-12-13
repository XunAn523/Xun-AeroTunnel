"""Road-frame setup. X downstream, Y right, Z up. Travel is signed axle compression in mm."""
from pydantic import BaseModel,Field,ConfigDict,model_validator
from typing import Literal
from pathlib import Path
import math
import numpy as np

VERSION='road-pose-1'
MAX_PASSES=4
TOL_MM=.5
class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,strict=True)
class Travel(Strict):
    speed_kmh:float=Field(ge=0,le=240)
    front_mm:float=Field(ge=-100,le=100)
    rear_mm:float=Field(ge=-100,le=100)

class Ride(Strict):
    height_mm:float=Field(default=0.,ge=-100,le=120)
    pitch_deg:float=Field(default=0.,ge=-4,le=4)
    yaw_deg:float=Field(default=0.,ge=-15,le=15)
    crosswind_ms:float=Field(default=0.,ge=-25,le=25)
    mode:Literal['fixed','table','elastic']='fixed'
    front_mm:float=Field(default=0.,ge=-100,le=100)
    rear_mm:float=Field(default=0.,ge=-100,le=100)
    table:list[Travel]=Field(default_factory=list,max_length=60)
    front_rate:float|None=Field(default=None,ge=1,le=2000)
    rear_rate:float|None=Field(default=None,ge=1,le=2000)
    bump_mm:float=Field(default=40.,gt=0,le=150)
    droop_mm:float=Field(default=40.,gt=0,le=150)

    @model_validator(mode='after')
    def check(self):
        if self.yaw_deg and self.crosswind_ms:raise ValueError('固定横风和固定偏航只能指定一种')
        if self.mode=='table':
            if len(self.table)<2 or any(b.speed_kmh<=a.speed_kmh for a,b in zip(self.table,self.table[1:])):
                raise ValueError('悬架行程表至少两行，车速严格递增')
            if self.front_mm or self.rear_mm:raise ValueError('行程表已包含轴压缩量')
        elif self.table:raise ValueError('请切换至行程表模式')
        if self.mode=='elastic' and not (self.front_rate and self.rear_rate):
            raise ValueError('载荷联动需要提供前后整轴有效刚度 N/mm')
        if self.mode!='elastic' and (self.front_rate or self.rear_rate):raise ValueError('刚度只适用于载荷联动')
        return self

def pose(cfg,v,wb,extra=(0.,0.)):
    if not math.isfinite(wb) or wb<=0:raise ValueError('无效轴距')
    speed=v/3.6
    if not speed and (cfg['yaw_deg'] or cfg['crosswind_ms']):raise ValueError('零车速仅支持无侧风、零偏航')
    lat=cfg['crosswind_ms'] or speed*math.tan(math.radians(cfg['yaw_deg']))
    yaw=math.degrees(math.atan2(lat,speed))
    if abs(yaw)>15.0000001:raise ValueError('合成偏航超过 ±15°，请提高车速或减小侧风')
    wind=math.hypot(speed,lat)
    f,r=cfg['front_mm'],cfg['rear_mm']
    if cfg['mode']=='table':
        rows=cfg['table'];xs=[x['speed_kmh'] for x in rows]
        if not xs[0]<=v<=xs[-1]:raise ValueError('超出悬架行程表的车速范围')
        f,r=[float(np.interp(v,xs,[x[k] for x in rows])) for k in ('front_mm','rear_mm')]
    f+=extra[0];r+=extra[1]
    if min(f,r)<-cfg['droop_mm'] or max(f,r)>cfg['bump_mm']:raise ValueError('悬架行程越界，请核对压缩和回弹余量')
    h=cfg['height_mm']-(f+r)/2
    sn=math.sin(math.radians(cfg['pitch_deg']))+(r-f)/(1000*wb)
    if abs(sn)>math.sin(math.radians(5)):raise ValueError('合成俯仰超过 ±5°')
    return dict(speed_kmh=v,road_ms=speed,crosswind_ms=lat,yaw_deg=yaw,wind_ms=wind,q_Pa=.6*wind*wind,
                front_mm=f,rear_mm=r,front_delta_mm=h+500*sn*wb,rear_delta_mm=h-500*sn*wb,
                height_mm=h,pitch_deg=math.degrees(math.asin(sn)),s=sn,c=math.sqrt(1-sn*sn),h=h/1000)

def next_travel(cfg,values,extra):
    target=[values['front_down_N']/cfg['front_rate'],values['rear_down_N']/cfg['rear_rate']]
    if any(not -cfg['droop_mm']<=a+b<=cfg['bump_mm'] for a,b in zip(target,(cfg['front_mm'],cfg['rear_mm']))):
        raise ValueError('气动载荷引起的准静态行程超过限值，停止联动')
    error=max(abs(b-a) for a,b in zip(extra,target))
    return [a+.75*(b-a) for a,b in zip(extra,target)],error

def probes(g,body):
    tri=np.memmap(body,dtype=[('n','<3f4'),('t','<f4',(3,3)),('tag','<u2')],mode='r',offset=84)['t']
    vertices=tri.reshape(-1,3)
    floor=vertices[vertices[:,2]<g['body_bounds_m'][0][2]+.7][:,[0,2]].astype(float)
    rings={}
    for key,w in g['wheels'].items():
        x,y,z=w['center_m']
        near=vertices[(abs(vertices[:,1]-y)<=w['width_m']/2)&(abs(vertices[:,0]-x)<=w['radius_m']+.35)]
        rings[key]=near[:,[0,2]].astype(float)
    return floor,rings

def inspect(g,probe,plan,st,duct):
    floor,rings=probe
    h,s,c=st['h'],st['s'],st['c']
    zmin=float((h-s*floor[:,0]+c*floor[:,1]).min())
    if zmin<.018:raise ValueError('车身或改装件最低离地小于 18 mm')
    gaps={}
    for k,w in g['wheels'].items():
        x,_,z=w['center_m'];v=rings[k]
        if not len(v):continue
        a,b=v.T
        gap=float(np.hypot(c*a+s*b-x,h-s*a+c*b-z).min()-w['radius_m'])
        gaps[k]=gap*1000
        if gap<.002:raise ValueError(k+' 轮拱净空不足 2 mm，请减小压缩或调整姿态')
    (x1,_,z1),(x2,_,_)=plan['extent_m']
    duct_low=min(h-s*x1+c*z1,h-s*x2+c*z1) if duct else None
    if duct and duct_low<.015:raise ValueError('随车风道最低离地不足 15 mm')
    (xlo,ylo,zlo),(xhi,yhi,zhi)=g['body_bounds_m']
    st.update(min_body_mm=1000*zmin,wheel_gaps_mm=gaps,min_duct_mm=1000*duct_low if duct else None,
              bounds=[xlo,xhi,max(abs(ylo),abs(yhi)),zhi],
              base_m=min(.1,.8*zlo),zone=[x1,x2,z1] if duct else None)
    if st['base_m']<.014:raise ValueError('原始几何离地过低，无法可靠变形')
    # Every column must retain sufficient vertical space between road and rigid area.
    xs=np.linspace(xlo-1,xhi+1,260)
    _,z=transform(xs,0.,blend(xs,st),st)
    if np.min(z/blend(xs,st))<.22:raise ValueError('姿态导致近地层压缩过大')
    return st

def blend(x,st):
    if not st['zone']:return 0*x+st['base_m']
    a,b,gap=st['zone']
    return np.minimum(st['base_m'],gap+.34*np.maximum(0,np.maximum(a-x,x-b)))

def transform(x,y,z,st):
    # Rigid near body and ducts. Fade only toward the stationary road and outer box.
    lo,hi,w,top=st['bounds']
    weight=np.clip(np.minimum(x-lo+1.,hi+1.-x),0,1)*np.clip(w+1.-np.abs(y),0,1)
    weight=weight*np.minimum(1,z/blend(x,st))*np.clip(top+1.-z,0,1)
    return x+weight*((st['c']-1)*x+st['s']*z),z+weight*(st['h']-st['s']*x+(st['c']-1)*z)

def loads(areas,st):
    s,c,h=(st['s'],st['c'],st['h']) if st else (0.,1.,0.)
    for a in areas.values():
        force=a['pa']*a['area']*a['sign']
        x,z,y=a['x'],a.get('z',0.),a.get('y',0.)
        # Axial reaction along the rotated duct normal. Moment about axle midpoint.
        yield force*c,force*(x-h*s),-force*s,-y*force*c,y*force*s

def axes(fx,fy,mx,mz,st):
    beta=math.radians(st['yaw_deg'])
    return dict(side_N=fy,drag_wind_N=fx*math.cos(beta)+fy*math.sin(beta),yaw_Nm=mz,roll_Nm=mx)

def silhouette(g,body):
    tri=np.memmap(body,dtype=[('n','<3f4'),('t','<f4',(3,3)),('tag','<u2')],mode='r',offset=84)['t']
    pts=tri.reshape(-1,3)
    x0=g['body_bounds_m'][0][0];x1=g['body_bounds_m'][1][0]
    bins=220;left=np.linspace(x0,x1,bins)
    idx=np.clip(np.round((pts[:,0]-x0)/(x1-x0)*(bins-1)).astype(int),0,bins-1)
    low=np.full(bins,np.inf);high=-low.copy()
    np.minimum.at(low,idx,pts[:,2]);np.maximum.at(high,idx,pts[:,2])
    ok=np.isfinite(low)
    return np.column_stack([left[ok],low[ok],high[ok]]).round(5).tolist()

def replay(tag,front_rate,rear_rate):
    from app.fleet import directory
    rows=directory(run_ids=[tag])
    if len(rows)!=1:raise ValueError('请选择一份已发布的载荷记录')
    r=rows[0];v=r['values']
    cfg=Ride(mode='elastic',front_rate=front_rate,rear_rate=rear_rate).model_dump()
    f=v['front_down_N']/front_rate;b=v['rear_down_N']/rear_rate
    result=pose(cfg,r['speed_kmh'],r['wheelbase_m'],(f,b))
    return dict(run_id=tag,vehicle_id=r['vehicle_id'],name=r['name'],pose=result,
                front_down_N=v['front_down_N'],rear_down_N=v['rear_down_N'],front_rate=front_rate,rear_rate=rear_rate,
                warning=r['quality'],submitted=False,engineering_release=False,training_eligible=False,
                note='使用历史零姿态轴载作一次静态挠度回放，未重新求解变姿态流场')
