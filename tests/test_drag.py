"""Check existing OpenFOAM and database evidence without scheduling work."""
import math,unittest
from unittest.mock import patch
import numpy as np
from app import chat_tools,drag,fleet,performance,ride,speed,store,retrieval

class WholeVehicleDrag(unittest.TestCase):
    def test_coefficients(self):
        self.assertTrue(all(x is None for x in drag.coefficients(30,0,2).values()))
        self.assertRaises(ValueError,drag.coefficients,1,540,0)
        self.assertRaises(ValueError,drag.coefficients,1,-1,2)
        self.assertRaises(ValueError,drag.coefficients,float('nan'),540,2)
        x=drag.coefficients(324,540,2)
        self.assertAlmostEqual(x['Cd'],.3)
        self.assertAlmostEqual(x['CdA'],.6)
        self.assertEqual(x['Cd'],x['Cd_wind'])
        f=drag.components(327,300,24,540,2,3)
        self.assertAlmostEqual(f['Cd_pressure']+f['Cd_viscous']+f['Cd_reaction'],327/1080)
        self.assertRaises(ValueError,drag.components,327,300,24,540,2)

    def test_wind_axis(self):
        yaw=-10.
        st=ride.pose(ride.Ride(yaw_deg=yaw).model_dump(),108,2.575)
        a=ride.axes(300,-45,10,5,st)
        sample=performance.anchor(108,'fixture','v1',dict(front_down_N=25,rear_down_N=30,drag_N=300,pitch_Nm=0,**a))
        sample['pose']=st
        with patch.object(performance,'active_sources',return_value=[sample]):
            point=performance.curve('gr86-zn8',[108],{},conditions=dict(candidate=dict(yaw_deg=yaw)))['rows'][0]['b']
        q=540/math.cos(math.radians(yaw))**2
        self.assertAlmostEqual(q,point['q_Pa'])
        v=point['values']
        wind=300*math.cos(math.radians(yaw))-45*math.sin(math.radians(yaw))
        self.assertAlmostEqual(v['Cd_wind'],wind/(q*point['area_m2']))
        self.assertAlmostEqual(v['CdA_wind'],wind/q)
        self.assertAlmostEqual(v['CdA'],300/q)
        self.assertEqual(v['drag_W'],9000)

    def test_missing_and_estimated(self):
        zero,estimated,exact=performance.curve('cayman-987-2',[0,100,108],{})['rows']
        self.assertIsNone(zero['b']['values']['Cd'])
        self.assertIsNone(zero['b']['values']['CdA'])
        p=estimated['b']
        self.assertEqual(p['kind'],'coefficient')
        self.assertAlmostEqual(p['values']['CdA'],p['values']['drag_N']/p['q_Pa'])
        self.assertEqual(exact['b']['kind'],'cfd')
        self.assertAlmostEqual(exact['b']['values']['Cd'],.28155353,7)
        self.assertIsNone(performance.curve('gr86-zn8',[101.3],{},estimate=False)['rows'][0]['b']['values'])

    def test_all_archives(self):
        rows=fleet.directory()
        self.assertTrue(rows)
        for r in rows:
            with self.subTest(run=r['run_id']):
                b=drag.analyse(r);v=b['values']
                self.assertEqual(b['verified_steps'],r['steps'])
                self.assertEqual(b['quality'],r['quality'])
                self.assertAlmostEqual(v['Cd_pressure']+v['Cd_viscous'],v['Cd'],7)
                self.assertAlmostEqual(v['Cd'],r['values']['Cd'],7)
                self.assertAlmostEqual(v['CdA'],r['values']['CdA'],7)
                self.assertLessEqual(b['max_errors']['component_N'],1e-5)
                with store.sql() as c:s=speed.point_values(c,r['run_id'])
                self.assertAlmostEqual(v['CdA'],s['values']['CdA'],7)

    def test_compare_and_agent(self):
        tag='flow-15d8d05b19544c';base='flow-gr86-001'
        a=drag.report(tag,base)
        self.assertAlmostEqual(a['delta']['Cd'],.06318758,7)
        self.assertAlmostEqual(a['delta']['pressure_N'],64.86995,4)
        self.assertEqual(a['candidate']['area_m2'],a['reference']['area_m2'])
        self.assertNotEqual(a['candidate']['projected_m2'],a['candidate']['area_m2'])
        self.assertRaises(ValueError,drag.report,tag,'flow-f825474d4bf846')
        self.assertIn('drag_report',chat_tools.READ)
        self.assertIn('0.40173',chat_tools.summary('drag_report',a))
        m={}
        chat_tools.apply_result({},m,'drag_report',{},a)
        self.assertEqual([r['run_id'] for r in m['citations']],[base,tag])
        c=dict(run_id=base,baseline=base,vehicle_id='gr86-zn8',active_revision_id='',messages=[])
        m={'text':'当前整车阻力系数是多少，给我阻力分解和 CdA'}
        self.assertTrue(retrieval.answer(c,m))
        self.assertIn('331.51 N',m['reply'])

    def test_reject_broken_records(self):
        p=np.array([210.,220.]);v=np.array([9.,9.]);f=p+v;cd=f/1000
        series=(cd,f,p,v)
        db=np.column_stack(([1.,2.],cd,f))
        self.assertEqual(drag.check_series(series,db,500.,2.)['coefficient'],0)
        for i in range(4):
            bad=[x.copy() for x in series];bad[i][0]+=2
            self.assertRaises(ValueError,drag.check_series,bad,db,500.,2.)
        db[1,0]=1.
        self.assertRaises(ValueError,drag.check_series,series,db,500.,2.)
        self.assertRaises(ValueError,drag.table,'# Time pressure_x\n1 20\n1 21',2,['pressure_x'])
        self.assertRaises(ValueError,drag.table,'# Time total_x\n1 20',1,['pressure_x'])
