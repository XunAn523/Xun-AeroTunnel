"""No queue access, archived jobs or GPU required."""
import unittest
from unittest.mock import patch
import numpy as np
from app import gpu_fit,gpu_post as post

class Accelerated(unittest.TestCase):
    def setUp(self):
        self.w=np.zeros((2,13))
        self.w[:,7]=1
        self.w[:,2]=[4,2]
        self.w[:,12]=[-10,-20]
        self.w[:,3]=[-1,1]
        self.w[:,5]=[.5,1]
        self.r=dict(dynamic_pressure_Pa=100.,area_m2=2.,wheelbase_m=2.)
        self.args=self.r,self.w,np.array([0,1]),2

    def test_closure(self):
        metrics,info=post.integrate(*self.args,'cpu')
        self.assertEqual(info['backend'],'cpu')
        v=post.values(metrics.sum(axis=0),self.r)
        self.assertEqual((v['drag_N'],v['down_N'],v['pitch_Nm']),(6.,30.,14.))
        self.assertEqual((v['front_down_N'],v['rear_down_N']),(8.,22.))
        self.assertAlmostEqual(v['Cd'],.03)

    @patch('app.gpu_post.budget',return_value='busy')
    def test_reserved(self,budget):
        with patch('app.gpu_post.cuda',side_effect=AssertionError) as kernel:
            self.assertEqual(post.integrate(*self.args,'cuda')[1]['reason'],'busy')
            kernel.assert_not_called()

    @patch('app.gpu_post.budget',return_value='')
    def test_bad_gpu(self,budget):
        expected=post.integrate(*self.args,'cpu')[0]
        for bad in (np.full_like(expected,np.nan),expected+.1):
            with patch('app.gpu_post.cuda',return_value=bad):
                actual,info=post.integrate(*self.args,'cuda')
                np.testing.assert_array_equal(actual,expected)
                self.assertEqual(info['backend'],'cpu')
                self.assertTrue(info['reason'])

    def test_invalid(self):
        with self.assertRaises(ValueError):post.batch([])
        for inp in (b'',bytes(52),b'bad',b'\xff'*64):
            with self.assertRaises(ValueError):gpu_fit.unpack(inp)

