"""Read-only checks on existing snapshots. No solve, geometry perturbation or queue writes."""
import gzip,unittest
from unittest.mock import patch
import numpy as np
from app import regions,chat_tools,fleet,store

class Regions(unittest.TestCase):
    def test_exact_clip(self):
        bounds=[(0,0,1),(0,1,-1),(1,0,1),(1,1,-1)]
        tri=[(-2,-2),(4,-2),(-2,4)]
        self.assertAlmostEqual(regions.clipped_area(tri,bounds),1.)
        self.assertAlmostEqual(regions.clipped_area(tri[::-1],bounds),1.)
        self.assertEqual(regions.clipped_area([(2,0),(2,2),(3,3)],bounds),0.)
        self.assertEqual(regions.clipped_area([(0,0),(1,0),(0,1)],bounds),.5)

    def test_shear_and_mask(self):
        w=np.zeros((5,12));w[:,8]=1;w[:,9]=[1,-1,.05,2,-1]
        w[3,6:9]=[1,0,0];w[4,0]=3
        tau,state=regions.shear(w,np.ones(5),540)
        np.testing.assert_equal(state,[1,3,2,0,0])
        self.assertAlmostEqual(tau[1],-1)

    def test_disallow_inconsistent(self):
        for a in ('cayman-qv8oi07i','flow-f825474d4bf846','../other'):
            with self.assertRaises(ValueError):regions.report('flow-gr86-001',a)
        self.assertRaises(ValueError,regions.binary,'../x')
        self.assertIn('region_report',chat_tools.READ)
        self.assertNotIn('region_report',chat_tools.CONFIRM)

    def test_dual(self):
        for a,b,wing in [('flow-gr86-001','flow-15d8d05b19544c',44.49),
                         ('cayman-qv8oi07i','cayman-l_k0qul9',35.04)]:
            d=regions.report(b,a)
            self.assertFalse(d['submitted'] or d['training_eligible'] or d['engineering_release'])
            self.assertAlmostEqual(sum(x['delta']['drag_N'] for x in d['rows']),d['delta_N'],6)
            self.assertEqual(d['rows'][0]['key'],'rear_wing')
            self.assertIsNone(d['rows'][0]['a'])
            self.assertAlmostEqual(d['rows'][0]['delta']['drag_N'],wing,2)
            inv=regions.report(a,b)
            self.assertAlmostEqual(inv['delta_N'],-d['delta_N'])
            self.assertAlmostEqual(inv['rows'][-1]['delta']['drag_N'],-wing,2)
            self.assertIn('尾翼',chat_tools.summary('region_report',d))
            self.assertIn('wake',chat_tools.brief('region_report',d))
            state={};chat_tools.apply_result({},state,'region_report',{},d)
            self.assertEqual([v['run_id'] for v in state['citations']],[a,b])
            self.assertNotEqual(d['candidate']['drag_N'],d['candidate']['mean_drag_N'])

    def test_binary(self):
        d=regions.report('flow-15d8d05b19544c')['candidate']
        raw=gzip.decompress(regions.binary(d['field_id']))
        version,n,m=map(int,np.frombuffer(raw,dtype='<u4',count=3))
        self.assertEqual(version,1);self.assertEqual(len(raw),12+4*(n*14+m*15))
        t=np.frombuffer(raw,dtype='<f4',offset=12,count=n*14).reshape(-1,14)
        u=np.frombuffer(raw,dtype='<f4',offset=12+n*56).reshape(-1,15)
        self.assertTrue(np.isfinite(t).all() and np.isfinite(u).all())
        self.assertEqual(set(t[:,9]),set(range(len(d['regions']))))
        self.assertEqual(set(t[:,13]),{0,1,2,3})
        self.assertAlmostEqual(float(u[u[:,0]<0,7].mean()),.001,6)
        self.assertTrue(np.any(u[:,3]<0))
        self.assertEqual(len(np.unique(u[:,0])),6)

    def test_published_coverage(self):
        records=fleet.directory()
        self.assertTrue(records)
        with patch.object(regions,'extract',side_effect=AssertionError('expected archived derived field')):
            for s in records:
                with self.subTest(case=s['run_id']):
                    r=regions.analyse(s)
                    self.assertLess(r['closure_N'],1e-4)
                    self.assertEqual(r['faces'],sum(x['faces'] for x in r['regions']))
                    self.assertAlmostEqual(sum(x['Cd'] for x in r['regions']),r['drag_N']/(r['q_Pa']*r['area_m2']),6)
                    self.assertEqual(r['end_step'],1000)
                    self.assertEqual(len(r['wake']),6)
                    for x in r['regions']:
                        self.assertAlmostEqual(x['pressure_N']+x['viscous_N'],x['drag_N'])
                        self.assertLessEqual(x['reverse_m2'],x['eligible_m2'])
                    for x in r['wake']:
                        self.assertLessEqual(x['reverse_m2'],x['low_m2'])
                        self.assertLessEqual(x['low_m2'],x['area_m2']+1e-8)
                        self.assertAlmostEqual(x['coverage'],1.,delta=.01)
