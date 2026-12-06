"""P6. Small-sample, multi-output ridge regression with grouped validation. Only qualified CFD rows are admitted."""
import csv,io,zipfile
from collections import defaultdict
from app.store import *
from app import objects
from app.campaign import KIND,ACTIVE,TERMINAL

Y=('Cd','Cl(f)','Cl(r)')
DIM=('drag_N','front_down_N','rear_down_N')
REQUIRED={'checkMesh_fv','checkMesh_allGeometry','filter_correction','flux','force_balance','drag_positive','residual_pass','loads'}
def eligible(i,signature):
    q=i.get('quality',{})
    checks=q.get('checks',{})
    return (i['stage']=='accepted' and i.get('profile')==signature and q.get('case')==i['tag']
            and q.get('engineering_release') is False and q.get('scope')=='numerical_screening'
            and q.get('eligible') is True and REQUIRED<=checks.keys() and all(v is True for v in checks.values())
            and bool(i.get('evidence')) and all(math.isfinite(i['label'][k]) and i['label'][k]==q['stats'][k]['mean'] for k in Y+DIM))

def features(parts,tick):
    if any(k.startswith('custom_stl') or '__' in k for k in parts):raise ValueError('代理模型不支持自定义 STL')
    vals={'kmh':tick/10}
    for p,v in normalize(parts).items():
        for k,field in TEMPLATES[p]['fields'].items():
            x=v.get(k,field[0])
            if type(x) in (int,float):vals[p+'.'+k]=x
    return vals

def family(vid,parts):
    return [vid,{k:{n:v for n,v in fields.items() if type(v) in (bool,str) or n in ('count','fins')}
        for k,fields in normalize(parts).items()}]

def solve(matrix,rhs):
    # Gaussian elimination with pivoting. At most 16 features, three simultaneous outputs.
    a=[left[:]+right[:] for left,right in zip(matrix,rhs)];n=len(a)
    for j in range(n):
        pivot=max(range(j,n),key=lambda k:abs(a[k][j]))
        a[j],a[pivot]=a[pivot],a[j]
        v=a[j][j]
        if abs(v)<1e-12:raise ValueError('singular design')
        a[j]=[x/v for x in a[j]]
        for k in range(n):
            if k!=j:a[k]=[x-a[k][j]*y for x,y in zip(a[k],a[j])]
    return [x[n:] for x in a]

def fit(rows):
    vectors=[features(i['parts'],i['kmh10']) for i in rows]
    bounds={k:[min(x[k] for x in vectors),max(x[k] for x in vectors)] for k in vectors[0]}
    x=[[1.]+[(v[k]-lo)/(hi-lo) for k,(lo,hi) in bounds.items() if hi>lo] for v in vectors]
    axes=[k for k,(lo,hi) in bounds.items() if hi>lo]
    cols=list(zip(*x))
    gram=[[sum(a*b for a,b in zip(u,v))+(.02 if i==j and i else 0.) for j,v in enumerate(cols)] for i,u in enumerate(cols)]
    rhs=[[sum(a*r['label'][k] for a,r in zip(u,rows)) for k in Y] for u in cols]
    return dict(bounds=bounds,axes=axes,weights=solve(gram,rhs))

def evaluate(model,parts,tick):
    vals=features(parts,tick)
    x=[1.]
    for k in model['axes']:
        a,b=model['bounds'][k]
        x.append((vals[k]-a)/(b-a))
    return [sum(w*t for w,t in zip(out,x)) for out in zip(*model['weights'])]

def train(rows):
    grouped=defaultdict(list)
    for r in rows:grouped[digest(family(r['vehicle_id'],r['parts']))].append(r)
    models={}
    for key,values in grouped.items():
        first=values[0]
        m=fit(values)
        if len(values)<3 or not m['axes']:continue
        # Speeds sharing a geometry must stay together in all modification folds.
        by_speed=m['axes']==['kmh']
        group=lambda i:i['kmh10'] if by_speed else digest(i['parts'])
        folds=set(map(group,values))
        if len(folds)<3:continue
        errors=[];reference=[]
        for test in sorted(folds):
            trainset=[r for r in values if group(r)!=test]
            sub=fit(trainset)
            for r in values:
                if group(r)!=test:continue
                pred=evaluate(sub,r['parts'],r['kmh10'])
                errors.append([abs(x-r['label'][y]) for x,y in zip(pred,Y)])
                reference.append([abs(sum(s['label'][y] for s in trainset)/len(trainset)-r['label'][y]) for y in Y])
        mae=lambda e:[sum(c)/len(c) for c in zip(*e)]
        score,baseline=mae(errors),mae(reference)
        # First release supports interpolation along one axis only, no sparse multivariate extrapolation.
        approved=(len(folds)>=5 and len(m['axes'])==1 and sum(score)<sum(baseline) and
                  all(a<=b for a,b in zip(score,[.012,.025,.025])))
        m.update(vehicle_id=first['vehicle_id'],parts=first['parts'],name=first['name'],n=len(values),
                 fold='speed' if by_speed else 'assembly',groups=len(folds),mae=score,baseline=baseline,
                 approved=approved,area_m2=first['quality']['area_m2'],tags=[r['tag'] for r in values])
        area_rows=[dict(r,label={k:r['quality']['area_m2'] for k in Y}) for r in values]
        m['area_weights']=fit(area_rows)['weights']
        models[key]=m
    return models

def releases(active):
    # An unfinished or cancelled campaign never supersedes a published model.
    if active.get('state','completed')=='completed':yield active
    if 'id' not in active:return
    for old in all_of(KIND):
        if old.get('id')!=active['id'] and old.get('state')=='completed' and old.get('artifact'):
            yield old

def predict(vehicle_id,parts,speed_kmh,version=''):
    p=normalize(parts);t=speed_tick(speed_kmh)
    active=get(KIND,ACTIVE)
    key=digest(family(vehicle_id,p))
    def rejected(batch):
        return any(r['stage']=='rejected' and r['vehicle_id']==vehicle_id and r['parts']==p and r['kmh10']==t for r in batch.get('items',[]))
    if rejected(active):raise ValueError('该工况存在未通过的直接求解结果，拒绝使用插值替代')
    for b in releases(active):
        if version and b.get('version')!=version:continue
        m=b.get('models',{}).get(key)
        if not m or not m['approved']:continue
        if rejected(b):raise ValueError('该工况存在未通过的直接求解结果，拒绝使用插值替代')
        if b.get('items'):
            from app.speed import car_spec
            body=car_spec(vehicle_id)[1]['stl_sha256']
            if any(i['body']!=body for i in b['items'] if i['vehicle_id']==vehicle_id):continue
        break
    else:raise ValueError('该车型与装配的分组验证尚未达标或版本不可用')
    for k,v in features(p,t).items():
        if k not in m['bounds']:
            if k=='front_canard.position_x_mm' and v==-1891:continue
            raise ValueError('模型版本不支持参数 '+k)
        a,z=m['bounds'][k]
        if not a<=v<=z:raise ValueError(k+' 超出训练范围')
    y=evaluate(m,p,t)
    # Area varies by assembly. Predict force via an additional model in force-area units.
    area=m['area_m2']
    if 'area_weights' in m:
        sub=dict(m,weights=m['area_weights'])
        area=evaluate(sub,p,t)[0]
    ref=.6*(t/36)**2*area
    return dict(model=b['version'],engineering_release=False,source='P6 estimate',area_m2=area,
                coefficients=dict(zip(Y,y)),loads_N=dict(zip(DIM,[ref*y[0],-ref*y[1],-ref*y[2]])),
                validation_mae=dict(zip(Y,m['mae'])))

def speed_tick(v):
    from app.speed import ticks
    return ticks([v])[0]

def dataset_rows(b):
    rows=[];seen=set()
    for i in b['items']:
        if eligible(i,b['profile']) and i['sample'] not in seen:
            rows.append(i);seen.add(i['sample'])
    return rows

def publish_dataset(b):
    rows=dataset_rows(b);complete=all(i['stage'] in TERMINAL for i in b['items'])
    version=digest([b['profile'],[(i['sample'],i['evidence']) for i in rows]])[:24]
    models=train(rows)
    patch=dict(models=models,version=version,qualified=len(rows))
    if rows and b.get('artifact') and b.get('version')==version:patch['artifact']=b['artifact']
    elif rows:
        csvfile=io.StringIO(newline='')
        w=csv.writer(csvfile)
        w.writerow(['tag','source','vehicle_id','kmh','yaw_deg','parts_json','area_m2',*Y,*DIM,'evidence_id','profile','engineering_release'])
        for r in rows:w.writerow([r['tag'],r['source'],r['vehicle_id'],r['kmh10']/10,0,pack(r['parts']),r['quality']['area_m2'],
                                 *[r['label'][k] for k in Y+DIM],r['evidence'],r['profile'],False])
        content=csvfile.getvalue().encode('utf-8-sig')
        info=dict(version=version,scope='numerical_screening',engineering_release=False,profile=b['profile'],
                  csv_sha256=hashlib.sha256(content).hexdigest(),targets=Y,models=models,rows=rows,
                  excluded_at_build=[{k:r.get(k) for k in ('tag','vehicle_id','source','kmh10','parts','evidence')}
                                     for r in b['items'] if r['stage']=='rejected'])
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('dataset.csv',content);z.writestr('manifest.json',pack(info))
        patch['artifact']=objects.register(data.getvalue(),'training',name='p6-'+version+'.zip',key='local-data/v2/training/'+version+'.zip')
    with sql(True) as c:
        cur=get(KIND,ACTIVE,c)
        if cur['id']!=b['id']:return
        cur.update(patch)
        if complete and cur['state']!='cancelled':cur.update(state='completed',finished=now())
        put(KIND,ACTIVE,cur,c)
        if rows:put('training_dataset',version,patch,c)
