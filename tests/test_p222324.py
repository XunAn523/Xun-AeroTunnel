"""Read-only evidence and rollback-only integration; no external solver processes."""
from pathlib import Path
import contextlib,tempfile,unittest,math,json,zipfile
from unittest.mock import patch,MagicMock
import numpy as np
from app import store,pgstore,device,device_mesh as mesh,ride,performance as perf,worker,chat_tools,fleet

class RoadTests(unittest.TestCase):
    def test_road_frame(self):
        a=ride.Ride(yaw_deg=6,height_mm=-6,front_mm=4,rear_mm=7,pitch_deg=.3).model_dump()
        st=ride.pose(a,108,2.575)
        self.assertAlmostEqual(st['crosswind_ms'],3.153127,5)
        self.assertAlmostEqual(st['q_Pa'],545.96533,4)
        self.assertAlmostEqual(st['height_mm'],-11.5)
        self.assertGreater(st['front_delta_mm'],st['rear_delta_mm'])
        for lat in (-3.,3.):
            a=ride.Ride(crosswind_ms=lat).model_dump()
            self.assertGreater(abs(ride.pose(a,60,2.4)['yaw_deg']),abs(ride.pose(a,150,2.4)['yaw_deg']))
            self.assertRaises(ValueError,ride.pose,a,0,2.4)
            self.assertRaises(ValueError,ride.pose,a,20,2.4)
        self.assertRaises(ValueError,ride.Ride,yaw_deg=2,crosswind_ms=2)
        self.assertRaises(ValueError,ride.Ride,mode='elastic')
        self.assertRaises(ValueError,ride.Ride,pitch_deg=float('nan'))
    def test_travel(self):
        table=[dict(speed_kmh=60,front_mm=0,rear_mm=2),dict(speed_kmh=150,front_mm=8,rear_mm=12)]
        a=ride.Ride(mode='table',table=table).model_dump()
        s=ride.pose(a,105,2.5)
        self.assertEqual((s['front_mm'],s['rear_mm']),(4,7))
        self.assertRaises(ValueError,ride.pose,a,55,2.5)
        self.assertRaises(ValueError,ride.Ride,mode='table',table=table[::-1])
        self.assertRaises(ValueError,ride.pose,ride.Ride(front_mm=60).model_dump(),108,2.5)
        cfg=ride.Ride(mode='elastic',front_rate=50,rear_rate=60).model_dump()
        extra,error=ride.next_travel(cfg,dict(front_down_N=200,rear_down_N=-60),[0,0])
        self.assertEqual((extra,error),([3,-.75],4))
        self.assertRaises(ValueError,ride.next_travel,cfg,dict(front_down_N=3000,rear_down_N=0),[0,0])
    def test_actual_archive(self):
        rows=fleet.directory()
        for row in rows:
            s=ride.replay(row['run_id'],60,65)
            self.assertEqual(s['vehicle_id'],row['vehicle_id'])
            self.assertAlmostEqual(s['pose']['front_mm']*60,row['values']['front_down_N'])
            self.assertAlmostEqual(s['pose']['rear_mm']*65,row['values']['rear_down_N'])
            self.assertFalse(s['submitted'])
        self.assertEqual(len(rows),15)
        self.assertIn('suspension_replay',chat_tools.READ)
    def test_moving_grid(self):
        for vid in ('gr86-zn8','cayman-987-2'):
            name,g,path=device.inputs(vid)
            p=device.Setup(state='stock',road_only=True,ride={'yaw_deg':-6,'height_mm':-6,'pitch_deg':.3}).model_dump()
            a=device.preflight(vid,p);st=a['pose']
            self.assertTrue(a['valid']);self.assertLess(st['min_body_mm'],g['body_bounds_m'][0][2]*1000+12)
            x=np.array([-1.,0.,1.])
            xx,zz=ride.transform(x,0.,np.zeros_like(x),st)
            np.testing.assert_allclose(x,xx);np.testing.assert_allclose(zz,0)
            xx,zz=ride.transform(x,0.,np.ones_like(x)*.5,st)
            self.assertAlmostEqual(math.hypot(xx[2]-xx[0],zz[2]-zz[0]),2)
            self.assertGreater(zz[0],zz[2])
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                mesh.dictionaries(root,p,g,{},['ground','body','fl','sideLeft','sideRight','far','inlet','outlet'],240,st)
                fields=' '.join((root/'0/U').read_text().split())
                self.assertIn('sideLeft { type pressureInletOutletVelocity;',fields)
                self.assertIn('sideRight { type fixedValue;',fields)
                self.assertIn('ground { type fixedValue; value uniform (20.0 0.0 0.0)',fields)
                self.assertIn('omega '+str(20/g['wheels']['fl']['center_m'][2]),fields)
                self.assertIn('flux_sideRight',(root/'system/controlDict').read_text())
            self.assertRaises(ValueError,device.preflight,vid,dict(p,ride=dict(height_mm=-65)))
    def test_unbalanced_comparison(self):
        rows={'stock':{},'off':{'equilibrium_ok':False},'both':{'equilibrium_ok':False}}
        self.assertEqual(device.contrasts(rows,108),[])
        self.assertEqual(len(rows),3)
    def test_preflight(self):
        cfg=dict(candidate=dict(height_mm=-5,mode='elastic',front_rate=60,rear_rate=65,crosswind_ms=3),reference={})
        a=perf.plan('gr86-zn8',[60,150],{},conditions=cfg)
        self.assertEqual(a['total'],4)
        self.assertEqual(a['max_solves'],10)
        self.assertEqual(a['jobs'][0]['pose']['yaw_deg'],0)
        self.assertGreater(a['jobs'][1]['pose']['yaw_deg'],a['jobs'][3]['pose']['yaw_deg'])
        self.assertRaises(ValueError,perf.plan,'gr86-zn8',[120],{},conditions=cfg,backend='ogl')
        self.assertRaises(ValueError,perf.plan,'gr86-zn8',[0],{},conditions=cfg)
        self.assertRaises(ValueError,perf.plan,'gr86-zn8',[220],{},act={},conditions=cfg)
        self.assertRaises(ValueError,perf.plan,'gr86-zn8',[60,150],{},conditions=dict(candidate={}),key='fail',submit=True,expected=a['plan_id'])
        self.assertIsNone(perf.curve('gr86-zn8',[108],{},conditions=cfg)['rows'][0]['b']['values'])
        self.assertEqual(perf.curve('gr86-zn8',[108],{})['rows'][0]['b']['kind'],'cfd')
        self.assertEqual(perf.plan('cayman-987-2',[0],{},conditions=dict(candidate={}),act={})['total'],2)
    def test_reaction_moments(self):
        s=ride.pose(ride.Ride(pitch_deg=1,height_mm=10).model_dump(),108,2.5)
        a=dict(pa=1200.,area=.1,sign=1,x=-.35,y=.1,z=.1)
        down,m,fx,roll,yaw=next(ride.loads({'fan':a},s))
        self.assertAlmostEqual(math.hypot(down,fx),120)
        self.assertAlmostEqual(m,120*(-.35-.01*s['s']))
        self.assertAlmostEqual(roll,-.1*down)
        self.assertAlmostEqual(yaw,-.1*fx)
    def test_elastic_worker_rollback(self):
        # Real archived forces replayed as a fixed forcing term. Additional side
        # flux records and pressures are synthetic. This is not a new CFD case.
        archive=store.ROOT/'work/active-verification/xa-device-6b6f5492-both.zip'
        if not archive.is_file():self.skipTest('Local archive missing')
        with store.sql() as db,db.transaction(force_rollback=True),tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(archive) as z,contextlib.ExitStack() as stack:
            root=Path(tmp);(root/'jobs').mkdir()
            for module in (device,store,pgstore,perf):
                stack.enter_context(patch.object(module,'sql',side_effect=lambda *a,**kw:contextlib.nullcontext(db)))
            for module in (device,store):
                stack.enter_context(patch.object(module,'WSROOT',root))
            stack.enter_context(patch.object(device,'DATA',root))
            args=dict(vid='gr86-zn8',speeds=[72],parts={},act=dict(state='both'),ref_state='both',
                      conditions=dict(candidate=dict(mode='elastic',front_rate=60,rear_rate=65,yaw_deg=5)))
            preview=perf.plan(**args)
            submit=lambda key:perf.plan(**args,submit=True,key=key,expected=preview['plan_id'])
            key=store.uid('rollback')
            batch=submit(key);self.assertEqual(batch['batch_id'],submit(key)['batch_id'])
            self.assertEqual(submit(key+'a')['counts']['shared'],1)
            jid=batch['jobs'][0]['job_id'];j=store.get('job',jid,db)
            self.assertEqual(j['total_steps'],960)
            def build(work,p,g,stl,steps,extra):
                m=json.loads(z.read('info.json'))
                m.update(steps=240,pose=ride.pose(p['ride'],p['speed_kmh'],g['wheelbase_m'],extra),
                         probe=dict(z_m=.01,ids=[[0]]))
                return m
            def fake(args,stdout,**kw):
                case=root/args[-2]
                self.assertIn(case.name,['pass-1','pass-2','pass-3','pass-4'])
                self.assertEqual(case.parent.name,jid)
                proc=MagicMock(pid=123,returncode=0);proc.__enter__.return_value=proc;proc.poll.return_value=0
                if args[-1]=='checkMesh':stdout.write(z.read('log.check'))
                else:
                    for name in z.namelist():
                        if name.startswith('postProcessing/') and '/0/' in name and name.endswith('.dat'):
                            path=case/name;path.parent.mkdir(exist_ok=True,parents=True)
                            path.write_bytes(z.read(name)+b'\n'+z.read(name.replace('/0/','/100/')))
                    for side,q in [('sideLeft',-25),('sideRight',25)]:
                        directory=case/'postProcessing'/('flux_'+side)/'0';directory.mkdir(parents=True)
                        (directory/'flux.dat').write_text(''.join(f'{i} {q}\n' for i in range(1,241)))
                    (case/'240').mkdir()
                    (case/'240/p').write_text('internalField uniform 0;')
                    stdout.write(z.read('log.resume'))
                return proc
            stack.enter_context(patch.object(mesh,'build',side_effect=build))
            stack.enter_context(patch('app.device.subprocess.Popen',side_effect=fake))
            upload=stack.enter_context(patch('app.publication.upload'))
            worker.run_job(j)
            done=store.get('job',jid,db)
            self.assertEqual(done['stage'],'completed',done.get('error'))
            result=store.get('device_result',jid,db)
            self.assertEqual(len(result['suspension']),2)
            self.assertTrue(result['equilibrium_ok'])
            self.assertEqual(done['step'],480)
            self.assertEqual(result['flux_m3s']['sideLeft'],-25)
            self.assertGreater(result['dynamic_pressure_Pa'],240)
            a=perf.curve('gr86-zn8',[72,90],{},act=args['act'],ref_state='both',conditions=args['conditions'])
            p=a['rows'][0]['a']
            self.assertTrue(math.isfinite(p['values']['side_N']))
            self.assertAlmostEqual(p['pose']['front_mm'],result['pose']['front_mm'])
            self.assertIsNone(a['rows'][1]['a']['values'])
            self.assertEqual(perf.batch_detail(batch['batch_id'])['done'],1)
            store.put('device_result',jid,dict(result,equilibrium_ok=False),db)
            self.assertIsNone(perf.curve('gr86-zn8',[72],{},act=args['act'],ref_state='both',conditions=args['conditions'])['rows'][0]['b']['values'])
            upload.assert_called_once()
