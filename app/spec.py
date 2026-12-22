"""Immutable Cayman reference and typed part parameters (mm and degrees)."""
from pathlib import Path
import re,json,hashlib,math,copy,os,uuid,time
ROOT=Path(__file__).resolve().parents[1]
BASE='cayman-qv8oi07i'
PROFILE='cayman-108-v1'
DATA=ROOT/'local-data'
ASSEMBLIES=DATA/'assemblies'
RESULTS=ROOT/'results'
VERSION='cayman-variant-1'
BODY='18552cd0605ecc5d640656e7b5f3e6e6eb13aebce7d9f72217e46a3c8dbdaa07'
def template_key(k):
    if not isinstance(k,str) or not re.fullmatch(r'[a-z]+_[a-z]+(?:__[a-z0-9]{1,20})?',k):return ''
    return k.split('__',1)[0]

class Registry(dict):
    def __missing__(self,k):
        base=template_key(k)
        if base and base!=k and base in self:return self[base]
        raise KeyError(k)

TEMPLATES=Registry(json.loads((ROOT/'app/parts.json').read_text(encoding='utf8')))
def instance_keys(parts):
    if not isinstance(parts,dict) or len(parts)>32:raise ValueError('零件列表无效或超过 32 件')
    if any(template_key(k) not in TEMPLATES for k in parts):raise ValueError('不支持的改装件或实例编号')
    order=list(TEMPLATES)
    return sorted(parts,key=lambda k:(order.index(template_key(k)),k))

def imported_parts(parts):
    return {k:v for k,v in parts.items() if template_key(k)=='custom_stl'}

def extended(parts):
    return bool(imported_parts(parts)) or any('__' in k for k in parts)

for _key,_part in TEMPLATES.items():
    if set(_part['fields'])!=set(_part['parameters']) or not set(_part['axes'])<=_part['fields'].keys():
        raise ValueError('无效零件定义 '+_key)

def instances(parts,disabled=()):
    return [dict(id=TEMPLATES[k]['mount']+'/'+k,template=template_key(k),version=TEMPLATES[k]['version'],
                 mount=TEMPLATES[k]['mount'],parameters=q,enabled=k not in disabled)
            for k,q in normalize(parts).items()]

def from_instances(items):
    parts={};off=[];ids=set()
    for x in items:
        k=x.get('template');t=TEMPLATES.get(k)
        if not t or x.get('version')!=t['version'] or x.get('mount')!=t['mount']:
            raise ValueError('模板版本或安装区不兼容')
        if not isinstance(x.get('id'),str) or not x['id'] or x['id'] in ids:
            raise ValueError('零件编号重复或安装区冲突')
        if type(x.get('enabled'))!=bool:raise ValueError('启用状态无效')
        ids.add(x['id'])
        key=x['id'].removeprefix(t['mount']+'/')
        if template_key(key)!=k:key=k+'__'+digest(x['id'])[:12]
        if key in parts:raise ValueError('零件编号重复')
        parts[key]=x.get('parameters')
        if not x['enabled']:off.append(key)
    return normalize(parts),off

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
    # The two exact opt-in entry points retain the original serial/12-rank recipe.
    # Alternative mesh/MPI settings key their own results in app.accel.
    equivalent={
        '0bbac510388ad428faaa12e7188cb204b16c011bb5ee83fe1e2c3fa573e0707f':'1f4c0ff4c7b75334fff93d0333b40919df2723b5583cd46ce001e0fde7e3dd18',
        '5a2169e35cd88205adc76b96424d80a54391f347fa1340b7d3e3961f9fcb44e8':'761a6cb4190fea8527d883a66019ab05a2a2aa8cf2512da4e9e74d904fb60cc5'}
    hashes=[sha(ROOT/'tools'/k) for k in files]
    return digest([VERSION,PROFILE,'v2412',*[equivalent.get(h,h) for h in hashes]])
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
    out={}
    for instance in instance_keys(parts):
        k=template_key(instance)
        fields=TEMPLATES[k]['fields'];p=param_patch(k,parts[instance])
        if not isinstance(p,dict) or set(p)-fields.keys():raise ValueError('不支持的参数 '+str(set(p)-fields.keys()) if isinstance(p,dict) else '参数格式错误')
        q=out[instance]={}
        for name,b in fields.items():
            v=p.get(name,b[0])
            if k=='custom_stl' and name in ('artifact_id','sha256'):
                valid=isinstance(v,str) and re.fullmatch('file-[0-9a-f]{32}' if name=='artifact_id' else '[0-9a-f]{64}',v)
            elif type(b[0])==bool:valid=type(v)==bool
            elif isinstance(b[0],str):valid=v in b
            else:
                valid=type(v) in (float,int) and math.isfinite(v) and b[1]<=v<=b[2]
                if TEMPLATES[k]['parameters'][name]['integer']:valid=valid and int(v)==v
                if valid:v=round(float(v),4) if float(v)%1 else int(v)
            if not valid:raise ValueError(f'{name}={v} 超出当前模板范围 {b[1:] or ["true","false"]}')
            if name=='position_x_mm' and v==-1891:continue  # Original v1 station is implicit in existing manifests.
            if k=='custom_stl' and name in ('mirror','connection','anchor_mode','anchor_mm','yaw_deg','roll_deg') and v==b[0]:continue
            q[name]=v
        if k=='custom_stl' and q['up'][1]==q['downstream'][1]:raise ValueError('向上轴和向车尾轴必须垂直')
    return out
def assembly_id(parts):return 'asm-'+digest([VERSION,BODY,normalize(parts)])[:16]
WING={'rear_wing':{}}
FIT_VERSION='vehicle-parts-1'
def fitted_id(vid,source,parts,baseline):
    return 'asm-'+digest([FIT_VERSION,vid,source,baseline,normalize(parts)])[:16]
