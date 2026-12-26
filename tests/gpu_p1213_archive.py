"""P12/P13 read-only archive audit. No new CFD cases, sampling or training."""
from unittest.mock import patch
from time import perf_counter
import csv,math
from pathlib import Path
from app import database
from psycopg.conninfo import make_conninfo
from app import fleet,road_lab as lab
from app.store import ROOT,sql
from app.road_loads import Curve

def check():
    original=database.conninfo
    database.conninfo=lambda role:make_conninfo(original(role),options='-c timezone=UTC -c search_path=aero,public -c default_transaction_read_only=on')
    with sql() as c:assert c.execute('show transaction_read_only').fetchone()==('on',)
    rows=fleet.directory()
    folder=ROOT/'docs/v2'
    with (folder/'gpu-p11-p13-audit.csv').open(encoding='utf-8-sig') as f:
        versions={r['算例编号']:r for r in csv.DictReader(f)}
    assert set(versions)=={r['run_id'] for r in rows} and len(versions)==15
    out=[];gaps=[];nzero=unseen=0;loo=[]
    for r in rows:
        curve=Curve(rows,r)
        if r['run_id'] not in curve.ids[1:-1]:continue
        others=[x for x in curve.rows if x['run_id']!=r['run_id']]
        values,source,ids=Curve(others,others[0]).at(r['speed_kmh'])
        assert source=='coefficient' and r['run_id'] not in ids
        errors={k:abs(v-r['values'][k]) for k,v in zip(lab.KEYS,values)}
        loo.append(dict(held_out=r['run_id'],kmh=r['speed_kmh'],lower=ids[0],upper=ids[1],**errors))
    assert len(loo)==2
    with patch('app.gpu_archive.executable',side_effect=AssertionError('forbid extraction')):
        for r in rows:
            tag=r['run_id'];vid=r['vehicle_id'];version=versions[tag]
            assert version['车型编号']==vid and float(version['车速_kmh'])==r['speed_kmh']
            def run(k,hz=1600,backend='cuda'):
                return lab.response(vid,tag,scenario=k,backend=backend,hz=hz,settings=lab.Inputs().model_dump())
            for name in ['steady','brake','launch','bump','left']:
                t=perf_counter();a=run(name);ms=(perf_counter()-t)*1000
                if a['clearance']['backend']!='cuda':
                    print('CPU fallback in comparison, retry',tag,name,a['clearance']['reason'],flush=True)
                    import time
                    time.sleep(2)
                    t=perf_counter();a=run(name);ms=(perf_counter()-t)*1000
                b=run(name,3200)
                assert a['run_id']==tag and a['source']=='archive' and not a['submitted'] and not a['training_eligible']
                assert len(a['frames'])==241 and a['clearance']['step_count']==9601 and not a['clearance']['missing']
                assert a['quality']==r['quality'] and all(w['source']=='wall' and abs(sum(w['support_N'])-w['down_N'])<1.e-7 for w in a['wings'].values())
                initial=a['frames'][0];z=a['frames'][90]
                err=abs(sum(initial['normal_N'])-a['settings']['mass_kg']*9.81-initial['front_N']-initial['rear_N'])
                assert err<1.e-6
                diff=max(abs(a['values'][k]-r['values'][k]) for k in lab.KEYS)
                assert diff<1.e-6
                if name=='brake':assert z['pitch_deg']<initial['pitch_deg']
                if name=='launch':assert z['pitch_deg']>initial['pitch_deg']
                if name!='left':assert max(abs(f['roll_deg']) for f in a['frames'])<.001
                else:assert max(abs(f['roll_deg']) for f in a['frames'])>.01
                pins={f['step']:f for f in [*a['frames'],*a['keyframes'].values()]}
                zero=[e for e in a['timeline'] if e['kind']=='zero']
                missed=sum((e['start_step']+39)//40*40>=e['end_step'] for e in zero)
                if name in ('bump','left'):
                    key='双轮起伏' if name=='bump' else '左轮起伏'
                    assert len(zero)==int(version[key+'_按轮零载区间数']) and missed==int(version[key+'_未落在回放帧的区间数'])
                for e in zero:
                    w=e['wheel'];assert pins[e['start_step']]['normal_N'][w]==0
                    if e['end_step']<=9600:assert pins[e['end_step']]['normal_N'][w]>0
                nzero+=len(zero);unseen+=missed
                travel=abs(a['peak_travel_mm']-b['peak_travel_mm']);pitch=abs(a['max_pitch_deg']-b['max_pitch_deg'])
                end=[e for e in b['timeline'] if e['kind']=='zero']
                def edges(left,right):
                    if [x['wheel'] for x in left]!=[y['wheel'] for y in right]:return None
                    return max([0.]+[1000*abs(x[j]-y[j]) for x,y in zip(left,right) for j in ('start_s','end_s')])
                edge=edges(zero,end)
                final,fine=a,b
                if edge is None or any(0<w['min_N']<25 for w in a['corners']) or any(e['duration_ms']<6 for e in zero):
                    final=run(name,None);fine=run(name,12800)
                    assert [h['hz'] for h in final['refinement']]==[1600,3200,6400]
                late=[x for x in final['timeline'] if x['kind']=='zero']
                compare=edges(late,[x for x in fine['timeline'] if x['kind']=='zero'])
                dt=abs(final['peak_travel_mm']-fine['peak_travel_mm'])
                dp=abs(final['max_pitch_deg']-fine['max_pitch_deg'])
                checks=a['clearance']['checks']
                for c in checks:assert c['step'] in pins
                if name=='bump':
                    assert a['clearance']['backend']=='cuda',a['clearance']['reason']
                    tc=perf_counter();cpu=run(name,backend='cpu');tc=(perf_counter()-tc)*1000
                    for x,y in zip(checks,cpu['clearance']['checks'],strict=True):
                        assert x['key']==y['key'] and x['kind']==y['kind'] and abs(x['mm']-y['mm'])<=.5 and x['contact']==y['contact']
                        gaps.append(dict(run=tag,vehicle=vid,part=x['key'],kind=x['kind'],points=x['points'],time_s=x['time_s'],
                           backend=a['clearance']['backend'],gap_mm=x['mm'],cpu_mm=y['mm'],absolute_mm=abs(x['mm']-y['mm']),motion_ms=ms,cpu_ms=tc))
                out.append(dict(run=tag,vehicle=vid,kmh=a['speed_kmh'],scenario=name,quality=a['quality'],backend=a['clearance']['backend'],
                         replay_ms=round(ms,3),load_error_N=diff,balance_N=err,rolling_sources=' / '.join(x['basis'] for x in a['load_sections']),
                         intervals=len(zero),subframe_intervals=missed,min_body_mm=a['min_body_gap_mm'],min_part_mm=a['min_part_gap_mm'],
                         half_dt_pitch_deg=pitch,half_dt_travel_mm=travel,half_dt_zero_count=len(end),half_dt_edges_ms=edge,
                         raw_counts_equal=edge is not None,auto_hz=final['hz'],auto_zero=len(late),reference_hz=fine['hz'],
                         final_travel_mm=dt,final_pitch_deg=dp,final_edges_ms=compare,
                         numeric_ok=dt<=.5 and dp<=.05 and compare is not None))
            print(tag,ms,flush=True)
    assert nzero==86 and unseen==9
    for key,records in [('motion',out),('clearance',gaps),('heldout',loo)]:
        with (folder/('gpu-p1213-'+key+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    print(len(out),nzero,unseen,len(gaps),sum(r['numeric_ok'] for r in out),sum(r['auto_zero'] for r in out))
    assert len(out)==75 and all(r['numeric_ok'] for r in out)
if __name__=='__main__':check()

