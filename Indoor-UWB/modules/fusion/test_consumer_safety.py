#!/usr/bin/env python3
"""Consumer safety tests: solver failures, frame key and evidence times.

SIN Rust: subprocess.run se sustituye por un solver falso en proceso. No es
una ejecucion del solver real ni evidencia de hardware.
"""
import math
import subprocess
import sys
import time
import unittest
from unittest import mock

from consumer import Consumer, frame_key

ANCHORS = {'0': [0, 0, 0], '1': [4, 0, 0], '2': [0, 4, 0], '3': [0, 0, 3]}


def base_msg(**over):
    d = dict(tag_id=7, boot_id=3, seq=1, units='m', fix_valid=True,
             fix_age_ms=20, z_clamped=False,
             position=dict(x=2, y=2, z=1),
             evidence='SIMULATED',
             experiment_ranges=[{'anchor_id': i,
                                 'range_m': math.dist([2, 2, 1], a),
                                 'uncertainty_m': 0.1, 'quality': 1.0}
                                for i, a in enumerate(ANCHORS.values())])
    d.update(over)
    return d


class TestSolverFailure(unittest.TestCase):
    def test_solver_exit_1_returns_uwb_only(self):
        c = Consumer(ANCHORS, 'fake-solver', {'n1': 'room'},
                     frame_id='demo-meters-floor0')
        err = subprocess.CalledProcessError(1, 'fake-solver',
                                            output='', stderr='boom')
        with mock.patch('consumer.subprocess.run', side_effect=err):
            r = c.ingest('uwb/tag/7/status', base_msg(), 100)
        self.assertFalse(r['refined'])
        self.assertEqual(r['mode'], 'UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED')
        self.assertEqual(r['position_m'], [2, 2, 1])
        self.assertIn('CalledProcessError', r['error'])
        self.assertIsNone(r['rms_residual_sigma'])
        self.assertEqual(r['rejected_anchors'], [])

    def test_solver_missing_binary_returns_uwb_only(self):
        c = Consumer(ANCHORS, 'no-existe', {'n1': 'room'},
                     frame_id='demo-meters-floor0')
        with mock.patch('consumer.subprocess.run', side_effect=OSError('missing')):
            r = c.ingest('uwb/tag/7/status', base_msg(), 100)
        self.assertEqual(r['mode'], 'UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED')
        self.assertFalse(r['refined'])
        self.assertIn('OSError', r['error'])

    def test_real_hung_solver_times_out_bounded(self):
        # Solver real que duerme: el timeout configurable corta y devuelve
        # UWB-only con error, sin bloquear el pipeline de personas.
        solver = [sys.executable, '-c', 'import time; time.sleep(30)']
        c = Consumer(ANCHORS, solver, {'n1': 'room'},
                     frame_id='demo-meters-floor0', solver_timeout_s=0.2)
        start = time.monotonic()
        r = c.ingest('uwb/tag/7/status', base_msg(), 100)
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 5.0)
        self.assertFalse(r['refined'])
        self.assertEqual(r['mode'], 'UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED')
        self.assertEqual(r['position_m'], [2, 2, 1])
        self.assertIn('TimeoutExpired', r['error'])

    def test_real_failing_solver_returns_uwb_only(self):
        solver = [sys.executable, '-c', 'import sys; sys.exit(7)']
        c = Consumer(ANCHORS, solver, {'n1': 'room'},
                     frame_id='demo-meters-floor0', solver_timeout_s=2.0)
        r = c.ingest('uwb/tag/7/status', base_msg(), 100)
        self.assertFalse(r['refined'])
        self.assertEqual(r['mode'], 'UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED')
        self.assertIn('CalledProcessError', r['error'])


class TestSolverContract(unittest.TestCase):
    def run_with(self, msg, stdout):
        c = Consumer(ANCHORS, 'fake-solver', {'n1': 'room'},
                     frame_id='demo-meters-floor0')
        proc = mock.Mock(stdout=stdout)
        with mock.patch('consumer.subprocess.run', return_value=proc) as run:
            r = c.ingest('uwb/tag/7/status', msg, 100)
        return r, run

    def test_rms_and_rejected_anchors_parsed(self):
        r, _ = self.run_with(base_msg(), '2 2 1 0.25 2 1 3\n')
        self.assertTrue(r['refined'])
        self.assertEqual(r['rms_residual_sigma'], 0.25)
        self.assertEqual(r['rejected_anchors'], [1, 3])
        self.assertEqual(r['rejected_anchor_count'], 2)

    def test_frame_from_payload_or_config_never_hardcoded(self):
        r, run = self.run_with(base_msg(frame_id=9), '2 2 1 0.1 0\n')
        fields = run.call_args.kwargs['input'].split()
        self.assertEqual(int(fields[2]), 9)
        self.assertEqual(r['frame_key'], 9)
        # string frame -> deterministic u32 namespace (FNV-1a), same each time
        r2, run2 = self.run_with(base_msg(), '2 2 1 0.1 0\n')
        self.assertEqual(r2['frame_key'], frame_key('demo-meters-floor0'))
        self.assertEqual(frame_key('demo-meters-floor0'), frame_key('demo-meters-floor0'))
        self.assertNotEqual(frame_key('demo-meters-floor0'), 1)

    def test_at_ns_is_receive_time_not_invented_device_clock(self):
        r, run = self.run_with(base_msg(), '2 2 1 0.1 0\n')
        fields = run.call_args.kwargs['input'].split()
        self.assertEqual(int(fields[3]), 100 * 1000000)  # received_ms
        self.assertEqual(r['range_time_basis'], 'RECEIVE_TIME')
        self.assertEqual(run.call_args.kwargs['timeout'], 2.0)

    def test_nonfinite_solver_output_is_not_accepted(self):
        r, _ = self.run_with(base_msg(), 'nan 2 1 0.1 0\n')
        self.assertFalse(r['refined'])
        self.assertEqual(r['mode'], 'UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED')
        self.assertEqual(r['position_m'], [2, 2, 1])
        self.assertIn('no finitos', r['error'])

    def test_bad_frame_rejected(self):
        c = Consumer(ANCHORS, 's', {'n1': 'room'})
        with self.assertRaises(ValueError):
            c.ingest('uwb/tag/7/status', base_msg(frame_id=None), 100)


if __name__ == '__main__':
    unittest.main()
