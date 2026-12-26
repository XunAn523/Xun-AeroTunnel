"""Read-only fixtures for dynamic views and discrete contact arithmetic."""
import unittest, json, struct
from unittest.mock import patch
import numpy as np
from tests import test_road_lab as fixtures
from app.road_loads import Curve,KEYS
from app import road_lab as lab,road_clearance as gap,road_motion as motion

class Dynamic(unittest.TestCase):
    setUp=fixtures.RoadLab.setUp
    def test_locked_curve(self):
        lo=self.base
        hi=dict(lo,run_id='hi',speed_kmh=200.,values=dict(zip(KEYS,[160.,80.,400.])))
        bad=[dict(hi,speed_kmh=150.,**{k:v}) for k,v in [('source_sha256','other'),('parameters',self.parts),('recipe','other'),('density_kg_m3',1.1),('yaw_deg',2),('step_window',[800,900]),('backend_hash','new')]]
        f=Curve(bad+[hi],lo)
        self.assertEqual(f.ids,['base','hi'])
        self.assertEqual(f.at(200)[0],(160,80,400))
        self.assertEqual(f.at(0)[1],'still')
        self.assertEqual(f.at(90,True)[0],None)
        np.testing.assert_allclose(f.at(50)[0],(5.,7.5,22.5))
        self.assertEqual(f.at(150)[1],'coefficient')
        self.assertAlmostEqual(f.at(150)[0][0],67.5)
    def test_uncovered_and_stopped(self):
        self.rows.append(self.base)
        d=lab.response(self.vid,kmh=100,settings={},strict=True,backend='cpu')
        self.assertTrue(all(f['front_N'] is None and f['drag_N'] is None for f in d['frames']))
        self.assertEqual(lab.preview(self.vid,kmh=0,settings={})['source'],'still')
        d=lab.response(self.vid,kmh=100,scenario='steady',settings={},strict=True,backend='cpu')
        self.assertTrue(all(f['front_N']==20 for f in d['frames']))
        self.assertAlmostEqual(sum(d['frames'][0]['normal_N']),1400*9.81+50)
    def test_geometry_capabilities(self):
        self.g['wheels'].pop('rl')
        with self.assertRaisesRegex(ValueError,'轮心'):lab.preview(self.vid,settings={})
    def test_different_tracks_and_contact(self):
        self.g['wheels']['rl']['center_m'][1]=-.7
        self.g['wheels']['rr']['center_m'][1]=.7
        d=lab.response(self.vid,kmh=108,scenario='left',settings={},contact='envelope',backend='cpu')
        self.assertTrue(max(abs(x['roll_deg']) for x in d['frames'])>.05)
        self.assertEqual(len(d['corners']),4)
        frames=list(d['keyframes'].values())+d['frames']
        for i,w in enumerate(d['corners']):
            self.assertEqual(w['min_N'],min(f['normal_N'][i] for f in frames))
            self.assertAlmostEqual(d['frames'][0]['load_pct'][i],100.)
        self.assertTrue(all(a['distance_m']<=b['distance_m'] for a,b in zip(d['frames'],d['frames'][1:])))
        self.assertListEqual(list(motion.intervals([True,False,True,True])),[(0,1),(2,4)])
    def test_draft(self):
        tri=np.array([0,0,-.001, .002,0,-.001, 0,.002,-.001],dtype='<f4')
        data=dict(parts=self.parts,sizes={'rear_wing':9},settings={},scenario='steady',speed=100,backend='cpu')
        def packed():
            s=json.dumps(data).encode()
            return struct.pack('<I',len(s))+s+tri.tobytes()
        d=gap.draft_response(self.vid,packed())
        self.assertTrue(d['clearance']['draft'])
        self.assertTrue(d['clearance']['checks'][1]['contact'])
        self.assertFalse(d['submitted'] or d['training_eligible'])
        self.assertEqual(d['source'],'unavailable')
        data['sizes']={'wrong':9}
        with self.assertRaises(ValueError):gap.draft_response(self.vid,packed())
        with self.assertRaises(ValueError):gap.draft_response(self.vid,b'')
    def test_auto_refinement_and_cpu_fallback(self):
        with patch.object(gap,'budget',return_value='budget'):
            d=lab.response(self.vid,kmh=60,scenario='bump',settings={},backend='auto')
            self.assertEqual(d['clearance']['backend'],'cpu')
            self.assertEqual(d['clearance']['reason'],'budget')
            self.assertEqual(d['hz'],6400)
            self.assertEqual([x['hz'] for x in d['refinement']],[1600,3200,6400])

