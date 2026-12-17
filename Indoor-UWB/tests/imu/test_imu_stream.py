#!/usr/bin/env python3
"""Regresiones de carga y frescura del carril experimental, sin sensores."""
import unittest

from test_imu_contract import features_payload, event_payload
from imu.imu_contract import ImuMonitor, MODO_DESCONOCIDO, MODO_IMU_PERDIDO
from imu.fusion_imu_uwb import FusionIMUUWB, FALL_NOT_INFERRED, ADV_CANCELED


class StreamTest(unittest.TestCase):
    def test_duplicates_do_not_refresh_heartbeat_or_replace_motion(self):
        for seq in (7, 6, 7 + 2**31):
            with self.subTest(seq=seq):
                mon = ImuMonitor()
                mon.ingest_payload(features_payload(seq=7), 1)
                self.assertEqual(mon.mode(5), MODO_IMU_PERDIDO)
                result = mon.ingest_payload(features_payload(seq=seq, still=False), 5)
                self.assertEqual(result, (False, "stale_payload"))
                self.assertEqual(mon.mode(5), MODO_IMU_PERDIDO)
                self.assertTrue(mon.last_still)
                self.assertEqual(mon.stale_payloads, 1)
                self.assertEqual(mon.invalid_payloads, 0)
                self.assertEqual(mon.lost_msgs, 0)

    def test_wrap_and_one_missing_across_zero(self):
        mon = ImuMonitor()
        for seq in (2**32-2, 0, 1):
            self.assertTrue(mon.ingest_payload(features_payload(seq=seq), 10)[0])
        self.assertEqual(mon.lost_msgs, 1)
        self.assertEqual(mon.last_seq, 1)
        self.assertFalse(mon.ingest_payload(event_payload(seq=2**32-1), 11)[0])
        self.assertEqual(mon.events, [])

    def test_new_boot_waits_for_features_and_rejects_late_previous_boot(self):
        mon = ImuMonitor()
        mon.ingest_payload(features_payload(seq=20, boot_id=1), 1)
        mon.ingest_payload(event_payload(seq=1, boot_id=2), 2)
        self.assertEqual(mon.mode(2), MODO_DESCONOCIDO)
        self.assertIsNone(mon.last_still)
        self.assertFalse(mon.ingest_payload(features_payload(seq=21, boot_id=1), 3)[0])
        self.assertEqual(mon.reboots, 1)
        self.assertEqual(mon.last_boot, 2)
        for boot in range(3, 100):
            mon.ingest_payload(features_payload(boot_id=boot), boot)
        self.assertLessEqual(len(mon._previous_boots), 8)

    def test_event_replay_cannot_reopen_advisory(self):
        f = FusionIMUUWB(enable_imu=True)
        event = event_payload(seq=1)
        f.monitor.ingest_payload(event, 0)
        f.tick(0)
        f.monitor.ingest_payload(features_payload(seq=2, still=False), 1)
        self.assertEqual(f.tick(1)["imu"]["advisory"], ADV_CANCELED)
        f.monitor.ingest_payload(features_payload(seq=3), 2)
        self.assertFalse(f.monitor.ingest_payload(event, 2.5)[0])
        self.assertEqual(f.tick(2.5)["imu"]["advisory"], ADV_CANCELED)

    def test_storm_is_bounded_and_baseline_unchanged(self):
        f = FusionIMUUWB(enable_imu=True)
        baseline = FusionIMUUWB()
        for i in range(10_000):
            t = i / 100
            f.monitor.ingest_payload(event_payload(seq=i), t)
            d = f.tick(t)
            self.assertEqual(d["imu"]["fall"], FALL_NOT_INFERRED)
            self.assertEqual(d["baseline"], baseline.tick(t)["baseline"])
            self.assertLessEqual(len(f._processed_events), 64)
        self.assertEqual(len(f.monitor.events), 64)
        f.tick(110)
        self.assertFalse(f._processed_events)


if __name__ == "__main__":
    unittest.main()
