"""No solver is launched. PG dispatch checks use a rollback-only transaction."""
import contextlib, json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import compute,speed,pgstore
from app.database import sql
from app.store import PG,get
from tools import gpu_solver

class AdapterTests(unittest.TestCase):
    def test_disabled(self):
        with tempfile.TemporaryDirectory() as d,patch.object(compute,'LAB',Path(d)):
            self.assertEqual(compute.profile('cpu')['mpi_ranks'],12)
            for x in ['petsc','ogl','../../bad']:
                with self.assertRaises(ValueError):compute.profile(x)

    def test_cache_keys(self):
        self.assertEqual(speed.source_key('mesh',900),speed.digest(['mesh',900,0]))
        self.assertEqual(len({speed.source_key('mesh',900,k) for k in [None,'pet','ogl']}),3)
        with self.assertRaises(ValueError):speed.check_backend(dict(backend='cpu',backend_hash='gpu'))

    def test_pressure_only(self):
        orig='    p\n    {\n        solver GAMG;\n        smoother GaussSeidel;\n        tolerance 1e-7;\n        relTol 0.01;\n    }\n    Phi { $p; }\n    U { solver smoothSolver; }'
        for e in ['cpu','ogl','petsc']:
            with tempfile.TemporaryDirectory() as d,patch.object(gpu_solver,'cuda_check'):
                root=Path(d)
                s=root/'system';s.mkdir()
                (s/'fvSolution').write_text(orig)
                (s/'controlDict').write_text('application simpleFoam;')
                (s/'decomposeParDict').write_text('numberOfSubdomains 12;')
                gpu_solver.configure(root,e,gpu_solver.RANKS[e])
                txt=(s/'fvSolution').read_text()
                if e=='cpu':
                    self.assertEqual(txt,orig);continue
                self.assertIn('GAMG',txt.split('Phi')[1])
                self.assertIn('solver smoothSolver;',txt)
                self.assertIn('aijcusparse' if e=='petsc' else 'executor cuda',txt)
                self.assertIn(gpu_solver.LIBS[e],(s/'controlDict').read_text())
                with self.assertRaises(ValueError):gpu_solver.configure(root,e,4)

    def test_evidence(self):
        row='GAMG:  Solving for p, Initial residual = 0.002, Final residual = 0.00001, No Iterations 9\nEnd\n'
        gpu_solver.check_log('cpu',row,1)
        for engine in ['petsc','ogl']:
            with self.assertRaises(RuntimeError):gpu_solver.check_log(engine,row,1)
        for bad in [row.replace('End',''),row.replace('0.002','nan'),row.replace('Iterations 9','Iterations 1000')]:
            with self.assertRaises(RuntimeError):gpu_solver.check_log('cpu',bad,1)

    def test_no_false_gpu_claims(self):
        with self.assertRaises(RuntimeError):gpu_solver.verify_device('petsc','', 'MatMult 1 100\nKSPSolve 1 0')
        with self.assertRaises(RuntimeError):gpu_solver.verify_device('ogl','GAMG: Solving for p,')
        with self.assertRaises(RuntimeError):gpu_solver.check_log('petsc','PETSc-cg: Solving for p, Initial residual = 0.002, Final residual = 0.005, No Iterations 2\nEnd\n',1)
        gpu_solver.verify_device('ogl','BJcudaGKOCG: Solving for p,')
        gpu_solver.verify_device('petsc','','MatMult 1 100\nKSPSolve 1 99')

    def test_versioned_environment(self):
        with tempfile.TemporaryDirectory() as d,patch.object(compute,'LAB',Path(d)):
            root=Path(d)
            (root/'lib').mkdir()
            plugin=root/'lib/libOGL.so'
            plugin.write_bytes(b'test')
            (root/'env').write_bytes(b'test')
            row=dict(passed=True,mpi_ranks=12,vehicles=['cayman-987-2','gr86-zn8'],
                     environment_sha=compute.sha(root/'env'),library_sha=compute.sha(plugin),
                     solver_sha=compute.sha(compute.ROOT/'tools/gpu_solver.py'))
            (root/'qualified.json').write_text(json.dumps(dict(engines=dict(ogl=row))))
            self.assertEqual(compute.profile('ogl')['mpi_ranks'],12)
            plugin.write_bytes(b'changed')
            with self.assertRaises(ValueError):compute.profile('ogl')

    def test_comparison_limits(self):
        from tools.gpu_qualify import compare
        cpu=dict(state_sha='old',source='a',vehicle='Toyota GR86',kmh=90,steps=100,cells=1247741,
                 drag_N=200.,front_N=-120.,rear_N=.2,Cd=.32,solve_s=80.)
        result=compare(cpu,dict(cpu,solve_s=90.,front_N=-122.,rear_N=-.6))
        self.assertTrue(result['passed'])
        self.assertAlmostEqual(result['speedup'],80/90)
        for bad in [dict(Cd=.33),dict(front_N=-123.),dict(rear_N=1.5),dict(drag_N=202.5),dict(drag_N=float('nan'))]:
            self.assertFalse(compare(cpu,dict(cpu,**bad))['passed'])
        for bad in [dict(state_sha='diff'),dict(kmh=108),dict(cells=1308132)]:
            with self.assertRaises(ValueError):compare(cpu,dict(cpu,**bad))

    def test_system_offline(self):
        with patch.object(compute,'nvidia',return_value=None),patch.object(compute,'_when',-100),patch.object(compute,'PG',False):
            d=compute.sample()
            self.assertEqual(d['options'],['cpu'])
            self.assertIsNone(d['gpu'])

@unittest.skipUnless(PG,'V2 only')
class StudyTests(unittest.TestCase):
    def test_separate_receipts_and_runs(self):
        with sql(True) as c,c.transaction(force_rollback=True):
            @contextlib.contextmanager
            def scoped(*args,**kwargs):yield c
            def profiles(b):
                if b=='cpu':return dict(backend=b,mpi_ranks=12)
                return dict(backend=b,mpi_ranks=gpu_solver.RANKS[b],backend_hash=speed.digest([b]))
            with patch.object(pgstore,'sql',scoped),patch.object(speed,'sql',scoped),patch.object(compute,'profile',profiles):
                for car in ['gr86-zn8',speed.STOCK]:
                    def submit(b,key):
                        return speed.plan(car,[108,95.2],{'rear_wing':{}},[],'',True,key,b)
                    a=submit('cpu','cpu-test-'+car)
                    p=submit('petsc','petsc-test-'+car)
                    o=submit('ogl','ogl-test-'+car)
                    self.assertGreaterEqual(a['counts']['cached'],2)
                    self.assertEqual(p['counts']['new'],4)
                    self.assertEqual(o['counts']['new'],4)
                    self.assertEqual([s['key'] for s in a['series']],[s['key'] for s in o['series']])
                    for study in [p,o]:
                        j=get('job',study['points'][0]['job_id'],c)
                        self.assertEqual(j['backend'],study['backend'])
                        self.assertEqual(speed.check_backend(j)['mpi_ranks'],j['mpi_ranks'])
                    self.assertEqual(submit('ogl','same-'+car)['counts']['shared'],4)
                    with self.assertRaises(ValueError):submit('petsc','ogl-test-'+car)
                    sid=p['study_id']
        self.assertIsNone(get('speed_study',sid,missing=True))

if __name__=='__main__':unittest.main()