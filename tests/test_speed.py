"""Run in the V2 environment with 'python -m tests.test_speed' or unittest discover.
Database integration runs under a rollback-only transaction. It never starts CFD.
"""
from pathlib import Path
import unittest,contextlib,sys,json,zipfile,tempfile
from unittest.mock import patch
from app import speed,progress,pgstore
from app.database import sql
from app.store import DATA,PG,get,ROOT
from app.spec import BASE

class InputTests(unittest.TestCase):
    def test_ticks(self):
        self.assertEqual(speed.ticks([240,90.1,20,108,90.1]),[200,901,1080,2400])
        for values in [[],[19.9],[240.1],[0],[31.09],[float('nan')],[float('inf')],list(range(20,81))]:
            with self.assertRaises(ValueError):speed.ticks(values)

    def test_progress_and_log_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'vehicle-runs/flow-0123456789abcd';p.mkdir(parents=True)
            text='CASE /home/aero/aero-runs/cayman-12345678\n'
            (p/'mesh.log').write_text(text)
            d=root/'cayman-12345678';d.mkdir()
            snappy=d/'log.snappyHexMesh';snappy.write_text('Layer addition iteration 6\nMesh with layers : cells:27800\n')
            job=dict(job_id=p.name,vehicle_id='gr86-zn8',mode='solve',stage='meshing',created=0,step=0,updated=0)
            with patch.object(progress,'DATA',root),patch.object(progress,'WSROOT',root):
                l=progress.logs(job,'log.snappyHexMesh')
                self.assertIn('log.snappyHexMesh',l['stages'])
                self.assertEqual(l['text'],snappy.read_bytes().decode())
                with self.assertRaises(ValueError):progress.logs(job,'../../metadata')
                job.update(stage='solving')
                file=d/'log.simpleFoam';file.write_text('Time = 12\nSolving for p, Initial residual = 0.04,\n')
                l=progress.logs(job)
                self.assertEqual(l['progress']['step'],12)
                self.assertEqual(l['progress']['residual_p'],'0.04')
                with file.open('a') as f:f.write('Time = 13\n')
                self.assertEqual(progress.logs(job,l['stage'],l['cursor'])['text'].strip(),'Time = 13')
                self.assertEqual(progress.logs(job,l['stage'],0)['text'],file.read_bytes().decode())

@unittest.skipUnless(PG,'requires V2 PostgreSQL')
class FleetTests(unittest.TestCase):
    def test_plans(self):
        for car in [speed.STOCK,'gr86-zn8']:
            study=speed.plan(car,[90,108,90,120.3],{'rear_wing':{}},[],'')
            self.assertEqual(study['total'],6)
            self.assertEqual(study['speeds_kmh'],[90.,108.,120.3])
            self.assertTrue(study['series'][0]['legacy_run'])
            self.assertTrue(study['series'][1]['legacy_run'])
            self.assertEqual(len(speed.plan(car,[108],{'rear_wing':{}},['rear_wing'],'')['series']),1)
        with self.assertRaises(ValueError):speed.plan('gr86-zn8',[108],{},[],BASE)
        with self.assertRaises(ValueError):speed.plan('gr86-zn8',[108],{'rear_wing':{'span_mm':1}},[],'')

    def test_unpublished_import(self):
        _,g=speed.car_spec('gr86-zn8')
        vid='car-'+'0'*18
        with patch.object(speed,'car_spec',return_value=('Imported',g)):
            b=speed.plan(vid,[72,90,108,144,180],{'rear_wing':{}},[],'')
            self.assertEqual(b['total'],10)
            self.assertEqual(b['counts']['new'],10)
            self.assertTrue(b['series'][1]['anchor'].startswith('geometry-'))
            self.assertTrue(b['series'][1]['asset'].startswith('asm-'))

    def test_transaction(self):
        # Intercept only this test process's SQL contexts, never the production worker.
        with sql(True) as c,c.transaction(force_rollback=True):
            @contextlib.contextmanager
            def scoped(*args,**kwargs):yield c
            with patch.object(pgstore,'sql',scoped),patch.object(speed,'sql',scoped):
                args=('gr86-zn8',[71.3,108,126.7],{'rear_wing':{}},[],'',True)
                a=speed.plan(*args,'speed-test-rollback')
                sid=a['study_id']
                self.assertEqual(speed.plan(*args,'speed-test-rollback')['study_id'],sid)
                self.assertEqual(a['counts'],dict(new=4,cached=2,shared=0))
                pair=speed.detail(sid)['pairs'][1]
                self.assertIsNotNone(pair['delta'])
                self.assertAlmostEqual(pair['delta']['down_N'],pair['delta']['front_down_N']+pair['delta']['rear_down_N'],places=5)
                jid=a['points'][0]['job_id']
                speed.control(sid,'pause')
                self.assertTrue(get('job',jid,c)['speed_paused'])
                other=speed.plan(*args)
                self.assertEqual(other['counts']['shared'],4)
                self.assertFalse(get('job',jid,c)['speed_paused'])
                speed.control(other['study_id'],'cancel')
                self.assertEqual(get('job',jid,c)['stage'],'queued')
                self.assertTrue(get('job',jid,c)['speed_paused'])
                speed.control(sid,'resume')
                speed.control(sid,'cancel')
                self.assertEqual(get('job',jid,c)['stage'],'cancelled')
                speed.control(sid,'retry')
                b=speed.detail(sid)
                self.assertEqual(sum(p['stage']=='queued' for p in b['points']),4)
                self.assertNotEqual(b['points'][0]['job_id'],jid)
                self.assertEqual(speed.detail(other['study_id'])['points'][0]['stage'],'cancelled')
        self.assertIsNone(get('speed_study',sid,missing=True))

if __name__=='__main__':unittest.main()
