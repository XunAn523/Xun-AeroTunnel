"""Integration checks using actual vehicle metadata. No CFD jobs are submitted."""
import unittest
from unittest.mock import patch
from app import store
if store.PG:
    from app import agent, fit_jobs, results, vehicles, retrieval, publication
    from app.spec import BASE,ASSEMBLIES,decode,fitted_id,normalize,assembly_id

@unittest.skipUnless(store.PG,'Local V2 stack required')
class FitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.car=next((x for x in vehicles.vehicle_list()['items'] if x['vehicle_id']==vehicles.GR),None)
        if not cls.car or not cls.car['baseline_id']:raise unittest.SkipTest('GR86 stock result required')
        cls.base=cls.car['baseline_id']
        cls.source=vehicles.lookup(vehicles.GR)['geometry']['stl_sha256']['body']
        cls.parts={'rear_wing':{}}
        cls.wing=fitted_id(vehicles.GR,cls.source,cls.parts,cls.base)
        cls.ctx=dict(vehicle_id=vehicles.GR,run_id=cls.base,baseline=cls.base,active_revision_id='')
    def test_identity(self):
        self.assertNotEqual(self.wing,assembly_id(self.parts))
        self.assertNotEqual(self.wing,fitted_id('other-car',self.source,self.parts,self.base))
        self.assertNotEqual(self.wing,fitted_id(vehicles.GR,self.source,self.parts,'previous'))
        self.assertNotEqual(self.wing,fitted_id(vehicles.GR,self.source,{'rear_wing':{'geometric_angle_deg':8}},self.base))
    def test_invalid(self):
        with self.assertRaisesRegex(ValueError,'同车型'):fit_jobs.configuration_apply(vehicles.GR,self.parts,reference=BASE,preview=True)
        with self.assertRaisesRegex(ValueError,'停用'):fit_jobs.configuration_apply(vehicles.GR,{},['rear_wing'],preview=True)
        with self.assertRaisesRegex(ValueError,'超出'):fit_jobs.configuration_apply(vehicles.GR,{'rear_wing':{'span_mm':2000}},preview=True)
        with self.assertRaisesRegex(ValueError,'自动定位'):fit_jobs.configuration_apply(vehicles.GR,{'rear_diffuser':{'entry_x_mm':1600}},preview=True)
    def test_stock(self):
        stock=fit_jobs.configuration_apply(vehicles.GR,self.parts,['rear_wing'])
        self.assertTrue(stock['cached'])
        self.assertEqual(stock['run_id'],self.base)
        self.assertAlmostEqual(stock['values']['down_N'],results.values(self.base)['down_N'])
        self.assertEqual(fit_jobs.configuration_apply(vehicles.STOCK,{})['run_id'],BASE)
    def test_installed(self):
        combo={'rear_wing':{},'front_canard':{},'rear_diffuser':{}}
        r=fit_jobs.configuration_apply(vehicles.GR,combo,['rear_diffuser','front_canard'],preview=True)
        self.assertEqual(r['assembly_id'],self.wing)
        self.assertEqual(r['baseline_id'],self.base)
        saved=store.get('revision',r['revision_id'])
        self.assertEqual(saved['active'],normalize(self.parts))
        self.assertEqual(saved['parts'],normalize(combo))
        g=decode(ASSEMBLIES/self.wing/'geometry.json')
        self.assertNotEqual(g['stl_sha256']['body'],self.source)
        self.assertEqual(g['variant']['original_body'],self.source)
        self.assertEqual(g['variant']['vehicle_id'],vehicles.GR)
        with self.assertRaisesRegex(ValueError,'同车型'):fit_jobs.enqueue(self.wing,r['revision_id'],'solve',BASE,'')
        with self.assertRaisesRegex(ValueError,'工况'):agent.run_submit(self.wing,r['revision_id'],profile_id='cayman-108-v1')
        with self.assertRaisesRegex(ValueError,'基线'):agent.run_submit(self.wing,r['revision_id'],baseline_id=BASE)
    def test_actions(self):
        for text,mode in [('给GR86加尾翼计算下压力','solve'),('从原车加一片 6° 尾翼，仅预览','preview'),('给 GR86 添加尾翼和前风刃，试装','preview'),('从原车增加后扩散器，计算并对比车底流速和后轴载荷。','solve')]:
            self.assertFalse(retrieval.answer(self.ctx,dict(text=text)))
            self.assertEqual(agent.parse(text,{},{})['mode'],mode)
        with self.assertRaisesRegex(ValueError,'计算还是只预览'):
            agent.parse('从原车增加后扩散器，对比车底流速和后轴载荷。')
        self.assertEqual(len(agent.parse('在 GR86 上装三件组合，计算下压力',{},{} )['parts']),3)
        for text in ['GR86 原车下压力是多少？','GR86 14° 尾翼相对原车的下压力是多少？','GR86 1600 mm 翼展的尾翼，阻力有多少？','GR86 车速 130 km/h 的下压力？']:
            q=dict(text=text)
            self.assertTrue(retrieval.answer(self.ctx,q))
            self.assertNotIn(BASE,q.get('fact_ids',[]))
            self.assertNotIn('Cayman',q['reply'])
        self.assertFalse(vehicles.matches_parameters(normalize(self.parts),'攻角 14° 尾翼'))
        self.assertTrue(vehicles.matches_parameters(normalize(self.parts),'攻角 6° 翼展 1.4 m'))
    def test_result(self):
        run=next((r for r in self.car['runs'] if r['assembly_id']==self.wing),None)
        if not run:self.skipTest('GR86 wing not completed yet')
        tag=run['run_id']
        self.assertEqual(run['baseline_id'],self.base)
        self.assertTrue(results.verify(tag,True)['valid'])
        before=publication.metrics(self.base)
        after=publication.metrics(tag)
        diff=results.compare(self.base,tag)
        m=results.summary(tag)
        self.assertEqual(m['area_m2'],results.summary(self.base)['area_m2'])
        self.assertEqual(m['variant']['assembly_id'],self.wing)
        self.assertIn('rear_wing',m['part_checks'])
        self.assertEqual(len(list(results.rows(tag))),1000)
        self.assertAlmostEqual(after['front_down_N']+after['rear_down_N'],after['down_N'])
        self.assertAlmostEqual(after['front_down_N'],after['down_N']/2-after['pitch_Nm']/m['wheelbase_m'],places=5)
        self.assertAlmostEqual(after['drag_N'],540*m['area_m2']*after['Cd'],places=5)
        self.assertAlmostEqual(after['down_N'],-540*m['area_m2']*after['Cl'],places=5)
        for key in after:self.assertAlmostEqual(diff['delta'][key],after[key]-before[key])
        with patch.object(fit_jobs,'put',side_effect=AssertionError('expected existing matching job')):
            cached=fit_jobs.configuration_apply(vehicles.GR,self.parts)
        self.assertTrue(cached['cached'])
        self.assertEqual(cached['run_id'],tag)
        self.assertEqual(cached['delta'],diff['delta'])
        for q in ['GR86 单尾翼相对原车的下压力和风阻是多少？','GR86 改装前后对比','GR86 的尾翼效果如何？']:
            reply,refs=vehicles.car_answer(self.ctx,q)
            if q=='GR86 改装前后对比' and sum(bool(x['assembly_id']) for x in self.car['runs'])>1:
                self.assertFalse(refs)
                self.assertIn('明确零件',reply)
                reply,refs=vehicles.car_answer(dict(self.ctx,run_id=tag),q)
            self.assertEqual([x['run_id'] for x in refs],[self.base,tag])
            self.assertIn(f"{after['down_N']:+.2f} N",reply)
        self.assertFalse(vehicles.car_answer(self.ctx,'GR86 14° 尾翼对比原车的阻力？')[1])
if __name__=='__main__':unittest.main()
