"""Build a paired, whole-car A/B/C study from completed XunAeroTunnel runs.

Use python -m tools.wing_canard_study JOB_ID [JOB_ID ...] in the V2 environment.
Each job must compare a wing + two canards to the same car with its wing alone.
No solver is launched by this report.
"""
from pathlib import Path
from statistics import fmean, stdev
from zipfile import ZipFile
import argparse
import csv
import hashlib
import json
import math
import re
from app import results as res
from app.spec import ROOT, ASSEMBLIES, decode, sha, normalize
from app.store import get

LABELS=('A 原车','B 单尾翼','C 尾翼 + 一对前风刃')
KEYS=('front_down_N','rear_down_N','down_N','drag_N','Cd','Cl','pitch_Nm')
STEPS=range(1,1001)
OUTPUT=ROOT/'docs'/'v2'/'wing-canard'

def require(test,reason):
    if not test:
        raise ValueError(reason)

def raw_case(tag):
    """Compute loads from archived forces and moments, independent of workbench aggregates."""
    proof=res.verify(tag,True)
    m=res.summary(tag)
    require(m['step_window']==[901,1000] and m.get('yaw_deg',0)==0 and m['speed_mps']==30,'Wrong flow condition')
    require(m['checkMesh_fv'] and not m['engineering_release'],'Unrecognized quality state')
    with ZipFile(res.path(tag)/'case.zip') as z:
        prefix='vehicle/' if res.imported(tag) else 'cayman/'
        def read(name):return z.read(prefix+name)
        ctl=read('system/controlDict').decode()
        geo=json.loads(read('geometry.json'))
        require(m.get('variant')==geo.get('variant'),'Assembly differs from the archive')
        require(geo['source_sha256']==m['source_sha256'],'Source model mismatch')
        for name,h in geo['stl_sha256'].items():
            require(hashlib.sha256(read('constant/triSurface/'+name+'.stl')).hexdigest()==h,'STL mismatch '+name)
        def scalar(key):
            return float(re.search(r'\b'+key+r'\s+([+\d.eE-]+)\s*;',ctl)[1])
        vel,rho,area,L=map(scalar,('magUInf','rhoInf','Aref','lRef'))
        require((vel,rho,area,L)==(30,1.2,m['area_m2'],m['wheelbase_m']),'Coefficient reference mismatch')
        require(all(tuple(map(float,item.split()))==(0,0,0) for item in re.findall(r'\bCofR\s*\(([^)]+)\)',ctl)) and 'CofR' in ctl,'Wrong moment reference')
        require('patches (body fl fr rl rr);' in ctl,'Missing wall patch')
        def series(name):
            lines=read('postProcessing/loads/0/'+name+'.dat').splitlines()
            rows=[list(map(float,line.split()[:4])) for line in lines if line.strip() and not line.lstrip().startswith(b'#')]
            require([r[0] for r in rows]==list(STEPS),'Invalid step sequence')
            return rows
        force,moment=series('force'),series('moment')
    q=.5*rho*vel*vel
    data=[]
    for (_,fx,_,fz),(_,_,my,_) in zip(force,moment):
        down=-fz
        data.append(dict(zip(KEYS,(down/2-my/L,down/2+my/L,down,fx,fx/(q*area),fz/(q*area),my))))
    def mean(rows):return {k:fmean(r[k] for r in rows) for k in KEYS}
    values=mean(data[-100:])
    previous=mean(data[-200:-100])
    sd={k:stdev(r[k] for r in data[-100:]) for k in KEYS}
    db=res.values(tag)
    for key in KEYS:
        require(math.isclose(db[key],values[key],abs_tol=1e-6),tag+' '+key+' disagrees with PostgreSQL')
    variant=geo.get('variant') or {}
    params=variant.get('parameters',{})
    wing_sha=None
    if params:
        path=ASSEMBLIES/variant['assembly_id']
        checks=decode(path/'checks.json')
        for part in params:
            require(sha(path/(part+'.stl'))==checks['parts'][part]['stl_sha256'],'Invalid part STL '+part)
        wing_sha=sha(path/'rear_wing.stl')
        require(set(params)<=m['part_checks'].keys(),'Missing solver wall checks')
    return dict(tag=tag,profile=proof['profile'],archive_sha256=decode(res.path(tag)/'checksums.json')['case.zip'],
        source=geo['source_sha256'],body=geo['stl_sha256']['body'],wheels={k:geo['stl_sha256'][k] for k in ('fl','fr','rl','rr')},
        wing_sha256=wing_sha,area=area,wheelbase=L,variant=variant,params=params,values=values,sd=sd,
        drift={k:values[k]-previous[k] for k in KEYS},previous=previous,
        front_quarters=[fmean(row['front_down_N'] for row in data[900+i:925+i]) for i in range(0,100,25)],
        cells=m['cells'],concave=m['face_plane_diagnostic']['flagged'],pressure=m['median_residuals']['p'],
        failed_loads=[k for k,v in m['loads_pass'].items() if not v],residual_pass=m['residual_pass'],
        tracks=m['underbody_tracks'],wall_checks=m.get('part_checks',{}),solver_s=m['solver_s'])

def diff(a,b):
    return {k:b['values'][k]-a['values'][k] for k in KEYS}

def analyze(job_id):
    job=get('job',job_id)
    require(job['stage']=='completed' and job['step']==1000,'Job not complete '+job_id)
    candidate=job['run_id']
    wing=job['compare_to']
    base=res.summary(candidate)['variant']['baseline']
    A,B,C=runs=[raw_case(t) for t in (base,wing,candidate)]
    for field in ('profile','source','area','wheelbase','wheels'):
        require(A[field]==B[field]==C[field],'Inconsistent '+field)
    require(len({s['body'] for s in runs})==3,'Reused geometry')
    require(not A['params'] and set(B['params'])=={'rear_wing'},'Wrong baseline or wing')
    require(C['params']==normalize({**B['params'],'front_canard':{'side':'both','count':1}}),'Not the requested pair')
    require(C['wing_sha256']==B['wing_sha256'],'Wing mesh changed')
    for s in (B,C):
        require(s['variant']['original_body']==A['body'] and s['variant']['baseline']==base,'Inconsistent parent')
    require(C['variant']['mounts']['rear_wing']==B['variant']['mounts']['rear_wing'],'Different wing supports')
    require(len(C['wall_checks']['front_canard'])==2,'Cannot resolve both canards in solver mesh')
    D={k:diff(a,b) for k,a,b in [('BA',A,B),('CB',B,C),('CA',A,C)]}
    for key,x,y in [('BA',base,wing),('CB',wing,candidate),('CA',base,candidate)]:
        comp=res.compare(x,y)
        require(all(abs(D[key][k]-comp['delta'][k])<1.e-6 for k in KEYS),'Invalid comparison '+key)
    front='front_down_N'
    loss=-D['BA'][front]
    gain=D['CB'][front]
    require(loss>0,'The stock-to-wing axle loss is not positive')
    return dict(name=res.summary(base).get('vehicle_name') or 'Porsche Cayman S (987.2)',job_id=job_id,runs=runs,
                changes=D,loss=loss,gain=gain,recovery_pct=100*gain/loss,
                previous_gain=C['previous'][front]-B['previous'][front],
                gain_blocks=[c-b for c,b in zip(C['front_quarters'],B['front_quarters'])],
                extra_kW=D['CB']['drag_N']*.03)

def export(studies,out=OUTPUT):
    out.mkdir(parents=True,exist_ok=True)
    data=json.dumps(studies,ensure_ascii=False,allow_nan=False,indent=2)
    (out/'verified.json').write_text(data,encoding='utf8')
    with (out/'loads.csv').open('w',newline='',encoding='utf-8-sig') as fh:
        w=csv.writer(fh)
        w.writerow(['车型','方案或差值','算例','前轴下压力 N','后轴下压力 N','总下压力 N','阻力 N','Cd','Cl','俯仰力矩 N·m'])
        for car in studies:
            for name,r in zip(LABELS,car['runs']):
                w.writerow([car['name'],name,r['tag'],*[round(r['values'][k],7) for k in KEYS]])
            for key,row in car['changes'].items():
                w.writerow([car['name'],key[0]+' − '+key[1],'',*[round(row[k],7) for k in KEYS]])
    html=Path(__file__).with_name('wing_canard_report.html').read_text(encoding='utf8')
    (out/'index.html').write_text(html.replace('__STUDIES__',data.replace('<',r'\u003c')),encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('jobs',nargs='+')
    args=parser.parse_args()
    studies=[analyze(jid) for jid in args.jobs]
    export(studies)
    for car in studies:
        print(car['name'],car['recovery_pct'],car['changes']['CB'])
