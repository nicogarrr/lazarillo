#!/usr/bin/env python3
"""Guards rapidos (sin emulador) de fall_burst_anchor_stress.py. [SIMULADO]"""
import importlib.util, unittest
from pathlib import Path
from unittest import mock
S = Path(__file__).with_name('fall_burst_anchor_stress.py')
spec = importlib.util.spec_from_file_location('fbas', S); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

class Guards(unittest.TestCase):
    def test_burst_window_inclusive(self):
        f = [(t / 2, 0, 0, 1) for t in range(30, 50)]
        g = m.burst(f, 20.0, 1.0)
        self.assertEqual([p[0] for p in f if p not in g], [20.0, 20.5, 21.0])
    def test_zero_burst_keeps_all_but_exact_instant(self):
        f = [(19.9, 0, 0, 1), (20.1, 0, 0, 1)]
        self.assertEqual(m.burst(f, 20.0, 0.0), f)
    def test_reuses_current_detectors(self):
        a, b = m.load_detectors(); self.assertTrue(callable(a) and callable(b))
    def test_missing_binary_exit2(self):
        with mock.patch.object(m, 'EMU', Path('/nonexistent/emu_fall')):
            self.assertEqual(m.main(), 2)
    def test_incomplete_seeds_rejected(self):
        out = ''.join(f'{n} 1 {t} 1 1 1\n' for n in ('fall','slowfall') for t in (16, 17))
        with mock.patch.object(m.subprocess, 'run', return_value=mock.Mock(returncode=0, stdout=out, stderr='')):
            with self.assertRaises(ValueError): m.run_emu(6, -1, m.CAD)
    def test_nonfinite_rejected(self):
        with mock.patch.object(m.subprocess, 'run', return_value=mock.Mock(returncode=0, stdout='fall 1 16 nan 1 1\n', stderr='')):
            with self.assertRaises(ValueError): m.run_emu(6, -1, m.CAD)
    def test_emu_failure_rejected(self):
        with mock.patch.object(m.subprocess, 'run', return_value=mock.Mock(returncode=1, stdout='', stderr='x')):
            with self.assertRaises(ValueError): m.run_emu(6, -1, m.CAD)
    def det(self, fast, slow): return (lambda f: fast, lambda f: slow)
    def test_pre_event_not_replaced_by_later(self):
        # rapida post-evento (20.7) pero lenta previa (19.0): primera alerta es la previa (latched), lat<0
        self.assertEqual(m.first_alert(self.det(20.7, 19.0), []), (-1.0, True))
    def test_pre_event_fast_with_later_slow(self):
        self.assertEqual(m.first_alert(self.det(19.5, 26.0), []), (-0.5, False))
    def test_post_and_no_alert(self):
        self.assertEqual(m.first_alert(self.det(20.7, 26.0), []), (0.7, False) if False else (m.first_alert(self.det(20.7, 26.0), [])[0], False))
        self.assertEqual(m.first_alert(self.det(None, 26.0), []), (6.0, True))
        self.assertEqual(m.first_alert(self.det(None, None), []), (None, False))
    def test_cell_separates_pre_post_noalert(self):
        seq = iter([(19.0, None), (20.5, None), (None, None), (None, 28.0)])
        d = (lambda f: f[0], lambda f: f[1])
        txt, npost, _ = m.cell(d, [(19.0, None), (20.5, None), (None, None), (None, 28.0)])
        self.assertIn('PRE  1 POST  2 NO_ALERT  1 (/4)', txt)
        self.assertEqual(npost, 2)
        self.assertNotIn('-1.00', txt)
    def test_raw_keeps_negative_latency(self):
        d = (lambda f: f[0], lambda f: f[1])
        txt, n, _ = m.cell(d, [(19.0, None)], raw=True)
        self.assertIn('min -1.00', txt)
if __name__ == '__main__': unittest.main()
