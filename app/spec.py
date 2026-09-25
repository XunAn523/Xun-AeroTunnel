"""Immutable Cayman reference and typed part parameters (mm and degrees)."""
from pathlib import Path
import json,hashlib,math,copy,os,uuid,time
ROOT=Path(__file__).resolve().parents[1]
BASE='cayman-qv8oi07i'
PROFILE='cayman-108-v1'
DATA=ROOT/'local-data'
ASSEMBLIES=DATA/'assemblies'
RESULTS=ROOT/'results'
VERSION='cayman-variant-1'
BODY='18552cd0605ecc5d640656e7b5f3e6e6eb13aebce7d9f72217e46a3c8dbdaa07'
TEMPLATES={
 'rear_wing':{'name':'尾翼','mount':'rear_deck','fields':{
 'span_mm':[1400,1150,1650],'chord_mm':[300,260,340],'geometric_angle_deg':[6,-6,16],
 'height_mm':[345,245,420],'offset_mm':[0,-70,65],'spacing_mm':[800,560,950],'endplates':[False]}},
 'rear_diffuser':{'name':'后扩散器','mount':'rear_floor','fields':{
 'length_mm':[460,380,480],'width_mm':[1060,820,1120],'angle_deg':[12,9,17],'fins':[2,0,4]}},
 'front_canard':{'name':'前风刃','mount':'front_bumper','fields':{
 'chord_mm':[245,200,270],'extension_mm':[130,110,180],'angle_deg':[9,0,20],
 'position_x_mm':[-1891,-1915,-1865],'height_mm':[400,310,440],'count':[1,1,2],'side':['both','left','right']}}
}
def decode(path):return json.loads(path.read_text(encoding='utf8'))
def publish(path,data):
    tmp=path.with_name(path.name+'.tmp-'+uuid.uuid4().hex)
    try:
        tmp.write_bytes(data)
        for i in range(8):
            try:os.replace(tmp,path);break
            except PermissionError:
                if i==7:raise
                time.sleep(.03)
    finally:tmp.unlink(missing_ok=True)
def encode(path,obj):
    publish(path,json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False).encode('utf8'))
def recipe():
    files=['cayman_case.py','floor_mesh.py','stock_mesh.py','variant_mesh.py','stock_run.py','cayman_solve.py','join_cells.py']
    return digest([VERSION,PROFILE,'v2412',*[sha(ROOT/'tools'/k) for k in files]])
def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def param_patch(k,p,prior=None):
    if k!='rear_diffuser' or not isinstance(p,dict):return p
    p=dict(p);prior=prior or {}
    for key in ('entry_x_mm','exit_height_mm','length_mm','angle_deg'):
        if key in p and (type(p[key]) not in (int,float) or not math.isfinite(p[key])):raise ValueError('INVALID_PARAMETER '+key)
    if 'entry_x_mm' in p:
        length=2060-p.pop('entry_x_mm')
        if 'length_mm' in p and abs(length-p['length_mm'])>.01:raise ValueError('PARAM_CONFLICT 入口 X 与长度不符，出口固定在 X=2060 mm')
        p['length_mm']=length
    if 'exit_height_mm' in p:
        length=p.get('length_mm',prior.get('length_mm',460))
        if not 380<=length<=480:raise ValueError('INVALID_LENGTH 扩散器长度需为 380–480 mm')
        lift=p.pop('exit_height_mm')-200
        if 'angle_deg' in p:
            if abs(length*math.tan(math.radians(p['angle_deg']))-lift)>.5:raise ValueError('PARAM_CONFLICT 出口高度与上扬角冲突，入口离地 200 mm')
        else:p['angle_deg']=round(math.degrees(math.atan(lift/length)),4)
    return p
def normalize(parts):
    if not isinstance(parts,dict) or set(parts)-TEMPLATES.keys():raise ValueError('不支持的改装件')
    out={}
    for k in TEMPLATES:
        if k not in parts:continue
        fields=TEMPLATES[k]['fields'];p=param_patch(k,parts[k])
        if not isinstance(p,dict) or set(p)-fields.keys():raise ValueError('不支持的参数 '+str(set(p)-fields.keys()) if isinstance(p,dict) else '参数格式错误')
        q=out[k]={}
        for name,b in fields.items():
            v=p.get(name,b[0])
            if type(b[0])==bool:valid=type(v)==bool
            elif isinstance(b[0],str):valid=v in b
            else:
                valid=type(v) in (float,int) and math.isfinite(v) and b[1]<=v<=b[2]
                if name in ('fins','count'):valid=valid and int(v)==v
                if valid:v=round(float(v),4) if float(v)%1 else int(v)
            if not valid:raise ValueError(f'{name}={v} 超出当前模板范围 {b[1:] or ["true","false"]}')
            if name=='position_x_mm' and v==-1891:continue  # Original v1 station is implicit in existing manifests.
            q[name]=v
    return out
def assembly_id(parts):return 'asm-'+digest([VERSION,BODY,normalize(parts)])[:16]
WING={'rear_wing':{}}
FIT_VERSION='vehicle-parts-1'
def fitted_id(vid,source,parts,baseline):
    return 'asm-'+digest([FIT_VERSION,vid,source,baseline,normalize(parts)])[:16]
