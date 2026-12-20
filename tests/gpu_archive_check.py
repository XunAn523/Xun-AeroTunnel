"""Read-only validation. Run with AERO_V2=live python -m tests.gpu_archive_check."""
from app import gpu_post as post, gpu_archive as archive,store
import csv,statistics,sys,time
import numpy as np

def validate():
    cases=archive.fleet.directory()
    refs={(x['run_id'],x['field_id']):x for x in store.all_of('region_field')}
    results=[]
    for r in cases:
        start=time.perf_counter()
        meta,w,ids=archive.read(r)
        _,raw=archive.read(r,True)
        volume=np.frombuffer(raw,'<f4').reshape(-1,6)
        assert np.isfinite(volume).all() and np.all(volume[volume[:,3]==0]==0)
        assert volume[:,4].max()>0 and volume[:,5].max()>0
        args=w,ids,r['dynamic_pressure_Pa'],len(meta['zones'])
        base=post.cpu(*args)
        check=post.cuda(*args)
        assert abs(check-base).max()<1.e-7
        times=[[],[]]
        for j in range(8):
            for k in (j%2,1-j%2):
                t=time.perf_counter()
                actual=(post.cpu,post.cuda)[k](*args)
                times[k].append(1000*(time.perf_counter()-t))
                np.testing.assert_allclose(actual,base,atol=1e-7,rtol=0)
        cpu,gpu=map(statistics.median,times)
        item=post.calculate(r,'cuda')
        assert item['backend']=='cuda',item['reason']
        previous=[x for (run,key),x in refs.items() if run==r['run_id'] and x.get('load_artifact') and x.get('faces')==len(w)]
        if not previous:raise ValueError('缺少历史分区参照 '+r['run_id'])
        prev,=previous
        assert prev
        lookup={s['key']:s for s in prev['regions']}
        assert set(lookup)==set(meta['zones'])
        err=max(abs(row[k]-lookup[row['key']][k]) for row in item['regions'] for k in (*post.KEYS,'front_down_N','rear_down_N','Cd','Cl'))
        assert err<1e-7,err
        row=dict(run=r['run_id'],vehicle=r['vehicle_id'],kmh=r['speed_kmh'],faces=len(w),cpu_ms=round(cpu,4),
                 cuda_ms=round(gpu,4),ratio=round(cpu/gpu,3),max_region_abs=err,force_gap_N=item['closure_N'],
                 moment_gap_Nm=item['closure_Nm'],valid_voxels=int(volume[:,3].sum()),quality=r['quality'])
        print(row,flush=True)
        results.append(row)
    with (store.ROOT/'docs/v2/gpu-post.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]));writer.writeheader();writer.writerows(results)

if __name__=='__main__':validate()
