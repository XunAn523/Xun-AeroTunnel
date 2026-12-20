"""No CFD, worker, sample generator or training calls."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import compute,pressure,schedule,speed
from tools import amgx_solver
from tools.amgx.qualify import compare,telemetry

def catalog():
    doc=dict(version=1,ranks=12,gpu=dict(name='test',driver='1'),catalog={},results=[],profiles={})
    for i in range(4):
        tag='flow-'+str(i)
        doc['catalog'][tag]='arbitrary-vehicle'
        for steps,engines in [(10,pressure.ENGINES),(100,('cpu','amgx'))]:
            if steps==100 and i:continue
            for e in engines:
                doc['results'].append(dict(backend=e,run=tag,vehicle='arbitrary-vehicle',model='Any',steps=steps,
                    kmh=90,parts='stock',next_exec_s=.84 if e=='amgx' else .91,seconds=steps*(.91 if e=='amgx' else 1),passed=True,steps_passed=True,
                    ranks=12,partition=str(i),sha=str(i),cells=1400000))
    return doc

class Routing(unittest.TestCase):
    def setUp(self):
        self.d=catalog()
        self.m=dict(gpu=dict(total=24000,used=4500,percent=30),comparison=self.d['results'],options=['cpu','amgx','ogl'])
    def route(self):return schedule.choose(self.m,'Any','arbitrary-vehicle')[0]
    def test_qualified_and_guards(self):
        self.assertEqual(self.route(),'amgx')
        self.assertEqual(schedule.choose(self.m,'Any','other')[0],'cpu')
        self.m['gpu']['used']=20000
        self.assertEqual(self.route(),'cpu')
        self.m['gpu']['used']=1200
        self.m['gpu']['percent']=94
        self.assertEqual(self.route(),'cpu')
    def test_long_required(self):
        self.m['comparison']=[r for r in self.d['results'] if r['steps']==10]
        self.assertEqual(self.route(),'cpu')
    def test_long_or_short_regression(self):
        rows=self.m['comparison']
        for r in rows:
            if r['steps']==100 and r['backend']=='amgx':r['seconds']=97
        self.assertEqual(self.route(),'cpu')
        for r in rows:
            if r['backend']=='amgx':r['seconds']=90 if r['steps']==100 else 11.4
        self.assertEqual(self.route(),'cpu')
    def test_steady_advantage_and_startup(self):
        rows=[r for r in self.m['comparison'] if r['backend']=='amgx' and r['steps']==10]
        for r in rows:r['seconds']=10.3
        self.assertEqual(self.route(),'amgx')
        for r in rows[:2]:r['next_exec_s']=.95
        self.assertEqual(self.route(),'cpu')
    def test_failed_step_veto(self):
        row=next(r for r in self.m['comparison'] if r['backend']=='amgx')
        row['steps_passed']=False
        self.assertEqual(self.route(),'cpu')

class Cache(unittest.TestCase):
    def test_automatic_preflight_reuses_cpu_only_as_a_whole(self):
        from contextlib import nullcontext
        from unittest.mock import Mock
        conn=Mock()
        conn.execute.return_value.fetchone.return_value=None
        def candidate(engine):
            if engine=='cpu':return dict(backend=engine,mpi_ranks=12)
            return dict(backend=engine,mpi_ranks=12,backend_hash='gpu')
        def source(c,item,tick,engine):
            tag='cached' if engine['backend']=='cpu' and tick==1080 else None
            return 'key',tag,None
        with patch.object(speed,'PG',True),patch.object(speed,'sql',return_value=nullcontext(conn)), \
             patch.object(speed,'car_spec',return_value=('Any',{})),patch.object(speed,'identity',return_value='mesh'), \
             patch.object(speed,'legacy',return_value=[]),patch.object(speed,'point_source',side_effect=source), \
             patch.object(compute,'sample',return_value={}),patch.object(compute,'profile',side_effect=candidate), \
             patch.object(schedule,'choose',return_value=('amgx','fast')),patch.object(speed,'put',side_effect=AssertionError):
            def plan(speeds,engine='auto'):
                return speed.plan('arbitrary',speeds,{},[],'',backend=engine)
            self.assertEqual(plan([108,120])['backend'],'cpu')
            self.assertEqual(plan([120])['backend'],'amgx')
            self.assertEqual(plan([108],'amgx')['backend'],'amgx')

class Integrity(unittest.TestCase):
    def test_traces(self):
        row=dict.fromkeys(('run','vehicle','sha','partition','ranks','steps','cells','kmh','parts','series','area','rho','yaw','wheelbase'),1)
        f=dict(drag_N=100.,front_N=-40.,rear_N=3.,Cd=.3)
        row.update(steps=2,means=f,seconds=10,trace=[f,f])
        other=dict(row,trace=[dict(f,rear_N=4.1),dict(f,rear_N=1.9)])
        result=compare(row,other)
        self.assertTrue(result['passed'])
        self.assertFalse(result['steps_passed'])
        self.assertAlmostEqual(result['max_step_N'],1.1)
        with self.assertRaises(ValueError):compare(row,dict(other,partition=22))
    def test_telemetry(self):
        log='XUN_AMGX_RESIDENT rows=3 nnz=7 compact=5 duplicates=0\n'
        for seq,phase in [(1,'setup'),(2,'resetup')]:
            log+=f'XUN_AMGX_CUDA pass={seq} phase={phase} h2d=64 d2h=24 gather_s=0.001 device_s=0.1\n'
            log+='XunAmgx:  Solving for p, Initial residual = 0.002, Final residual = 1.4e-05, No Iterations 9\n'
        log+='End\n'
        amgx_solver.verify_device('amgx',log)
        amgx_solver.check_log('amgx',log,2)
        self.assertEqual(telemetry(log,3)['passes'],2)
        with self.assertRaises(ValueError):telemetry(log.replace('h2d=64','h2d=72'),3)
        with self.assertRaises(RuntimeError):amgx_solver.verify_device('amgx',log.replace('resetup','setup'))
        for bad in [log.replace('1.4e-05','2.8e-03'),log.replace('1.4e-05','nan'),log.replace('XunAmgx','GAMG'),log[:-5]]:
            with self.assertRaises(RuntimeError):amgx_solver.check_log('amgx',bad,2)
    def test_profile_and_binary_fingerprints(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(compute,'LAB',Path(tmp)),patch.object(compute,'nvidia',return_value=dict(name='test',driver='1')):
            lab=Path(tmp)
            for f in ('env','amgx/lib/libamgxsh.so','lib/libXunAmgx.so'):
                p=lab/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'test')
            (lab/'p4').mkdir()
            f=lab/'p4/qualified.json'
            d=catalog()
            d['profiles']['amgx']=pressure.current('amgx',lab,compute.LIBS,compute.signature)
            f.write_text(json.dumps(d))
            self.assertEqual(compute.profile('amgx')['mpi_ranks'],12)
            with self.assertRaises(ValueError):compute.profile('amgx',dict(name='test',driver='2'))
            (lab/'amgx/lib/libamgxsh.so').write_bytes(b'changed')
            with self.assertRaises(ValueError):compute.profile('amgx')
            d['profiles']['amgx']=pressure.current('amgx',lab,compute.LIBS,compute.signature)
            d['results'][1]['partition']='bad'
            f.write_text(json.dumps(d))
            with self.assertRaises(ValueError):compute.profile('amgx')
            d['results'].pop(1)
            f.write_text(json.dumps(d))
            with self.assertRaises(ValueError):compute.profile('amgx')
    def test_template(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(amgx_solver,'ROOT',Path(tmp)),patch.object(amgx_solver.ctypes,'CDLL') as lib,patch.dict('os.environ'):
            lib.return_value.cuInit.return_value=0
            root=Path(tmp);(root/'lib').mkdir();(root/'lib/libXunAmgx.so').touch()
            sys=root/'system';sys.mkdir()
            (sys/'controlDict').touch()
            (sys/'decomposeParDict').write_text('numberOfSubdomains 12;')
            f=sys/'fvSolution'
            f.write_text('    p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.01; }\n    Phi { $p; }\n')
            amgx_solver.configure(root,'amgx',12)
            self.assertIn('p { solver XunAmgx;',f.read_text())
            self.assertIn('Phi { solver GAMG;',f.read_text())
            with self.assertRaises(ValueError):amgx_solver.configure(root,'amgx',4)
