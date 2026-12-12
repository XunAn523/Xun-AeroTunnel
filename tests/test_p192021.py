"""Read existing CFD records, create trial jobs only inside a forced rollback."""
from app import performance as p,device,store,pgstore,speed,chat_tools
from unittest.mock import patch
import contextlib,unittest

class PerformanceTest(unittest.TestCase):
    def test_interpolation(self):
        def a(v,z,group='v'):
            return p.anchor(v,str(v),group,dict(front_down_N=z,rear_down_N=3*z,drag_N=v,pitch_Nm=5))
        series=[a(100,100),a(200,800)]
        self.assertEqual(p.sample(series,150)['values']['front_down_N'],337.5)
        self.assertEqual(p.sample(series,150)['values']['balance_pct'],25.)
        self.assertEqual(p.sample(series,150,True)['values']['front_down_N'],450.)
        self.assertEqual(p.sample(series,50)['values']['front_down_N'],25.)
        self.assertIsNone(p.sample(series,50,True)['values'])
        self.assertIsNone(p.sample(series,150,False,False)['values'])
        self.assertEqual(p.sample(series,0)['values']['down_N'],0)
        self.assertEqual(p.sample([a(0,120),a(100,200)],0,True)['values']['down_N'],480)
        self.assertIsNone(p.sample([a(0,120),a(100,200,'other')],50,True)['values'])
        self.assertEqual(p.sample([a(100,100),a(200,800,'other')],150)['kind'],'square')
        self.assertIsNone(p.sample([a(100,-100)],100)['values']['balance_pct'])
    def test_fleet(self):
        for vid in ['gr86-zn8','cayman-987-2']:
            d=p.options(vid)
            rows=p.curve(vid,[60,90,100,108,120,150],{})['rows']
            self.assertTrue(rows[3]['b']['warning'])
            self.assertEqual(rows[3]['b']['kind'],'cfd')
            if vid=='cayman-987-2':
                self.assertEqual(rows[2]['b']['kind'],'coefficient')
                self.assertAlmostEqual(rows[2]['b']['values']['down_N'],-292.25,2)
            wing=next(x['parts'] for x in d['runs'] if x['name']=='尾翼')
            r=p.curve(vid,[108,120],wing)['rows']
            self.assertEqual(r[0]['b']['kind'],'cfd')
            self.assertEqual(r[1]['b']['kind'],'square')
            if vid=='gr86-zn8':
                self.assertAlmostEqual(r[0]['delta']['front_down_N'],-36.91,2)
                self.assertIsNone(r[0]['a']['values']['balance_pct'])
                self.assertTrue(0<r[0]['b']['values']['balance_pct']<100)
            out=p.curve(vid,[108],wing,['rear_wing'])
            self.assertEqual(out['rows'][0]['delta']['down_N'],0)
        self.assertEqual(p.plan('cayman-987-2',[60,90,108,120,150],{})['counts']['cached'],5)
    def test_proof(self):
        proofs=p.options('gr86-zn8')['proofs']
        if not proofs:self.skipTest('Local proof not available')
        pid=proofs[0]['id']
        d=p.curve('gr86-zn8',[0,72,108],{},proof_id=pid)['rows']
        self.assertAlmostEqual(d[1]['delta']['down_N'],59.25776,4)
        self.assertEqual(d[1]['a']['kind'],'proof')
        self.assertIsNone(d[1]['b']['values']['electric_W'])
        self.assertIsNone(d[0]['b']['values'])
        self.assertIsNone(d[2]['delta'])
        self.assertRaises(ValueError,p.curve,'cayman-987-2',[72],{},proof_id=pid)
    def test_invalid(self):
        for v in [[],[241],[5.44],[float('nan')],[-1]]:
            self.assertRaises(ValueError,p.points,v,240,320)
        for args in [dict(act={'parts':{}}),dict(act={},ref_state='bad'),dict(act={},backend='ogl'),dict(act={},submit=True),dict(act={},disabled=['rear_wing'])]:
            self.assertRaises(ValueError,p.plan,'gr86-zn8',[100],{},**args)
        self.assertRaises(ValueError,p.plan,'gr86-zn8',[0],{})
        self.assertRaises(ValueError,p.plan,'gr86-zn8',[201],{},act={})
        self.assertIn('performance_submit',chat_tools.CONFIRM)
        self.assertTrue({'performance_plan','performance_curve','performance_options','performance_batch'}<=chat_tools.READ)
    def test_joint(self):
        for v in ('gr86-zn8','cayman-987-2'):
            result=p.plan(v,[0,72,108],{'rear_wing':{},'front_canard':{}},act=dict(state='both'),ref_state='off')
            self.assertEqual(result['total'],6)
            self.assertEqual(result['cells'][0],result['cells'][1])
            self.assertTrue(result['cells'][0]>100000)
            self.assertFalse(result['submitted'])
    def test_queue(self):
        # Every path to a connection must share the same transaction.
        with store.sql() as c,c.transaction(force_rollback=True),contextlib.ExitStack() as stack:
            for mod in (p,pgstore,store,device,speed):
                stack.enter_context(patch.object(mod,'sql',side_effect=lambda *a,**kw:contextlib.nullcontext(c)))
            kw=dict(vid='gr86-zn8',speeds=[72,72,0],parts={},act={'jet_pa':1501},ref_state='off')
            plan=p.plan(**kw)
            token=store.uid('contract')
            self.assertEqual(plan['total'],4)
            self.assertRaisesRegex(ValueError,'预检',p.plan,**kw,expected='wrong',submit=True,key=token)
            go=lambda key:p.plan(**kw,expected=plan['plan_id'],submit=True,key=key)
            first=go(token)
            self.assertEqual(first['batch_id'],go(token)['batch_id'])
            self.assertEqual(go(token+'a')['counts']['shared'],4)
            rows=p.batch_detail(first['batch_id'])
            self.assertEqual(len(set(x['job_id'] for x in rows['jobs'])),4)
            self.assertEqual(rows['done'],0)
            self.assertEqual(c.execute('select count(*) from case_catalog').fetchone()[0],15)
            self.assertTrue(all(store.get('job',x['job_id'],c)['stage']=='queued' for x in rows['jobs']))
            # Feed two deterministic synthetic points for each state to the rolled-back
            # records only. Exercise SQL retrieval, operating range and cache isolation.
            for point in rows['jobs']:
                jid=point['job_id']
                job=store.get('job',jid,c)
                scale=point['speed_kmh']+10*point['index']
                values=dict(front_down_N=scale,rear_down_N=2*scale,down_N=3*scale,drag_N=scale/2,pitch_Nm=0)
                store.put('device_result',jid,dict(geometry_sha=speed.car_spec('gr86-zn8')[1]['stl_sha256']['body'],
                           values=values,fluid_W=scale,electric_W=None),c)
                job.update(stage='completed',step=240)
                store.put('job',jid,job,c)
            replay=p.curve('gr86-zn8',[0,36,72,120],{},act=kw['act'],ref_state='off')
            self.assertEqual(replay['rows'][1]['b']['kind'],'linear')
            self.assertEqual(replay['rows'][1]['delta']['down_N'],30)
            self.assertIsNone(replay['rows'][3]['b']['values'])
            self.assertIsNone(p.curve('gr86-zn8',[72],{},act={'jet_pa':1601})['rows'][0]['b']['values'])
            self.assertEqual(p.batch_detail(first['batch_id'])['done'],4)
            self.assertEqual(p.plan(**kw)['counts']['cached'],4)
            passive=dict(vid='cayman-987-2',speeds=[60,108,135.3],parts={})
            r=p.plan(**passive)
            submitted=p.plan(**passive,expected=r['plan_id'],submit=True,key=token+'b')
            self.assertTrue(submitted['study_id'])
            self.assertEqual(submitted['counts']['cached'],2)
