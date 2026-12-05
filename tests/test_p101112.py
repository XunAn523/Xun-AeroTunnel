"""Run against the local service data, never submit or edit real jobs."""
import unittest,base64,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
import numpy as np
from app import center,engineering,custom,objects,spec,speed,chat_tools
from app.store import sql,PG

class QueueTests(unittest.TestCase):
    def test_hold_and_promote(self):
        row=dict(stage='queued',job_id='test')
        with patch.object(center,'once',side_effect=lambda k,p,f:f(None)),patch.object(center,'get',return_value=row),patch.object(center,'put') as writes:
            for action,held in [('hold',True),('resume',False),('promote',False),('normal',False)]:
                result=center.control('test',action)
                self.assertEqual(result['queue_hold'],held)
                self.assertEqual(bool(result['priority']),action=='promote')
            row.update(stage='solving')
            with self.assertRaises(ValueError):center.control('test','hold')
            self.assertEqual(writes.call_count,4)

    def test_dependency_after_retry(self):
        jobs=[('modified',dict(base_point='stale',study_id='study',kmh10=900,priority=1)),('held',dict(queue_hold=True)),('batch',dict(speed_paused=True)),('stock',{})]
        study={'points':[dict(index=0,kmh10=900,job_id='replaced')]}
        base={'stage':'failed'}
        def lookup(kind,key,*args):return {'study':study,'replaced':base}[key]
        with patch.object(center,'waiting',return_value=jobs),patch.object(center,'get',side_effect=lookup):
            self.assertEqual(center.head(None)[0],'stock')
            base['stage']='completed'
            self.assertEqual(center.head(None,True)[0],'modified')
            jobs[0][1]['cancel']=True
            self.assertEqual(center.head(None)[0],'stock')

    def test_permissions(self):
        self.assertTrue({'engineering_report','engineering_cases','pressure_compare','task_center','custom_part_list'}<=chat_tools.READ)
        self.assertTrue({'job_control','custom_part_import'}<=chat_tools.CONFIRM)

class CustomTests(unittest.TestCase):
    def setUp(self):
        self.asset={'artifact_id':'file-'+'1'*32,'sha256':'2'*64}
    def test_normalize_and_instances(self):
        p={'custom_stl':self.asset,'front_canard':{}}
        self.assertEqual(spec.from_instances(spec.instances(p,['custom_stl'])),(spec.normalize(p),['custom_stl']))
        for field,value in [('up','-X'),('sha256','../body'),('scale_pct',0),('units','yard'),('artifact_id','file-0')]:
            with self.assertRaises(ValueError):spec.normalize({'custom_stl':{**self.asset,field:value}})
        new={'custom_stl':{**self.asset,'gap_mm':100},'front_canard':{}}
        self.assertNotEqual(spec.assembly_id(new),spec.assembly_id(p))
    def test_invalid_file(self):
        with self.assertRaises(ValueError):custom.inspect(b'zero'*25)
    def test_library_isolated(self):
        raw=(spec.ASSEMBLIES/'asm-1113a079becd7725/rear_wing.stl').read_bytes()
        aid=self.asset['artifact_id'];h=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as folder,patch.object(custom,'DATA',Path(folder)),patch.object(objects,'register',return_value=aid),patch.object(objects,'info',return_value=(h,'wing.stl','custom_part',len(raw))),patch.object(objects,'read',return_value=raw),patch.object(custom,'put',side_effect=lambda kind,key,value:value):
            item=custom.register(raw,'wing.stl')
            self.assertTrue(item['watertight'])
            with patch.object(custom,'get',return_value=item):
                with self.assertRaises(ValueError):custom.ensure(self.asset)
                custom.ensure(dict(self.asset,sha256=h))
                self.assertEqual((Path(folder)/'custom-parts'/(h+'.stl')).read_bytes(),raw)
    def test_recipe_existing(self):
        self.assertEqual(speed.speed_recipe(),'5cf8a14c9beb380515600cf38c740b058fabdcfac5291e2d6597b4df0b06d02d')

@unittest.skipUnless(PG,'local service required')
class ReadOnlyTests(unittest.TestCase):
    def test_compatible(self):
        for a,b in [('cayman-qv8oi07i','cayman-dpnz8f04'),('flow-gr86-001','flow-36db9e0dc36e4e')]:
            r=engineering.report(a,b,True);p=r['pressure']
            self.assertTrue(r['quality_warning']);self.assertFalse(r['engineering_release'])
            self.assertTrue(.9<p['regions']['整车']['coverage']<1)
            self.assertAlmostEqual(p['regions']['整车']['mean_dcp']*540,p['regions']['整车']['mean_dp_Pa'])
            v=np.frombuffer(base64.b64decode(p['field']),'<f4')
            self.assertEqual(len(v),p['vertices']);self.assertEqual(np.isfinite(v).sum(),p['matched_vertices'])
            self.assertGreater(r['delta']['drag_N'],0)
            self.assertNotIn('field',engineering.report(a,b)['pressure'])
    def test_blocked(self):
        for b in ['flow-gr86-001','flow-65c52107ce084c']:
            r=engineering.report('cayman-qv8oi07i',b)
            self.assertTrue(r['reason'])
            self.assertIsNone(r['pressure']);self.assertIsNone(r['delta'])
        for b in ['unknown','cayman-qv8oi07i']:
            with self.assertRaises(ValueError):engineering.report('cayman-qv8oi07i',b)
    def test_history(self):
        s=center.snapshot()
        self.assertEqual(sum(s['counts'].values()),len(s['items']))
        item=next(r for r in s['items'] if r['job_id']=='flow-15d8d05b19544c')
        phases=[x['stage'] for x in item['timeline']]
        self.assertLess(phases.index('mesh_check'),phases.index('solving'))
        self.assertNotIn('ingest',phases)

if __name__=='__main__':unittest.main()
