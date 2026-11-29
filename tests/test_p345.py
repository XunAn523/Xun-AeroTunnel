"""Local P3-P5. No simulation submissions, training or persistent test writes."""
import unittest,contextlib,io,zipfile,csv,hashlib,copy,json,time
from unittest.mock import patch
from app import schedule as sched,compute,dataset as ds,pgstore,speed
from app.store import PG
from app.database import sql
def perf():
    return dict(cpu=13,ram=dict(used=32,total=64),gpu=dict(used=6100,total=24000,percent=35),
        task=None,options=['cpu','ogl'],comparison=[dict(backend=b,seconds=t,model='Other') for b,t in [('cpu',105),('ogl',90)]])

class Routing(unittest.TestCase):
    def test_compare(self):
        s=perf()
        self.assertEqual('ogl',sched.choose(s,'Other')[0])
        self.assertEqual('cpu',sched.choose(s,'unmeasured')[0])
        s['comparison'][1]['seconds']=104
        self.assertEqual('cpu',sched.choose(s,'Other')[0])
        s['comparison'][1]['seconds']=80
        s['gpu']['percent']=99
        self.assertEqual('cpu',sched.choose(s,'Other')[0])
        s['gpu']=None
        self.assertEqual('cpu',sched.choose(s,'Other')[0])
    def test_inference(self):
        s=perf()
        self.assertEqual('cuda',sched.inference(s))
        self.assertEqual('cpu',sched.inference(s,True))
        s['task']=dict(backend='petsc')
        self.assertEqual('cpu',sched.inference(s))
        s['task']=None;s['gpu']['used']=22000
        self.assertEqual('cpu',sched.inference(s))
    def test_limits(self):
        s=perf();j=dict(backend='ogl')
        s['gpu']['percent']=98
        self.assertTrue(sched.guard(j,s,0));self.assertFalse(sched.guard(j,s,50))
        s['gpu']['used']=22000
        self.assertTrue(sched.guard(j,s,50))
        self.assertFalse(sched.guard({},s,0))
        s['ram']['used']=62
        self.assertTrue(sched.guard({},s,1000))
        s=perf();s['cpu']=98
        self.assertTrue(sched.guard({},s,0));self.assertFalse(sched.guard({},s,46))

@unittest.skipUnless(PG,'PG required')
class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with sql() as c:cls.raw=c.execute(ds.QUERY).fetchall()
    def test_records(self):
        rows,errors=ds.collect(self.raw)
        self.assertGreaterEqual(len(rows),15)
        self.assertTrue({'cayman-987-2','gr86-zn8'}<={r['vehicle_id'] for r in rows})
        for r in rows:
            self.assertAlmostEqual(r['down_N'],r['front_down_N']+r['rear_down_N'],4)
            self.assertEqual(r['step_end']-r['step_begin'],99)
            if r['quality']=='QUALITY_WARNING':self.assertFalse(r['eligible'])
        self.assertTrue(any(r['rear_wing_enabled'] and r['front_canard_enabled'] for r in rows))
    def test_exclusions_and_new_car(self):
        record=list(copy.deepcopy(self.raw[0]))
        for i,bad in [(15,99),(16,99),(17,.5),(18,float('nan'))]:
            fail=record.copy();fail[i]=bad
            self.assertEqual(ds.collect([fail])[0],[])
        record[1]='car-aabbccddeeff112233';record[2]='New vehicle';record[14]['vehicle_id']=record[1]
        r,ignored=ds.collect([record]);self.assertEqual(r[0]['vehicle_id'],record[1])
        self.assertEqual(len(ds.collect([record,record])[0]),1)
    def test_repeatable_archive_and_grouping(self):
        rows,e=ds.collect(self.raw);seen={}
        for r in ds.partition(rows):self.assertEqual(seen.setdefault(r['group_id'],r['split']),r['split'])
        raw,m=ds.bundle(rows,'v','research',e)
        self.assertEqual(raw,ds.bundle(rows,'v','research',e)[0])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            csvdata=z.read('samples.csv')
            self.assertEqual(hashlib.sha256(csvdata).hexdigest(),m['sha256'])
            self.assertEqual(len(list(csv.DictReader(io.StringIO(csvdata.decode('utf-8-sig'))))),len(rows))
        self.assertFalse(set(m['features'])&set(m['targets']))
    def test_publication(self):
        created={};files={}
        def write(raw,*a,**kw):
            h=hashlib.sha256(raw).hexdigest();files[h]=raw;return h
        def read(kind,id,*a,**kw):return created.get(id)
        with patch.object(ds,'get',side_effect=read),patch.object(ds,'put',side_effect=lambda k,key,value,c:created.update({key:value})),patch.object(ds.objects,'register',side_effect=write) as reg,patch.object(ds.objects,'read',side_effect=lambda key:files[key]):
            r=ds.sync()
            if not r:self.skipTest('active worker')
            self.assertIsNone(ds.sync());self.assertEqual(reg.call_count,2)
            for mode in ['strict','research']:
                data=ds.download(r['version'],mode)
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    m=json.loads(z.read('manifest.json'))
                    self.assertEqual(m['count'],r['eligible'] if mode=='strict' else r['rows'])
            with self.assertRaises(ValueError):ds.download('active','research')

    def test_queue_backpressure_and_lease(self):
        # A simulated reservation is visible only within this rollback-only connection.
        import app.database as db
        with sql(True) as c,c.transaction(force_rollback=True):
            if c.execute("select 1 from job where state in ('leased','running','queued')").fetchone():self.skipTest('production busy')
            @contextlib.contextmanager
            def current(*args,**kw):yield c
            mock=perf();mock['ram']['used']=62
            with patch.object(db,'sql',current),patch.object(pgstore,'sql',current),patch.object(speed,'sql',current),patch.object(compute,'sample',return_value=mock):
                plan=speed.plan('gr86-zn8',[87.9],{},[],'',True,'queue-test-345','auto')
                self.assertEqual(plan['backend'],'cpu')
                jid=plan['points'][0]['job_id']
                if not jid:self.skipTest('point already cached')
                try:
                    self.assertIsNone(pgstore.claim('test-345'))
                    self.assertIn('内存',sched.status(mock)['reason'])
                    mock['ram']['used']=24
                    job=pgstore.claim('test-345')
                    self.assertEqual(job['job_id'],jid)
                    self.assertEqual(job['stage'],'checking')
                    self.assertEqual(job['scheduling']['requested_backend'],'auto')
                    self.assertIsNone(pgstore.claim('test-345'))
                finally:pgstore.lease.pop(jid,None)
        self.assertIsNone(pgstore.get('speed_study',plan['study_id'],missing=True))

if __name__=='__main__':unittest.main()
