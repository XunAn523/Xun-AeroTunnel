"""All DB mutations rolled back. Does not launch OpenFOAM, sampling or training."""
import contextlib,unittest,itertools,tempfile,json
from pathlib import Path
from unittest.mock import patch
from app import device,device_mesh,diagnostics,convergence,pgstore,chat_tools,fleet,store,retrieval

class ActiveTests(unittest.TestCase):
    def test_window_contract(self):
        rows=fleet.directory()
        self.assertEqual(len(rows),15)
        n=0;changes=[]
        for a,b in itertools.combinations(rows,2):
            d=diagnostics.assess(a,b)
            if d['reason']:continue
            for k,m in d['metrics'].items():
                n+=1
                self.assertAlmostEqual(m['trend']['deltas'][1],m['delta'])
                if m['trend']['verdict']=='方向不稳定':changes.append(k)
        self.assertEqual((n,changes),(96,['drag_N']))
        self.assertEqual(len(convergence.replay('cayman-qv8oi07i')['chart']),33)
        rows=[(i,2.,1.,3.,10.,-1.) for i in range(801,1001)]
        self.assertTrue(convergence.evaluate(rows,2)['complete'])
        self.assertFalse(convergence.evaluate(rows,1)['complete'])
        self.assertFalse(convergence.evaluate(rows[1:],2)['complete'])
        self.assertFalse(convergence.evaluate(rows[:-1]+[rows[-2]],2)['complete'])
    def test_vehicles(self):
        for vid in ('cayman-987-2','gr86-zn8'):
            a=device.preflight(vid,{})
            b=device.preflight(vid,{'state':'off'})
            self.assertTrue(a['valid'])
            self.assertEqual(a['group'],b['group'])
            self.assertEqual(a['cells'],b['cells'])
            self.assertFalse(device.preflight(vid,{'gap_mm':140})['valid'])
            alt=device.preflight(vid,{'exhaust':'right','curtains':'ends','speed_kmh':0})
            self.assertNotEqual(alt['group'],a['group'])
            self.assertLess(alt['cells'],a['cells'])
        self.assertRaises(ValueError,device.Setup.model_validate,dict(fan_pa=float('inf')))
        self.assertRaises(ValueError,device.Setup.model_validate,dict(efficiency=0))
        self.assertRaises(ValueError,device.Setup.model_validate,dict(cmd='training'))
    def test_dual_duct_and_zero_speed(self):
        name,g,body=device.inputs('gr86-zn8')
        for state in device.STATES:
            p=device.Setup(state=state,speed_kmh=0).model_dump()
            a=device_mesh.layout(g,body,p)
            axes,cells,patches,fans,boxes=device_mesh.grid(g,body,p,a)
            self.assertEqual(len(fans),0 if state=='stock' else 7)
            with tempfile.TemporaryDirectory() as t:
                cuts={n:{} for n,*_ in fans}
                root=Path(t)
                device_mesh.dictionaries(root,p,g,cuts,['ground','body','inlet','outlet',*[n+'0' for n in cuts]],240)
                self.assertEqual(sum(x['pa']>0 for x in cuts.values()),dict(stock=0,off=0,extract=1,curtain=6,both=7)[state])
                self.assertNotIn('forceCoeffs',(root/'system/controlDict').read_text())
                self.assertNotIn('magUInf',(root/'system/controlDict').read_text())
                self.assertIn('pressureInletOutletVelocity',(root/'0/U').read_text())
    def test_chat(self):
        c={'run_id':'flow-gr86-001'}
        for text,phrase in [('收敛回放','末 50'),('GR86 风道预检','未提交')]:
            m=dict(text=text);self.assertTrue(retrieval.answer(c,m));self.assertIn(phrase,m['reply'])
        self.assertIn('device_submit',chat_tools.CONFIRM)
        self.assertTrue({'diagnostics_replay','device_result','study_budget','device_preflight'}<=chat_tools.READ)
    def test_isolated_queue(self):
        with store.sql() as c,c.transaction(force_rollback=True),patch.object(pgstore,'sql',side_effect=lambda *a:contextlib.nullcontext(c)):
            key=store.uid('trial')
            a=device.submit('gr86-zn8',{},key)
            b=device.submit('gr86-zn8',{},key+'2')
            self.assertEqual(a['job_id'],b['job_id'])
            self.assertTrue(b['deduplicated'])
            self.assertIsNone(a['run_id'])
            self.assertEqual(a['total_steps'],240)
            self.assertRaisesRegex(ValueError,'重新预检',device.submit,'gr86-zn8',{},key,'bad')
            self.assertEqual(c.execute("select count(*) from case_catalog").fetchone()[0],15)
    def test_verified_evidence(self):
        refs=device.budget('gr86-zn8',{})['evidence']
        if not refs:self.skipTest('No local verification fixture')
        r=device.result(refs[0]['id'])
        d=r['comparisons'][0]
        self.assertAlmostEqual(d['values']['down_N'],59.25776,4)
        for row in r['results'].values():
            self.assertFalse(row['engineering_release'])
            self.assertFalse(row['training_eligible'])
            self.assertTrue(row['stability']['complete'])
            self.assertAlmostEqual(row['wall_down_N']+row['reaction_down_N'],row['values']['down_N'])
            self.assertAlmostEqual(row['values']['front_down_N']+row['values']['rear_down_N'],row['values']['down_N'])
            self.assertEqual(row['steps'],240)
            self.assertLess(row['mass_error_ratio'],.01)
            self.assertEqual(len(row['slice']['pressure_Pa']),32)
        self.assertIsNone(r['results']['both']['electric_W'])
        self.assertEqual(r['results']['off']['fluid_W'],0.)
        self.assertEqual(d['trends']['down_N']['verdict'],'幅度依赖窗口')

    def test_static_and_reverse(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);n=240
            meta=dict(steps=n,cell_count=2,probe=dict(z_m=.025,ids=[[0,1]]),
                      fans={'main':dict(pa=600.,area=.1,sign=1,x=-.5)})
            def emit(key,name,data):
                path=root/'postProcessing'/key/'0'/name
                path.parent.mkdir(exist_ok=True,parents=True)
                path.write_text(''.join(f'{s} {data}\n' for s in range(1,n+1)))
            emit('loads','force.dat','4 0 -40')
            emit('loads','moment.dat','0 0 0')
            for key in ('inlet','outlet','far'):emit('flux_'+key,'flow.dat','0')
            (root/'240').mkdir()
            (root/'240/p').write_text('internalField uniform 0;')
            self.assertEqual(device.gap_field(root,meta,240)['pressure_Pa'],[[0.,0.]])
            def analyse(q):
                emit('flux_main0','flow.dat',str(q))
                return device.analyse(root,meta,dict(speed_kmh=0.,efficiency=.6),
                   dict(wheelbase_m=2.,area_m2=2.),'Solving for p, Initial residual = 0.0004, Final residual = 0','')
            a=analyse(1.5)
            for k in ('Cd','Cl','mass_error_ratio'):self.assertIsNone(a[k])
            self.assertEqual(a['fluid_W'],900.)
            self.assertEqual(a['electric_W'],1500.)
            self.assertEqual(a['values']['front_down_N'],65.)
            self.assertEqual(a['values']['rear_down_N'],35.)
            b=analyse(-.5)
            self.assertTrue(any('回流' in w for w in b['warnings']))
            for k in ('fluid_W','electric_W'):self.assertIsNone(b[k])
            self.assertIsNone(b['fans']['main']['fluid_W'])
    def test_profile_and_chat_target(self):
        _,g,body=device.inputs('gr86-zn8')
        with patch('app.vehicles.restore',return_value={**g,'wheels':{}}):
            self.assertRaisesRegex(ValueError,'四轮',device.preflight,'gr86-zn8',{})
        m={'text':'收敛回放 flow-gr86-001'}
        self.assertTrue(retrieval.answer({'run_id':'cayman-qv8oi07i'},m))
        self.assertEqual(m['fact_ids'],['flow-gr86-001'])
        m={'text':'Cayman S 收敛回放'}
        self.assertTrue(retrieval.answer({'run_id':'flow-gr86-001'},m))
        self.assertIn('不符',m['reply'])

    def test_worker_offline_replay(self):
        # Use captured real flux/force logs, fake the external executables and field file.
        # Route every DB operation into the uncommitted test transaction.
        import zipfile
        from app import worker,progress
        from unittest.mock import MagicMock
        archive=store.ROOT/'work/active-verification/xa-device-6b6f5492-both.zip'
        if not archive.is_file():self.skipTest('Local solver fixture absent')
        with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(archive) as z,store.sql() as db,db.transaction(force_rollback=True),contextlib.ExitStack() as stack:
            root=Path(tmp);(root/'jobs').mkdir()
            for module in (device,store,pgstore):
                stack.enter_context(patch.object(module,'sql',side_effect=lambda *a,**kw:contextlib.nullcontext(db)))
            for module in (device,store):
                stack.enter_context(patch.object(module,'WSROOT',root))
            for module in (device,progress):
                stack.enter_context(patch.object(module,'DATA',root))
            j=device.submit('gr86-zn8',dict(efficiency=.7132),store.uid('replay'))
            self.assertFalse(j.get('deduplicated'))
            jid=j['job_id'];case=root/jid
            def build(*args):
                m=json.loads(z.read('info.json'));m.update(steps=240,probe=dict(z_m=.01,ids=[[0]]))
                return m
            def replay(args,stdout,**kwargs):
                proc=MagicMock(pid=123,returncode=0)
                proc.__enter__.return_value=proc
                proc.poll.return_value=0
                self.assertIn(args[-1],['checkMesh','simpleFoam'])
                if args[-1]=='checkMesh':stdout.write(z.read('log.check'))
                else:
                    for name in z.namelist():
                        if name.startswith('postProcessing/') and '/0/' in name and name.endswith('.dat'):
                            path=case/name;path.parent.mkdir(exist_ok=True,parents=True)
                            path.write_bytes(z.read(name)+b'\n'+z.read(name.replace('/0/','/100/')))
                    (case/'240').mkdir()
                    (case/'240/p').write_text('internalField uniform 0;')
                    stdout.write(z.read('log.resume'));stdout.flush()
                    current=progress.snapshot(device.get('job',jid))
                    self.assertEqual(current['step'],240)
                    self.assertEqual(len(current['stability']['chart']),200)
                return proc
            stack.enter_context(patch('app.device.mesh.build',side_effect=build))
            stack.enter_context(patch('app.device.subprocess.Popen',side_effect=replay))
            upload=stack.enter_context(patch('app.publication.upload'))
            worker.run_job(j)
            done=device.get('job',jid)
            self.assertEqual(done['stage'],'completed',done.get('error'))
            upload.assert_called_once()
            r=device.result(jid)['results']['both']
            self.assertAlmostEqual(r['values']['down_N'],-38.63803,4)
            self.assertFalse(r['training_eligible'])
            self.assertEqual(db.execute("select count(*) from case_catalog").fetchone()[0],15)
