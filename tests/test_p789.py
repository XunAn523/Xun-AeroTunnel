"""Read-only regression checks for the production directory and isolated logic tests."""
import unittest
from unittest.mock import patch,MagicMock
from app import store,spec,chat_tools,agent,vehicles,tools,speed,surrogate,fleet

class Boundaries(unittest.TestCase):
    def test_versions_and_round_trip(self):
        cfg=spec.normalize(dict(rear_wing={},front_canard={'side':'right'},rear_diffuser={'fins':3}))
        parts,disabled=spec.from_instances(spec.instances(cfg,['front_canard']))
        self.assertEqual((parts,disabled),(cfg,['front_canard']))
        self.assertEqual(spec.assembly_id(cfg),spec.assembly_id(parts))
        self.assertNotIn('position_x_mm',parts['front_canard'])
        items=spec.instances(cfg)
        with self.assertRaises(ValueError):spec.from_instances(items+items[:1])
        items[0]['version']+=1
        with self.assertRaises(ValueError):spec.from_instances(items)

    def test_canard_columns(self):
        cases=[surrogate.features({'front_canard':params},1080) for params in
              ({},{'position_x_mm':-1894},{'position_x_mm':-1897})]
        self.assertEqual([x['front_canard.position_x_mm'] for x in cases],[-1891,-1894,-1897])
        self.assertTrue(all(list(x)==list(cases[0]) for x in reversed(cases)))

    def test_approval_scope(self):
        rows={'training_submit':{'schema':{'properties':{'vehicles':{'type':'array'}}}}}
        for fields in [{},{'vehicles':None}]:
            r=chat_tools.scoped(rows,'training_submit',fields,{'vehicle_id':'test-car'},'','')
            self.assertEqual(r['vehicles'],['test-car'])
        self.assertRaises(ValueError,chat_tools.scoped,rows,'training_submit',{}, {},'','')

    def test_arbitrary_car_names(self):
        cars=[dict(vehicle_id='car-test',name='Demo coupe',spec={'aliases':['AB-22']}),
              dict(vehicle_id=vehicles.STOCK,name='Porsche Cayman S (987.2)')]
        self.assertEqual(vehicles.resolve_mentions(cars,'给 AB-22 加装尾翼'),cars[:1])
        for q in ('保时捷 911 加装尾翼','保时捷 718','未知 ZZ47 加尾翼'):
            self.assertRaises(ValueError,vehicles.resolve_mentions,cars,q)

    def test_persistent_chain_no_queue(self):
        for state in ('cancelled','failed','interrupted','completed'):
            job={'job_id':'mock','vehicle_id':'v','config':{'parts':{'rear_wing':{}},'disabled':[]}}
            conn=MagicMock()
            conn.return_value.__enter__.return_value.execute.return_value.fetchone.return_value=(job,state,'run-mock')
            with patch.object(vehicles,'sql',conn),patch.object(vehicles,'put') as put,patch('app.fit_jobs.configuration_apply',return_value={'job_id':'next'}) as submit:
                self.assertTrue(vehicles.resume_fit())
                if state=='completed':
                    submit.assert_called_once_with('v',reference='run-mock',idempotency_key='follow-mock',**job['config'])
                    self.assertEqual(job['next_job_id'],'next')
                else:
                    submit.assert_not_called()
                    self.assertEqual(job['state'],'skipped')
                put.assert_called_once()

    def test_releases_keep_approved_version(self):
        good={'state':'completed','artifact':'stored','id':'old','version':'stable'}
        for state in ('running','paused','cancelled'):
            with patch.object(surrogate,'all_of',return_value=[good]):
                self.assertEqual(list(surrogate.releases({'state':state,'id':'new'})),[good])

    def test_incompatible(self):
        first=dict(speed_kmh=90,yaw_deg=0,density_kg_m3=1.2,step_window=[901,1000],
                   solver='x',backend='cpu',backend_hash=None,profile_id=speed.PROFILE_SPEED,
                   recipe='one',vehicle_id='example',area_m2=2,wheelbase_m=3)
        self.assertEqual(fleet.incompatibility(first,first),'')
        for diff in [dict(recipe='two'),dict(speed_kmh=108),dict(backend='petsc'),dict(area_m2=2.1)]:
            self.assertTrue(fleet.incompatibility(first,dict(first,**diff)))

@unittest.skipUnless(store.PG,'local production fixture')
class ExistingResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cars=[vehicles.STOCK,vehicles.GR]
        cls.tags=['flow-65c52107ce084c','flow-f825474d4bf846']
        cls.cases=tools.case_list()['items']
        if not set(cls.tags)<={r['run_id'] for r in cls.cases}:raise unittest.SkipTest('requires archived speed records')

    def test_full_directory(self):
        with store.sql() as c:
            ids={r[0] for r in c.execute("select id from run where status='verified' and yaw_deg=0")}
        self.assertEqual({r['run_id'] for r in self.cases},ids)
        self.assertEqual(next(v for v in vehicles.vehicle_list()['items'] if v['vehicle_id']==vehicles.STOCK)['baseline_id'],spec.BASE)
        for r in self.cases:
            v=tools.result_get(r['run_id'])['values']
            for k in v:
                if k in r['values']:self.assertAlmostEqual(v[k],r['values'][k],places=6)
            self.assertAlmostEqual(r['values']['CdA'],v['Cd']*r['area_m2'],places=6)
            self.assertAlmostEqual(r['values']['power_W'],v['drag_N']*r['speed_mps'],places=6)

    def test_searchable_speed_evidence(self):
        with store.sql(role='read') as c:
            found={tag for tag, in c.execute("select distinct run_id from searchable_chunk where kind='verified_run'")}
        self.assertTrue(set(self.tags)<=found)

    def test_cross_version(self):
        pair=vehicles.vehicle_compare(self.tags)
        self.assertEqual(pair['speed_mps'],25)
        self.assertEqual(pair['rows'][1]['comparison'],'side_by_side')
        self.assertIsNone(pair['rows'][1]['delta'])
        self.assertRaises(ValueError,vehicles.vehicle_compare,[spec.BASE,self.tags[0]])
        self.assertEqual(vehicles.vehicle_compare([spec.BASE,'flow-gr86-001'])['speed_mps'],30)

    def test_missing_and_preflight(self):
        with patch.object(speed,'put',side_effect=AssertionError('write')),patch.object(speed,'once',side_effect=AssertionError('submit')):
            result=tools.fleet_matrix(self.cars,[60,90,108],{k:['stock'] for k in self.cars},preview_budget=True)
            self.assertEqual(result['available']+result['missing'],6)
            self.assertFalse(result['budget']['submitted'])
            self.assertIsNone(result['series'][1]['points'][0]['delta'])
            self.assertIsNone(result['series'][1]['points'][0]['run'])

    def test_reference(self):
        a=next(r for r in self.cases if r['run_id']=='flow-36db9e0dc36e4e')
        b=next(r for r in self.cases if r['run_id']=='flow-15d8d05b19544c')
        key=vehicles.GR
        point=tools.fleet_matrix([key],[108],{key:[b['scheme_id']]},{key:a['scheme_id']},[a['run_id'],b['run_id']])['series'][0]['points'][0]
        self.assertEqual(point['reference_id'],a['run_id'])
        for k in a['values']:self.assertAlmostEqual(point['delta'][k],b['values'][k]-a['values'][k])
        self.assertRaises(ValueError,tools.fleet_matrix,[vehicles.STOCK],[108],{vehicles.STOCK:[a['scheme_id']]})

    def test_local_agent(self):
        text,refs=speed.speed_answer({},'对比 GR86 和 Cayman 在 90、108 km/h 的前轴下压力')
        self.assertTrue(set(self.tags)<={r['run_id'] for r in refs})
        self.assertIn('仅并列',text)
        self.assertIn('质量警告',text)
        self.assertEqual(len(refs),4)

class AgentScope(unittest.IsolatedAsyncioTestCase):
    async def test_training_confirmation_freezes_exact_scope(self):
        from types import SimpleNamespace
        class MockSession:
            def __init__(self):self.calls=[]
            async def list_tools(self,cursor=None):
                rows=[]
                for name,keys in [('training_plan',['vehicles']),('training_submit',['vehicles','plan_id'])]:
                    rows.append(SimpleNamespace(name=name,inputSchema=dict(properties={k:{} for k in keys},required=keys),description='fake'))
                return SimpleNamespace(tools=rows,nextCursor=None)
            async def call_tool(self,name,args):
                self.calls.append((name,args))
                self.assert_no_submit(name)
                return SimpleNamespace(isError=False,structuredContent=dict(plan_id='fixed-only',names=['test'],size=4,reused=1,new=3))
            def assert_no_submit(self,name):
                if name!='training_plan':raise AssertionError('Unexpected submission')
        session=MockSession()
        chat=dict(conversation_id='test',vehicle_id='custom-id',messages=[])
        m=dict(id='mock01',text='/mcp training_submit {}',calls=[])
        with patch.object(chat_tools,'progress'):
            await chat_tools.handle(session,chat,m,'','local')
            self.assertEqual(session.calls,[('training_plan',{'vehicles':['custom-id']})])
            self.assertEqual(m['proposal']['arguments'],dict(vehicles=['custom-id'],plan_id='fixed-only'))
            chat.update(vehicle_id='changed',messages=[m])
            with self.assertRaisesRegex(ValueError,'车型已切换'):
                await chat_tools.handle(session,chat,dict(id='mock02',text='confirm',calls=[]),'','local',confirm_turn='mock01')
            self.assertEqual(len(session.calls),1)

    def test_rejected_feature_cannot_fall_back(self):
        rejected=dict(stage='rejected',vehicle_id='test',parts={},kmh10=1080)
        with patch.object(surrogate,'get',return_value={'items':[rejected],'state':'running'}):
            self.assertRaisesRegex(ValueError,'拒绝',surrogate.predict,'test',{},108)

    def test_published_version_while_paused(self):
        with patch.object(surrogate,'get',return_value={'id':'new','items':[],'state':'paused'}),patch.object(surrogate,'all_of',return_value=[
            dict(id='old',state='completed',version='v1',artifact='ok',models={
              spec.digest(surrogate.family('car',{})):dict(approved=True,area_m2=2.,bounds={'kmh':[80.,140.]},axes=['kmh'],
              weights=[[.3,.1,.12],[.1,.02,.03]],mae=[0,0,0])})]):
            self.assertEqual(surrogate.predict('car',{},108)['model'],'v1')
            self.assertRaises(ValueError,surrogate.predict,'car',{},108,'unknown')
            self.assertRaises(ValueError,surrogate.predict,'car',{},150)
