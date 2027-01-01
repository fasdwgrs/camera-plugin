import unittest
import numpy as np
from tracking_math import fit_alignment, candidates, fuse

class Tests(unittest.TestCase):
    def test_align(self):
        rng=np.random.default_rng(5);src=rng.normal(size=(80,3))*.25
        angle=.8
        r=np.array([[np.cos(angle),0,np.sin(angle)],[0,1,0],[-np.sin(angle),0,np.cos(angle)]])
        dst=src@r.T*1.12
        mat,scale,error=fit_alignment(src,dst)
        np.testing.assert_allclose(mat,r,atol=1e-9)
        self.assertAlmostEqual(scale,1.12);self.assertLess(error,1e-9)
    def test_bad_samples(self):
        with self.assertRaises(ValueError):fit_alignment(np.zeros((40,3)),np.zeros((40,3)))
        rng=np.random.default_rng(12)
        with self.assertRaises(ValueError):fit_alignment(rng.normal(size=(50,3)),rng.normal(size=(50,3)))
    def test_fusion(self):
        a={'Hips':(np.array([0.,1,0]),.8)};b={'Hips':(np.array([.1,1,0]),.8)}
        self.assertAlmostEqual(fuse([a,b])[0]['position'][0],.05)
        b['Hips']=(np.array([.5,1,0]),.8)
        self.assertEqual(fuse([a,b]),[])
    def test_visibility_and_anchor(self):
        x=np.zeros((33,4));x[:,3]=1.;x[23:25,1]=-.6;x[31,3]=.2
        y=candidates(x,(np.eye(3),1.,0.),[0,1.6,0])
        np.testing.assert_allclose(y['Hips'][0],[0,1,0])
        self.assertNotIn('LeftFoot',y)
        x[2,3]=.1
        self.assertEqual(candidates(x,(np.eye(3),1.,0.),[0,1.6,0]),{})
    def test_confidence_cap(self):
        self.assertEqual(fuse([{'RightFoot':(np.array([0.,0,0]),1.)}])[0]['confidence'],.85)

if __name__=='__main__':unittest.main()
