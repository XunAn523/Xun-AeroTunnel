"""P5–P7 regression checks. No solver dispatch, no committed job or study."""
import contextlib,os,time,unittest
from unittest.mock import patch
from app import accel,pipeline,speed,compute
from app.store import PG,recipe

def fixture(key,stage='queued',**kw):
    return dict(job_id='fake-'+key,speed_key='source-'+key,setup={'key':key},
        stage=stage,mpi_ranks=12,backend='cpu',**kw)

class Choices(unittest.TestCase):
    def test_template_compatibility(self):
        self.assertEqual(recipe(),'650ee9ae1e5c525cc0aa8bba9c9b5b281b902823078386d991509429aeab22e4')
        self.assertEqual(speed.speed_recipe(),'5cf8a14c9beb380515600cf38c740b058fabdcfac5291e2d6597b4df0b06d02d')
    def test_auto_is_evidence_gated(self):
        a=dict(accel.DEFAULTS)
        r=dict(cpu_ok=True,cpu_auto=False,ranks=20,mode='default',async_ok=True,async_auto=False)
        self.assertEqual(accel.resolve('cpu',None,a)['ranks'],12)
        self.assertEqual(accel.resolve('cpu',r,a)['ranks'],12)
        self.assertFalse(accel.resolve('amgx',r,a)['async'])
        self.assertTrue(accel.resolve('amgx',r,dict(a,cuda='async'))['async'])
        r.update(cpu_auto=True,async_auto=True)
        self.assertEqual(accel.resolve('cpu',r,a)['ranks'],20)
        self.assertEqual(accel.resolve('cpu',r,dict(a,mpi='baseline'))['ranks'],12)
        self.assertTrue(accel.resolve('amgx',r,a)['async'])
        self.assertFalse(accel.resolve('amgx',r,dict(a,cuda='sync'))['async'])
        self.assertFalse(accel.resolve('cpu',r,a)['async'])
        r.update(cpu_ok=False,async_ok=False)
        self.assertEqual(accel.resolve('cpu',r,dict(a,mpi='tuned'))['ranks'],12)
        self.assertFalse(accel.resolve('amgx',r,dict(a,cuda='async'))['async'])
    def test_unseen_car_manual(self):
        a=dict(accel.DEFAULTS,mpi='16',cuda='async')
        with patch.object(os,'cpu_count',return_value=32):
            self.assertEqual(accel.resolve('cpu',None,a)['ranks'],16)
        self.assertFalse(accel.resolve('amgx',None,a)['async'])
        self.assertTrue(accel.resolve('amgx',None,a,True)['async'])
        self.assertFalse(accel.resolve('amgx',None,accel.DEFAULTS,True)['async'])
    def test_mesh_cache_and_job_recipe(self):
        a={'key':'unseen'}
        ref=compute.profile('cpu')
        with patch.object(accel,'PG',True),patch.object(accel,'evidence',return_value={}),patch.object(accel,'settings',return_value=accel.DEFAULTS):
            self.assertIs(accel.picked(ref,'third'),ref)
        with patch.object(accel,'PG',True),patch.object(accel,'evidence',return_value={}),patch.object(accel,'settings',return_value=dict(accel.DEFAULTS,parallel_mesh=True)):
            for k in ['cpu','amgx','ogl','petsc']:
                base=ref if k=='cpu' else dict(backend=k,backend_hash='p4',mpi_ranks=12)
                tuned=accel.picked(base,'third')
                self.assertNotEqual(accel.mesh_key(a,tuned),accel.mesh_key(a,ref))
                self.assertNotEqual(speed.source_key('unseen',900,tuned['backend_hash']),speed.source_key('unseen',900))
                self.assertEqual(accel.bind_profile(base,tuned['perf']),tuned)
            current=accel.picked(ref,'third')
            self.assertEqual(speed.check_backend(current),current)
            current['perf']['mesh']=1
            with self.assertRaises(ValueError):speed.check_backend(current)
    def test_assignment(self):
        self.assertEqual(pipeline.lane(fixture('x','mesh_check')),'prep')
        self.assertEqual(pipeline.lane(fixture('x','solving')),'solver')
        self.assertEqual(pipeline.lane(fixture('x','verifying')),'report')
        self.assertEqual(pipeline.lane({'stage':'meshing'}),'solver')
        x=fixture('x','solving')
        y=fixture('y')
        self.assertTrue(pipeline.available(x,[x],True))
        self.assertTrue(pipeline.available(y,[x],False))
        self.assertTrue(pipeline.available(y,[{'stage':'checking'}],True))
        self.assertFalse(pipeline.available(y,[x],True))
        self.assertFalse(pipeline.available(x,[dict(x,mesh_source='ready')],True))
        self.assertTrue(pipeline.available(y,[dict(x,stage='assembling')],True))
    def test_budget(self):
        j=fixture('m',perf={'mesh':12})
        m={'ram':dict(total=64,used=32),'cpu':45}
        with patch.object(os,'cpu_count',return_value=32):
            for n in [12,20]:
                busy=[dict(fixture('a','solving'),mpi_ranks=n)]
                self.assertEqual(bool(pipeline.resources(j,busy,m)),n==20)
                self.assertTrue(pipeline.resources(j,busy,dict(m,cpu=90)))
                self.assertTrue(pipeline.resources(j,busy,dict(m,ram=None)))
                self.assertTrue(pipeline.resources(j,busy,dict(m,cpu=None)))
    def test_refine_and_pressure(self):
        from app.schedule import refine,guard,inference
        values={'tuned':dict(passed=True,seconds=81),'amgx':dict(passed=True,seconds=80)}
        profile=dict(measurements=dict(cpu_auto=True,ranks=20,confirm=values),
                     settings=dict(mpi='auto'),cpu={'ranks':20},amgx={'async':False})
        self.assertEqual(refine('amgx','old',profile)[0],'cpu')
        values['amgx']['seconds']=75
        self.assertEqual(refine('amgx','old',profile)[0],'amgx')
        self.assertEqual(refine('cpu','busy',profile)[0],'cpu')
        self.assertTrue(guard({},dict(wsl={'total':31,'used':29}),100))
        metrics=dict(gpu={'total':24000,'used':500},tasks=[{'lane':'prep','backend':'amgx'}])
        self.assertEqual(inference(metrics),'cpu')
        self.assertEqual(inference(dict(metrics,tasks=[])),'cuda')
    def test_device_transfer_evidence(self):
        from tools.p567.runtime import evidence
        log="""XUN_AMGX_RESIDENT rows=2 nnz=4 compact=3 duplicates=0
XUN_AMGX_CUDA pass=1 phase=setup h2d=40 d2h=16 gather_s=0.1 device_s=0.02
XUN_PIPELINE pass=1 map_bytes=20 upload_ms=1.5 expand_ms=0.2 rhs_window_s=0.001
XUN_PIPELINE_RETURN pass=1 elapsed_s=0.12
XunAmgx: Solving for p, Initial residual = 0.1, Final residual = 0.0004, No Iterations 9
End
"""
        self.assertEqual(evidence(log,1)['old_map_bytes'],36)
        self.assertEqual(evidence(log,1)['map_bytes'],20)
        for a,b in [('map_bytes=20','map_bytes=0'),('upload_ms=1.5','upload_ms=nan'),
                    ('phase=setup','phase=resetup'),('elapsed_s=0.12','elapsed_s=0'),
                    ('0.0004','0.05'),('XUN_PIPELINE_RETURN','missing')]:
            with self.assertRaises(RuntimeError):evidence(log.replace(a,b),1)

    def test_invalid_profile_falls_back_without_changing_cached_job(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from app.spec import sha
        import json
        with TemporaryDirectory() as d,patch.object(compute,'LAB',Path(d)),patch.object(accel,'cpu_name',return_value='host'),patch.object(os,'cpu_count',return_value=32):
            lab=Path(d)
            (lab/'env').write_text('fixed')
            (lab/'lib').mkdir()
            plugin=lab/'lib/libXunPipeline.so'
            plugin.write_text('v1')
            (lab/'p567').mkdir()
            file=lab/'p567/qualified.json'
            row=dict(count=3,cpu_ok=True,cpu_auto=True,async_ok=True,async_auto=False,ranks=20,mode='default',
                baseline=9,tuned=8,amgx=10,pipeline=9.9,
                confirm={'baseline':dict(seconds=90,passed=True),'tuned':dict(seconds=81,passed=True)})
            doc=dict(version=1,files=accel.hashes(),env=sha(lab/'env'),plugin=sha(plugin),logical=32,cpu_model='host',
                vehicles={'car':row},meshes=dict(passed=1,total=1,serial_s=200,parallel_s=90),
                batch=dict(count=3,sequential=9,overlap=8))
            file.write_text(json.dumps(doc))
            self.assertTrue(accel.evidence()['plugin_valid'])
            plugin.write_text('changed-version')
            self.assertFalse(accel.evidence()['vehicles']['car']['async_ok'])
            row['confirm']['tuned']['seconds']=91
            file.write_text(json.dumps(doc))
            self.assertFalse(accel.evidence())
            file.write_text('{}')
            self.assertFalse(accel.evidence())

    def test_guest_budget(self):
        m=dict(cpu=25,ram={'total':64,'used':20},wsl={'total':31,'used':24,'threads':32})
        j=fixture('y',perf={'mesh':12})
        busy=[fixture('x','solving')]
        self.assertIn('WSL',pipeline.resources(j,busy,m))
        m['wsl'].update(used=6,threads=16)
        self.assertTrue(pipeline.resources(j,busy,m))
    def test_validation(self):
        with patch.object(accel,'PG',True):
            for args in [(False,'32','sync',True),(1,'auto','sync',True),(False,'auto','slow',True)]:
                with self.assertRaises(ValueError):accel.update(*args)

@unittest.skipUnless(PG,'requires local V2')
class PgStages(unittest.TestCase):
    def test_preflight_binds_execution(self):
        with patch.object(accel,'settings',return_value=dict(accel.DEFAULTS,parallel_mesh=True,mpi='16')):
            for vid in ['cayman-987-2','gr86-zn8']:
                result=speed.plan(vid,[90,108],{},[],'')
                self.assertEqual(result['counts']['new'],2)
                self.assertEqual(result['perf']['mesh'],12)
                self.assertEqual(result['mpi_ranks'],16)
                self.assertEqual(result['execution_text'],'16 进程 · 并行网格')
                with self.assertRaisesRegex(ValueError,'预检'):
                    speed.plan(vid,[90,108],{},[],'',execution_id='different')
                self.assertEqual(speed.plan(vid,[90,108],{},[],'',execution_id=result['execution_id'])['execution_id'],result['execution_id'])
                with self.assertRaisesRegex(ValueError,'预检'):
                    speed.plan(vid,[90,108],{},[],'',expected_profile=compute.profile('cpu'))
        with patch.object(accel,'settings',return_value=accel.DEFAULTS):
            for vid in ['cayman-987-2','gr86-zn8']:
                self.assertEqual(speed.plan(vid,[90,108],{},[],'')['counts']['cached'],2)

    def test_lanes_are_transactional(self):
        from app import database as db,pgstore,store
        from psycopg.errors import UniqueViolation
        before=accel.settings()
        with db.sql(True) as c,c.transaction(force_rollback=True),contextlib.ExitStack() as stack:
            if c.execute("select 1 from job where state in ('queued','leased','running')").fetchone():self.skipTest('server busy')
            # Use temporary copies with the production unique indexes. Never offer these rows to a worker.
            c.execute("CREATE TEMP TABLE job (LIKE aero.job INCLUDING ALL) ON COMMIT DROP")
            c.execute("CREATE TEMP TABLE record (LIKE aero.record INCLUDING ALL) ON COMMIT DROP")
            c.execute("set local search_path=pg_temp,aero,public")
            @contextlib.contextmanager
            def local(*args,**kwargs):yield c
            for mod in [pgstore,db,pipeline,store,accel]:stack.enter_context(patch.object(mod,'sql',local))
            stack.enter_context(patch.object(pgstore,'event',return_value=None))
            stack.enter_context(patch.object(pgstore,'lease',{}))
            mock=dict(cpu=20,ram={'total':64,'used':24},options=['cpu'])
            stack.enter_context(patch.object(compute,'sample',return_value=mock))
            accel.update(False,'baseline','sync',True)
            start=time.time()
            for i,key in enumerate('abcd'):
                j=fixture(key,created=start+i,updated=start+i,mode='solve',step=0,revision_id=None,assembly_id=None,vehicle_id='synthetic',compare_to=None)
                if key=='b':j['setup']['key']='a'
                pgstore.put('job',j['job_id'],j,c)
            def claim(key):
                j=pgstore.claim('test')
                self.assertEqual(j and j['job_id'],'fake-'+key if key else None)
            claim('a')
            claim(None)
            pipeline.enter('fake-a','solving')
            claim('c') # b needs the unpublished mesh of a
            claim(None)
            # The index itself must prevent two concurrent solver leases.
            with self.assertRaises(UniqueViolation),c.transaction():
                c.execute("update job set stage='solving' where id='fake-c'")
            pipeline.enter('fake-a','postprocessing')
            pipeline.enter('fake-c','solving')
            claim('d')
            self.assertEqual(sorted(map(pipeline.lane,pipeline.live(c))),['prep','report','solver'])
            store.job_update('fake-d',cancel=True)
            with self.assertRaises(InterruptedError):pipeline.enter('fake-d','solving')
            for key in 'acd':store.job_update('fake-'+key,stage='cancelled')
            self.assertFalse(pipeline.live(c))
            claim('b')
            self.assertEqual(len(pipeline.live(c)),1)
        self.assertEqual(accel.settings(),before)
        self.assertIsNone(pgstore.get('job','fake-a',missing=True))

if __name__=='__main__':unittest.main()
