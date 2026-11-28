"""P6 regression suite. Uses synthetic fixtures only, never writes training records."""
import unittest
from unittest.mock import patch
from app import campaign as c, surrogate as s
from app.spec import normalize

def sample(i,vid='car-one',tick=1080):
    p=normalize({'rear_wing':{'geometric_angle_deg':i}})
    y=dict(zip(s.Y+s.DIM,[.30+.004*i,.1+.002*i,-.008*i,321.,-110.,99.]))
    tag=f'{vid}-{i}-{tick}'
    return dict(tag=tag,name=vid,vehicle_id=vid,parts=p,kmh10=tick,profile='test',stage='accepted',
                sample=tag,evidence='fixture',label=y,quality=dict(case=tag,eligible=True,area_m2=2.,engineering_release=False,
                scope='numerical_screening',checks=dict.fromkeys(s.REQUIRED,True),stats={k:dict(mean=v) for k,v in y.items()}))

class TestCampaign(unittest.TestCase):
    def test_sampling(self):
        for k in ['rear_wing','wing_lhs','front_canard','rear_diffuser','combined']:
            x=list(c.sampling(k,8))
            self.assertEqual(x,list(c.sampling(k,8)))
            self.assertEqual(8,len({str(i) for i in x}))
            self.assertTrue(all(normalize(i)==i for i in x))
        self.assertRaises(ValueError,list,c.sampling(count=19))

    def test_quality_exclusion(self):
        r=sample(1);self.assertTrue(s.eligible(r,'test'))
        self.assertFalse(s.eligible(r,'stale'))
        for k in s.REQUIRED:
            r['quality']['checks'][k]=False
            self.assertFalse(s.eligible(r,'test'))
            r['quality']['checks'][k]=True
        r['label']['Cd']=1.
        self.assertFalse(s.eligible(r,'test'))
        self.assertEqual(len(s.dataset_rows(dict(profile='test',items=[sample(3),sample(3),r]))),1)

    def test_group_heldout(self):
        rows=[sample(i,tick=t) for t in (600,900,1080) for i in range(4)]
        m=list(s.train(rows).values())[0]
        self.assertEqual((m['n'],m['groups'],m['fold']),(12,4,'assembly'))
        self.assertFalse(m['approved'])
        self.assertFalse(s.train([sample(2),sample(4)]))

    def test_interpolation_only(self):
        models=s.train([sample(i) for i in range(6)]+[sample(i,'car-two') for i in range(5)])
        self.assertEqual(len(models),2)
        with patch.object(s,'get',return_value=dict(models=models,version='fixture')):
            r=s.predict('car-one',sample(2)['parts'],108)
            self.assertLess(r['loads_N']['front_down_N'],0)
            self.assertGreater(r['loads_N']['rear_down_N'],0)
            self.assertFalse(r['engineering_release'])
            for args in [('car-one',sample(6)['parts'],108),('car-one',sample(2)['parts'],90),('other',{},108)]:
                self.assertRaises(ValueError,s.predict,*args)

    def test_speed_split(self):
        rows=[sample(0,tick=t) for t in [600,900,1080,1200,1500]]
        for r in rows:r['parts']={}
        m=list(s.train(rows).values())[0]
        self.assertEqual(m['fold'],'speed')
        self.assertEqual(m['groups'],5)
        self.assertFalse(m['approved'])

    def test_priorities(self):
        with patch.object(c,'get',return_value={'state':'paused'}),patch.object(c,'run_phase') as run:
            self.assertFalse(c.dispatch());run.assert_not_called()
        with patch.object(c,'get',return_value={'state':'running'}),patch.object(c,'sql'),patch.object(c,'busy',return_value=True),patch.object(c,'run_phase') as run:
            self.assertFalse(c.dispatch());run.assert_not_called()

    def test_retry_limits(self):
        first=sample(2)
        first.update(stage='rejected',mesh_ok=True)
        first['quality']['reasons']=['residual_pass']
        first['quality']['median_residuals']={'Uy':1.1e-5}
        retry=c.next_attempt(first)
        self.assertEqual(retry['steps'],2800)
        self.assertEqual(retry['attempts'][0]['tag'],first['tag'])
        self.assertNotIn('label',retry)
        self.assertIsNone(c.next_attempt(dict(first,attempts=retry['attempts'])))
        first['quality']['reasons']=['flux']
        self.assertIsNone(c.next_attempt(first))

    def test_replenishment_limits(self):
        i=dict(sample(-1.5),stage='rejected',body={'body':'hash'})
        b=dict(kind='rear_wing',count=4,seed=86,items=[i],profile='test',state='running')
        self.assertEqual(c.replenish(dict(b,scope_locked=True)),[])
        self.assertEqual(c.replenish(dict(b,no_replenish=True)),[])
        self.assertEqual(c.replenish(b)[0][2],0)
        self.assertEqual(c.replenish(b),[])
        b['items'][-1]['stage']='rejected'
        self.assertEqual(c.replenish(b)[0][2],-3)
        b['items'][-1]['stage']='rejected'
        self.assertEqual(c.replenish(b),[])
        self.assertEqual(len(b['items']),3)
        self.assertTrue(all(x['replacement_for']==i['tag'] for x in b['items'][1:]))
