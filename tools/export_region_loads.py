"""Export verification readings for every archived car and compatible A/B pair."""
from pathlib import Path
import csv
from itertools import combinations
from unittest.mock import patch
from app import regions, fleet, diagnostics, region_loads as loads

def export(path):
    cases=fleet.directory()
    records=[]
    errors={}
    def add(a,b,kind,key,name,r,mean):
        meta=[a,b['run_id'],b['name'],b['speed_kmh'],b['end_step'],b['quality'],kind,key,name]
        records.append([*meta,*[r.get(k) for k in values],*[mean.get(k) for k in window]])
    values=[*loads.TOTAL,'efficiency','incremental_efficiency','tradeoff','balance_pct','balance_effect_pp','front_gain_pct']
    window=['down_N','drag_N','front_down_N','rear_down_N']
    header=['reference','run_id','vehicle_scheme','speed_kmh','step','quality','kind','zone','label',*values,
            *['mean_'+k for k in window]]
    pairs=0
    with patch.object(regions,'extract',side_effect=RuntimeError('Post-process published cases first')):
        for case in cases:
            b=regions.analyse(case)
            for k,e in b['load_errors'].items():errors[k]=max(errors.get(k,0),e)
            add('',b,'absolute','vehicle','整车',b,b['mean_loads'])
            for r in b['regions']:add('',b,'absolute',r['key'],r['name'],r,{})
        # Order by number of components and ID. Each compatible unordered pair appears once.
        for a,b in combinations(sorted(cases,key=lambda r:(len(r['parameters'] or {}),r['run_id'])),2):
            if diagnostics.reason(a,b):continue
            d=regions.report(b['run_id'],a['run_id'])
            pairs+=1
            add(a['run_id'],d['candidate'],'B-A','vehicle','整车',d['delta_loads'],d['mean_loads'])
            for r in d['rows']:
                add(a['run_id'],d['candidate'],'B-A',r['key'],r['name'],r['delta'],{})
    with Path(path).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(header)
        for row in records:w.writerow([round(x,9) if isinstance(x,float) else x for x in row])
    print(len(cases),'cases,',pairs,'pairs,',len(records),'rows')
    print(errors)

if __name__=='__main__':
    export('docs/v2/efficiency-evidence.csv')
