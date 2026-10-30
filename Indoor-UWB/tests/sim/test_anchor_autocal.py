#!/usr/bin/env python3
"""Model-only regression checks for anchor calibration."""
import unittest
import contextlib
import io
import numpy as np
from anchor_autocal import pair_dists, mds_init, ols_delays, ROOM6, tag_error, stitch_demo

class AutocalTests(unittest.TestCase):
    def test_noise_averaged_once(self):
        a=np.array([[0,0,0],[3,4,0]])
        e=[pair_dists(a,sigma=.6,reps=25,seed=i)[0][0,1]-5 for i in range(300)]
        self.assertGreater(np.std(e),.09)
        self.assertLess(np.std(e),.15)
    def test_mds_exact_geometry(self):
        a=np.array(ROOM6);d,m,w=pair_dists(a,sigma=0)
        p=mds_init(d,m)
        np.testing.assert_allclose(np.linalg.norm(p[:,None]-p[None,:],axis=2),d,atol=1e-6)
    def test_known_geometry_common_bias_identifiable(self):
        a=np.array(ROOM6);b=np.array([.1,.2,.3,.4,.5,.6]);d,m,w=pair_dists(a,sigma=0,biases=b)
        np.testing.assert_allclose(ols_delays(d,m,a),b,atol=1e-8)
    def test_requires_four_anchors(self):
        self.assertTrue(np.isnan(tag_error(ROOM6[:3],ROOM6[:3],npts=1,cyc=1)))

    def test_walk_non_collinear_witnesses(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rmse, cep95, anchors = stitch_demo(seed=5, witness_mode="walk")
        self.assertEqual(anchors.shape, (12, 3))
        self.assertTrue(np.isfinite(anchors).all())
        self.assertLess(rmse, .08)
        self.assertLess(cep95, .20)
    def test_invalid_witness_mode_rejected(self):
        with self.assertRaises(ValueError):
            stitch_demo(witness_mode="unknown")

if __name__=='__main__':unittest.main()
