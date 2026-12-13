"""Use saved fields only. No CFD jobs, new designs or training samples."""
import unittest, gzip
from unittest.mock import patch
import numpy as np
from app import regions, region_loads as loads, fleet, chat_tools

GR='flow-gr86-001'
WING='flow-36db9e0dc36e4e'
KIT='flow-15d8d05b19544c'
CS='cayman-qv8oi07i'
CSKIT='cayman-l_k0qul9'

class Loads(unittest.TestCase):
    def test_moment_and_area(self):
        # Downward force applied on front axle plus drag at one metre height.
        w=np.zeros((1,13))
        w[0,[1,2,3,5,9,11,12]]=[2,3,-1,1,1,1,-11]
        l=loads.face_loads(w)
        q=loads.integrals(l,2,100,10,4)
        self.assertEqual((q['down_N'],q['pitch_Nm'],q['front_down_N'],q['rear_down_N']),(10,-6,8,2))
        self.assertEqual((q['height_transfer_N'],q['drag_W'],q['Cl'],q['efficiency']),(2,40,-.1,2.5))
        raw=gzip.decompress(loads.local_field(w,l,np.array([2.])))
        np.testing.assert_equal(np.frombuffer(raw,dtype='<f4').reshape(2,3),[[5.5,-.5,-3]]*2)

    def test_ratios(self):
        for drag in (-12,0,.999):
            self.assertIsNone(loads.measures(8,drag))
        self.assertEqual(loads.measures(-4,1),-4)
        for f,r in [(0,0),(-1,22),(50,-1),(.01,.05)]:
            self.assertIsNone(loads.share(f,r))
        self.assertEqual(loads.share(30,70),30)
        self.assertEqual(loads.tradeoff(4,-8),'增载减阻')
        self.assertEqual(loads.tradeoff(-4,8),'减载增阻')

    def test_all_published(self):
        cases=fleet.directory()
        self.assertTrue(cases)
        with patch.object(regions,'extract',side_effect=AssertionError('derived fields required')):
            for case in cases:
                with self.subTest(run_id=case['run_id']):
                    b=regions.analyse(case)
                    for k in loads.TOTAL:
                        self.assertAlmostEqual(sum(t[k] for t in b['regions']),b[k],delta=.0001)
                    for t in [b,*b['regions']]:
                        self.assertAlmostEqual(t['down_N'],t['pressure_down_N']+t['viscous_down_N'])
                        self.assertAlmostEqual(t['down_N'],t['front_down_N']+t['rear_down_N'])
                        self.assertAlmostEqual(t['pitch_Nm'],(t['rear_down_N']-t['front_down_N'])*b['wheelbase_m']/2)
                        self.assertAlmostEqual(t['drag_W'],t['drag_N']*case['speed_mps'])
                    self.assertLess(max(b['load_errors'].values()),1e-4)
                    self.assertLess(b['load_errors']['db_Cl'],1e-7)

    def test_single_and_binary(self):
        single=regions.report(GR)
        self.assertIsNone(single['delta_loads'])
        self.assertIsNone(single['candidate']['balance_pct'])
        b=single['candidate']
        key=b['field_id']
        n=int(np.frombuffer(gzip.decompress(regions.binary(key)),dtype='<u4',count=3)[1])
        arr=np.frombuffer(gzip.decompress(regions.binary(key,vertical=True)),dtype='<f4').reshape(n,3)
        self.assertTrue(np.isfinite(arr).all())
        self.assertTrue(np.all((arr.min(axis=0)<0)&(arr.max(axis=0)>0)))

    def test_pair_marginal(self):
        d=regions.report(KIT,WING)
        z=d['delta_loads']
        self.assertAlmostEqual(z['balance_effect_pp'],8.68,2)
        self.assertAlmostEqual(sum(s['delta']['balance_effect_pp'] for s in d['rows']),z['balance_effect_pp'])
        self.assertIsNone(z['front_gain_pct'])
        self.assertIn('rear_down_N',d['opposite_sign'])
        self.assertGreater(d['mean_loads']['rear_down_N'],0)
        self.assertLess(z['rear_down_N'],0)
        self.assertIn('balance_effect_pp',chat_tools.brief('region_report',d)['delta'])
        self.assertIn('前轴占比贡献',chat_tools.summary('region_report',d))
        self.assertFalse(d['submitted'] or d['training_eligible'])
        with self.assertRaises(ValueError):
            loads.compare(d['reference'],d['candidate'],d['rows'][1:])

    def test_dual_stock(self):
        for a,b,net,front,ratio in [(GR,KIT,202.58,5.74,2.99),(CS,CSKIT,191.10,-10.59,3.92)]:
            d=regions.report(b,a)
            z=d['delta_loads']
            self.assertAlmostEqual(z['front_down_N'],front,2)
            self.assertAlmostEqual(z['down_N'],net,2)
            self.assertAlmostEqual(z['incremental_efficiency'],ratio,2)
            self.assertIsNone(z['balance_effect_pp'])
            rev=regions.report(a,b)
            self.assertIsNone(rev['delta_loads']['incremental_efficiency'])
            for k in loads.TOTAL:
                self.assertAlmostEqual(sum(t['delta'][k] for t in d['rows']),z[k],5)
                self.assertAlmostEqual(rev['delta_loads'][k],-z[k],5)
            wing=next(t for t in d['rows'] if t['key']=='rear_wing')
            self.assertIsNone(wing['a'])
            self.assertLess(wing['delta']['front_down_N'],0)
            self.assertGreater(wing['delta']['rear_down_N'],wing['delta']['down_N'])
            self.assertTrue(all(t['delta']['balance_effect_pp'] is None for t in d['rows']))
        self.assertIn('drag_N',regions.report(CSKIT,'cayman-dpnz8f04')['opposite_sign'])
