"""Independently integrate two archived OpenFOAM runs and check the rendered A/B values.

Run from the project root with python -m tools.verify_vehicle_pair STOCK_RUN WING_RUN.
Reads existing vehicle archives only. No database, solver or third-party libraries required.
"""
import argparse
import hashlib
import json
import math
import re
from statistics import fmean, stdev
from zipfile import ZipFile
from app.spec import DATA,decode,sha

def loads(archive,kind):
    raw=archive.read('vehicle/postProcessing/loads/0/'+kind+'.dat')
    rows=[[float(s) for s in line.split()[:4]] for line in raw.splitlines() if line.strip() and not line.lstrip().startswith(b'#')]
    if [r[0] for r in rows]!=list(range(1,1001)):raise ValueError('Incorrect steps in '+kind)
    return rows

def integrate(tag):
    if not re.fullmatch(r'flow-[a-z0-9-]{6,40}',tag):raise ValueError('Invalid run ID')
    p=DATA/'vehicle-runs'/tag/'result'
    hashes=decode(p/'checksums.json')
    for name in ['case.zip','summary.json','geometry.zip']:
        if sha(p/name)!=hashes[name]:raise ValueError('Archive checksum mismatch '+tag+' '+name)
    m=decode(p/'summary.json')
    if m['case']!=tag or m['step_window']!=[901,1000] or m['yaw_deg']!=0:raise ValueError('Unexpected case conditions')
    with ZipFile(p/'case.zip') as z:
        geo=json.loads(z.read('vehicle/geometry.json'))
        for k,h in geo['stl_sha256'].items():
            if hashlib.sha256(z.read('vehicle/constant/triSurface/'+k+'.stl')).hexdigest()!=h:
                raise ValueError('Incorrect body or wheel STL')
        ctrl=z.read('vehicle/system/controlDict').decode()
        def scalar(name):
            return float(re.search(r'\b'+name+r'\s+([+\d.eE-]+)\s*;',ctrl)[1])
        speed,rho,area,length=map(scalar,['magUInf','rhoInf','Aref','lRef'])
        if (speed,rho,area,length)!=(30,1.2,geo['area_m2'],geo['wheelbase_m']):raise ValueError('Reference data mismatch')
        forces=loads(z,'force')
        moments=loads(z,'moment')
    q=.5*rho*speed**2
    rows=[]
    for (_,drag,_,fz),(_,_,my,_) in zip(forces,moments):
        d=-fz
        rows.append(dict(down_N=d,drag_N=drag,front_down_N=d/2-my/length,rear_down_N=d/2+my/length,
                         Cd=drag/(q*area),Cl=fz/(q*area),pitch_Nm=my))
    def mean(window):return {k:fmean(r[k] for r in window) for k in rows[0]}
    vals=mean(rows[-100:])
    previous=mean(rows[-200:-100])
    return dict(run_id=tag,sha256=hashes['case.zip'],vehicle_id=m['vehicle_id'],area_m2=area,wheelbase_m=length,
                body=geo['stl_sha256']['body'],wheels={n:geo['stl_sha256'][n] for n in geo['wheels']},
                original_body=geo.get('variant',{}).get('original_body'),source=geo['source_sha256'],
                mean=vals,sd={k:stdev(r[k] for r in rows[-100:]) for k in vals},
                drift={k:vals[k]-previous[k] for k in vals},cells=m['cells'],residual_pass=m['residual_pass'],
                loads_pass=m['loads_pass'],concave=m['face_plane_diagnostic']['flagged'],
                pressure_residual=m['median_residuals']['p'],part_checks=m.get('part_checks',{}))

def verify(stock,variant):
    a,b=integrate(stock),integrate(variant)
    for k in ['vehicle_id','source','area_m2','wheelbase_m','wheels']:
        if a[k]!=b[k]:raise ValueError('Mismatch in '+k)
    if a['body']==b['body'] or b['original_body']!=a['body']:raise ValueError('Modified body does not match source')
    delta={k:b['mean'][k]-v for k,v in a['mean'].items()}
    report=decode(DATA/'comparisons'/(stock+'--'+variant)/'compare.json')
    for key,fields in [('A',a['mean']),('B',b['mean']),('delta',delta)]:
        for name,value in fields.items():
            if not math.isclose(value,report[key][name],abs_tol=1.e-6,rel_tol=1.e-9):raise ValueError('Report mismatch '+key+' '+name)
    return dict(A=a,B=b,delta=delta,drag_power_delta_W=delta['drag_N']*30,
                window=[901,1000],speed_mps=30,angle_deg=0,engineering_release=False)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock')
    parser.add_argument('variant')
    args=parser.parse_args()
    print(json.dumps(verify(args.stock,args.variant),indent=2,allow_nan=False))
