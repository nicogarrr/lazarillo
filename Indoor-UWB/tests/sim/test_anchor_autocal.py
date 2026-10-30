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

class RefCalABTests(unittest.TestCase):
    def test_trace_4col_loads_real_file(self):
        from anchor_autocal import load_trace_4col, TRACE_4COL_X1
        rows = load_trace_4col()
        self.assertEqual(len(rows), 6)
        # fila A5 del trace real de #137 (no la transcripcion erronea)
        self.assertEqual(rows[4], (0.0007, 0.31, 0.0021, 1.0))
        self.assertEqual(TRACE_4COL_X1, rows)
    def test_range_4col_profiles_by_original_id(self):
        # la ancla 2 (perfil malo: p_outlier .0119, frac_pos .294) debe dar
        # cola distinta que la ancla 0; y los IDs NO se reindexan
        from anchor_autocal import range_4col
        import numpy as np
        rng = np.random.default_rng(1)
        e0 = [m - 3.0 for _ in range(4000) if (m := range_4col(rng, 3.0, 0)) is not None]
        rng = np.random.default_rng(1)
        e2 = [m - 3.0 for _ in range(4000) if (m := range_4col(rng, 3.0, 2)) is not None]
        # umbral -0.25: la cola gaussiana core (sigma .06) no llega; solo
        # outliers (mag >= 0.5*sigma_out: A3 >= .34, A1 >= .22 pero todos
        # POSITIVOS con frac_pos=1.0)
        neg2 = np.mean(np.array(e2) < -0.25)   # outliers negativos de A3
        neg0 = np.mean(np.array(e0) < -0.25)
        self.assertGreater(neg2, 0.004)        # A3 tiene outliers negativos
        self.assertLess(neg0, 0.002)           # A1 no (frac_pos=1.0)
    def test_pair_dists_4col_keeps_ids_with_dead(self):
        # al quitar la ancla 2, los perfiles de 3/4/5 NO se desplazan:
        # el enlace (id3,id4) debe medir ~la distancia real, no explotar
        from anchor_autocal import pair_dists_4col, ROOM6
        import numpy as np
        A = np.array(ROOM6, float)
        alive = [0, 1, 3, 4, 5]
        D, M, W = pair_dists_4col(A[alive], reps=50, seed=3, ids=alive)
        d34 = np.linalg.norm(A[3] - A[4])
        self.assertAlmostEqual(D[2, 3], d34, delta=0.15)
    def test_ab_demo_comparable_metrics(self):
        from anchor_autocal import refcal_ab_demo
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            out = refcal_ab_demo(seed=777)
        self.assertEqual(len(out), 6)
        self.assertTrue(all(np.isfinite(v) for v in out))
    def test_frame_from_declared_refs_recovers_truth(self):
        from anchor_autocal import frame_from_declared_refs, ROOM6
        import numpy as np
        A = np.array(ROOM6, float)
        Pl = A.copy(); Pl[:, :2] -= A[0, :2]   # marco local ideal
        rng = np.random.default_rng(4)
        W = frame_from_declared_refs(Pl, A, sigma_ref=0.02, rng=rng)
        err = np.sqrt(((W[:, :2] - A[:, :2])**2).sum(axis=1).mean())
        self.assertLess(err, 0.1)
    def test_frame_chirality_from_declared_not_truth(self):
        # el mapa local sale REFLEJADO (caso real del autocal 2D); la
        # quiralidad la corrige la orientacion de las 3 anclas DECLARADAS,
        # sin consultar la verdad
        from anchor_autocal import frame_from_declared_refs, ROOM6
        import numpy as np
        A = np.array(ROOM6, float)
        Pl = A.copy(); Pl[:, :2] -= A[0, :2]
        Pl[:, 1] *= -1                          # mapa local espejo
        rng = np.random.default_rng(9)
        W = frame_from_declared_refs(Pl, A, sigma_ref=0.02, rng=rng)
        err = np.sqrt(((W[:, :2] - A[:, :2])**2).sum(axis=1).mean())
        self.assertLess(err, 0.1)
    def test_frame_rejects_collinear_declared(self):
        from anchor_autocal import frame_from_declared_refs
        import numpy as np
        # 3 anclas colineales no fijan quiralidad
        col = np.array([[0., 0., 2.], [3., 0., 2.], [6., 0., 2.]])
        with self.assertRaises(ValueError):
            frame_from_declared_refs(col, col, sigma_ref=0.0,
                                     rng=np.random.default_rng(0))
    def test_loader_rejects_malformed(self):
        from anchor_autocal import load_trace_4col
        import tempfile, os
        bad = tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False)
        try:
            bad.write("0.1 0.2 0.3\n")   # 3 columnas
            bad.close()
            with self.assertRaises(ValueError):
                load_trace_4col(bad.name)
        finally:
            os.unlink(bad.name)
        with self.assertRaises((OSError, RuntimeError)):
            load_trace_4col("/nonexistent/trace_4col.txt")

class BiasCaseTests(unittest.TestCase):
    def test_range_4col_applies_bias_by_original_id(self):
        from anchor_autocal import range_4col
        import numpy as np
        bias = [0.0, 0.0, 0.20, 0.0, 0.0, 0.0]
        rng = np.random.default_rng(2)
        e2 = [m - 3.0 for _ in range(4000)
              if (m := range_4col(rng, 3.0, 2, bias=bias)) is not None]
        self.assertAlmostEqual(float(np.mean(e2)), 0.20, delta=0.02)
    def test_refcal_recovers_known_bias(self):
        from anchor_autocal import refcal_known, BIAS6_HIP, ROOM6
        import numpy as np
        A = np.array(ROOM6, float)
        _, _, b_est = refcal_known(A, K=6, reps=200, seed=5, sigma_ref=0.0,
                                   bias=BIAS6_HIP)
        b_true = BIAS6_HIP - BIAS6_HIP.mean()   # gauge: media ~0
        err = [abs(b_est[i] - float(b_true[i])) for i in b_est]
        self.assertLess(float(np.sqrt(np.mean(np.square(err)))), 0.03)
    def test_bias_case_demo_returns_finite(self):
        from anchor_autocal import bias_case_demo
        import contextlib, io
        import numpy as np
        with contextlib.redirect_stdout(io.StringIO()):
            out = bias_case_demo(seed=777)
        self.assertEqual(len(out), 7)
        self.assertTrue(all(np.isfinite(v) for v in out))

class TraceDomainTests(unittest.TestCase):
    def test_bad_domains_and_row_count(self):
        from anchor_autocal import load_trace_4col
        import tempfile
        from pathlib import Path
        for row,n in [('0 0 0 1',5),('0 0 0 1',7),('2 .1 0 1',6),
                      ('0 -.1 0 1',6),('0 .1 2 1',6),('0 .1 0 -1',6)]:
            with self.subTest(row=row,n=n), tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'trace.txt';p.write_text((row+'\n')*n)
                with self.assertRaises(ValueError): load_trace_4col(p)

if __name__=='__main__':unittest.main()
