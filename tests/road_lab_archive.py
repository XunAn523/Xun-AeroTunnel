"""Read the published fleet, never queue a solver or create a field."""
import csv,time,math
from unittest.mock import patch
from pathlib import Path
from app import road_lab as lab,fleet
from app.store import ROOT,sql

def audit():
    rows=[];cases=fleet.directory()
    if not cases:raise RuntimeError('No snapshots')
    with patch('app.gpu_archive.executable',side_effect=AssertionError('no extraction')):
        for r in cases:
            vid=r['vehicle_id'];tag=r['run_id']
            p=lab.preview(vid,tag)
            assert p['run_id']==tag and p['source']=='archive' and p['quality']==r['quality']
            error=max(abs(p['values'][key]-r['values'][key]) for key in lab.KEYS)
            assert error<1.e-8
            for key,v in p['wings'].items():
                assert v['source']=='wall' and v['valid_small_deflection']
                assert abs(sum(v['support_N'])-v['down_N'])<1e-8
            print(tag,len(p['wings']),p['delta'] is not None,flush=True)
            for scenario in ('steady','brake','launch','bump','left'):
                start=time.perf_counter()
                x=lab.response(vid,tag,scenario=scenario)
                elapsed=(time.perf_counter()-start)*1000
                assert not x['submitted'] and not x['training_eligible'] and len(x['frames'])==241
                assert (x['min_part_gap_mm'] is not None)==bool(r['parameters'])
                z=x['frames'][0];last=x['frames'][-1]
                assert all(all(math.isfinite(f[k]) for k in ['pitch_deg','roll_deg','gap_mm','h_mm','kmh']) for f in x['frames'])
                balance=abs(sum(z['normal_N'])-(x['settings']['mass_kg']*9.81+z['front_N']+z['rear_N']))
                assert balance<1e-6
                if scenario=='steady':assert abs(last['pitch_deg']-z['pitch_deg'])<1e-7
                middle=x['frames'][90]
                if scenario=='brake':assert z['kmh']>last['kmh'] and middle['pitch_deg']<z['pitch_deg']
                if scenario=='launch':assert z['kmh']<last['kmh'] and middle['pitch_deg']>z['pitch_deg']
                if scenario=='left':assert max(abs(f['roll_deg']) for f in x['frames'])>.01
                if scenario=='bump':assert max(abs(f['roll_deg']) for f in x['frames'])<.001
                rows.append(dict(run=tag,vehicle=vid,scenario=scenario,quality=x['quality'],source=x['source'],ms=elapsed,
                    archive_max_N=error,static_balance_N=balance,peak_travel_mm=x['peak_travel_mm'],min_body_gap_mm=x['min_body_gap_mm'],
                    max_pitch_deg=x['max_pitch_deg'],min_tyre_N=x['min_tyre_load_N'],warnings=' / '.join(x['events']),
                    part_gap_mm=x['min_part_gap_mm'],wing_count=len(x['wings']),peak_bending_mm=max((v['peak_mm'] for v in x['wings'].values()),default=None)))
    with (ROOT/'docs/v2/p910-physics.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('PASS',len(rows))
if __name__=='__main__':audit()
