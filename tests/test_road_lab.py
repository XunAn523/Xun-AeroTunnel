"""Engineering limits, generic vehicles and tool boundaries. No persistent changes."""
import contextlib, unittest
from unittest.mock import patch
import numpy as np
from app import road_lab as lab,store
from app.spec import normalize

class RoadLab(unittest.TestCase):
    def setUp(self):
        self.vid='fixture-car'
        self.g=dict(source_sha256='unit',stl_sha256={'body':'body'},wheelbase_m=2.9,
            wheels={k:dict(center_m=[x,y,.35],width_m=.25,radius_m=.35)
                    for k,(x,y) in zip(lab.ORDER,[(x,y) for x in (-1.45,1.45) for y in (-.82,.82)])},
            body_bounds_m=[[-2.34,-1,.14],[2.43,1,1.7]])
        self.rows=[]
        for target,method,result in [
          (lab.speed,'car_spec',('generic',self.g)),(lab,'revision',()),
          (lab,'records',self.rows),(lab,'underside',np.array([[0.],[0.],[.14]]))]:
            m=patch.object(target,method,return_value=result)
            m.start();self.addCleanup(m.stop)
        self.parts=normalize({'rear_wing':{}})
        self.base=dict(parameters={},speed_kmh=100.,run_id='base',values=dict(zip(lab.KEYS,[20.,30.,90.])),
            source_sha256='unit',quality='QUALITY_WARNING',density_kg_m3=1.2,profile_id='unit',solver='cpu',
            backend='cpu',backend_hash='same',step_window=[901,1000],vehicle_id=self.vid,area_m2=2.,wheelbase_m=2.9,yaw_deg=0)
    def test_inertia_without_cfd(self):
        d=lab.response(self.vid,scenario='brake',settings={'front_pct':57})
        self.assertEqual(d['source'],'unavailable')
        self.assertIsNone(d['values'])
        self.assertFalse(d['submitted'] or d['training_eligible'])
        self.assertLessEqual(d['min_body_gap_mm'],min(f['gap_mm'] for f in d['frames']))
        self.assertAlmostEqual(d['min_body_gap_mm'],min(f['gap_mm'] for f in [*d['frames'],*d['keyframes'].values()]))
        self.assertLess(d['frames'][90]['pitch_deg'],0.)
        self.assertTrue(d['events'])
    def test_stopped_vehicle(self):
        d=lab.response(self.vid,scenario='left',kmh=0,settings={})
        self.assertAlmostEqual(d['min_body_gap_mm'],140)
        self.assertEqual(d['peak_travel_mm'],0.)
        self.assertEqual(d['frames'][-1]['kmh'],0.)
    def test_invalid(self):
        for x in [dict(mass_kg=500,unsprung_kg=95,front_pct=29),dict(cg_mm=float('nan')),dict(front_rate=-1),dict(unknown=0)]:
            with self.assertRaises(ValueError):lab.params(x)
        for x in [dict(kmh=-1),dict(kmh=241),dict(run_id='other'),dict(scenario='invalid')]:
            with self.assertRaises(ValueError):lab.response(self.vid,settings={},**x)
    def test_estimate_vs_evidence(self):
        self.rows.append(self.base)
        d=lab.preview(self.vid,kmh=50,settings={})
        self.assertEqual(d['source'],'square')
        self.assertAlmostEqual(d['values']['drag_N'],22.5)
        d=lab.preview(self.vid,kmh=100,settings={},parts=self.parts)
        self.assertEqual(d['source'],'estimate')
        self.assertEqual(d['wings']['rear_wing']['source'],'plate')
        self.assertAlmostEqual(d['delta']['front_down_N']+d['delta']['rear_down_N'],d['wings']['rear_wing']['down_N'])
        d=lab.preview(self.vid,kmh=100,settings={},parts={**self.parts,'rear_diffuser':{}})
        self.assertIsNone(d['delta']);self.assertIsNone(d['values'])
        self.assertEqual(d['source'],'unavailable')
    def test_agent_preserves_basis(self):
        from app import chat_tools as bridge
        self.rows.append(self.base)
        d=lab.preview(self.vid,kmh=100,settings={},parts=self.parts)
        x=bridge.evidence('engineering_preview',d)
        self.assertEqual(x['load_basis'],'estimate')
        self.assertEqual(x['wings']['rear_wing']['load_basis'],'plate')
        self.assertIn('孤立平板',bridge.summary('engineering_preview',d))
        ctx=dict(vehicle_id=self.vid,run_id='base',parts=self.parts)
        tools={'engineering_preview':dict(schema=dict(properties=dict(vehicle_id={},run_id={},parts={})))}
        def args():return bridge.scoped(tools,'engineering_preview',{},ctx,'','')
        self.assertEqual(args()['parts'],self.parts)
        ctx['inspected_run']='other'
        self.assertEqual(args()['run_id'],'other')
        self.assertNotIn('parts',args())
    def test_no_cross_profile_comparison(self):
        self.rows.extend([self.base,dict(self.base,parameters=normalize({'rear_diffuser':{}}),run_id='diffuser',
                            speed_kmh=90,profile_id='different')])
        d=lab.preview(self.vid,run_id='diffuser',settings={})
        self.assertEqual(d['source'],'archive')
        self.assertIsNone(d['delta'])
    def test_central_point_load(self):
        p=self.parts['rear_wing'];c=lab.params({})
        a=lab.bending(p,np.array([400.]),np.array([100.]),c)
        self.assertAlmostEqual(a['support_N'][0],200.)
        self.assertAlmostEqual(a['support_N'][1],200.)
        gap=p['spacing_mm']/1000;h=p['height_mm']/1000
        shortening=200*h/(c.bracket_E_GPa*1000*c.bracket_area_mm2)
        theory=400*gap**3/(48*c.wing_E_GPa*10*c.wing_I_cm4)
        self.assertAlmostEqual(a['z_mm'][32],1000*(theory+shortening))
        self.assertAlmostEqual(a['bending_MPa'],400*gap/4*c.wing_c_mm/(10*c.wing_I_cm4))
        self.assertTrue(a['valid_small_deflection'])
        weak=lab.bending(p,np.array([400.]),np.array([100.]),lab.params({'wing_I_cm4':.05}))
        self.assertFalse(weak['valid_small_deflection'])
        with self.assertRaises(ValueError):
            lab.bending(dict(p,spacing_mm=p['span_mm']),np.ones(10),np.ones(10),c)
    @unittest.skipUnless(store.PG,'PostgreSQL only')
    def test_saved_rig_is_scoped_rollback(self):
        from app import pgstore
        with store.sql(True) as conn,conn.transaction(force_rollback=True),patch.object(pgstore,'sql',side_effect=lambda *a:contextlib.nullcontext(conn)):
            lab.rig(self.vid,{'front_pct':58})
            self.assertEqual(lab.rig(self.vid)['settings']['front_pct'],58)
            self.assertFalse(lab.rig('fixture-car-b')['saved'])
        self.assertFalse(lab.rig(self.vid)['saved'])
    @unittest.skipUnless(store.PG,'PostgreSQL only')
    def test_view_control(self):
        from app import views
        with patch.object(views,'send',return_value={}) as send:
            for kwargs in [dict(origin=[0.,1.]),dict(radius_m=-.2),dict(radius_m=1),dict(speed_kmh=400)]:
                with self.assertRaises(ValueError):views.view_set_lab('smoke',**kwargs)
            send.assert_not_called()
            with self.assertRaises(ValueError):views.view_set_lab('tracers',view_id='desk')
            views.view_set_lab('smoke',view_id='desk')
            self.assertEqual(send.call_args.args[2]['source'],'gpu')
            self.assertEqual(send.call_args.args[2]['emitter'],'tunnel')
            views.view_set_lab('smoke',origin=[.1,.5,.3],view_id='desk')
            self.assertEqual(send.call_args.args[2]['emitter'],'point')
            views.view_set_lab('smoke',emitter='floor',paused=True,view_id='desk')
            self.assertEqual(send.call_args.args[:2],('desk','lab'))
            self.assertTrue(send.call_args.args[2]['paused'])
if __name__=='__main__':unittest.main()
