"""Read-only validation of paired P4 continuations. Nothing here submits a solve."""
import json,math
from app.spec import ROOT

ENGINES=('cpu','amgx','ogl','petsc')

def evidence(lab):
    doc=json.loads((lab/'p4/qualified.json').read_text(encoding='utf8'))
    catalog=doc['catalog']
    if doc['version']!=1 or doc['ranks']!=12 or not isinstance(catalog,dict) or not catalog:
        raise ValueError('Bad P4 profile')
    primary={(tag,e) for tag in catalog for e in ENGINES}
    groups={}
    for r in doc['results']:
        key=(r['steps'],r['run'])
        if (catalog[r['run']]!=r['vehicle'] or not r['vehicle'] or r['ranks']!=12
                or r['steps'] not in (10,100) or not math.isfinite(r['seconds']) or r['seconds']<=0
                or not math.isfinite(r['next_exec_s']) or r['next_exec_s']<=0
                or type(r['passed']) is not bool or type(r['steps_passed']) is not bool):
            raise ValueError('Bad P4 measurement')
        pair=groups.setdefault(key,{})
        if r['backend'] in pair:raise ValueError('Duplicate P4 result')
        pair[r['backend']]=r
        if r['steps']==10:primary.remove((r['run'],r['backend']))
    if primary:raise ValueError('Incomplete P4 benchmark')
    for (steps,tag),pair in groups.items():
        if 'cpu' not in pair or len(pair)<2 or not set(pair)<=set(ENGINES):
            raise ValueError('Unpaired P4 result')
        cpu=groups[10,tag]['cpu']
        if any(r[k]!=cpu[k] for r in pair.values() for k in ('partition','sha','model','kmh','parts','cells')):
            raise ValueError('P4 state mismatch')
    return doc

def current(engine,lab,libs,signature):
    adapter='amgx_solver.py' if engine=='amgx' else 'gpu_solver.py'
    hashes=dict(adapter=signature(ROOT/'tools'/adapter),env=signature(lab/'env'))
    if engine!='cpu':hashes['plugin']=signature(lab/'lib'/libs[engine])
    if engine=='amgx':hashes['runtime']=signature(lab/'amgx/lib/libamgxsh.so')
    return hashes

def validate(engine,doc,lab,libs,signature):
    hashes=current(engine,lab,libs,signature)
    if doc['profiles'][engine]!=hashes:raise ValueError('P4 binary changed')
    rows=[r for r in doc['results'] if r['backend']==engine]
    if not rows or not all(r['passed'] for r in rows):
        raise ValueError('P4 mean force tolerance exceeded')
    return hashes

def comparisons(doc,options,lab,libs,signature):
    available=set()
    for e in options:
        try:
            if current(e,lab,libs,signature)==doc['profiles'][e]:available.add(e)
        except (KeyError,ValueError,OSError):continue
    if 'cpu' not in available:return []
    keys=('backend','vehicle','model','run','kmh','parts','steps','seconds','next_exec_s','passed','steps_passed',
          'max_delta_N','max_step_N','delta_Cd','delta_drag_N','delta_front_N','delta_rear_N','iterations')
    return [{k:r[k] for k in keys} for r in doc['results'] if r['backend'] in available]
