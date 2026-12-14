"""SIMULADO: wire documental y flujo offline real, sin radio ni broker TCP."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'product'))
from lazarillo import Product
from espectre.espectre_motion import EspectreMotion, PREFIX

DEVICE = '3cf79180d3a0aca4'
BASE = f'{PREFIX}/{DEVICE}'
HEALTH = {'status': 'ok', 'online': True, 'uptime_s': 42, 'timestamp_ms': 42000}
IDLE = {'timestamp_ms': 42000, 'state': 'idle', 'score': 0.0123}
MOTION = dict(IDLE, state='motion')


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.sensor = EspectreMotion({DEVICE: 'salon'}, ['salon'])

    def send(self, kind, body, retain=False, t=100):
        return self.sensor.ingest(f'{BASE}/{kind}', body, retain, t)

    def test_real_wire_shape_and_receive_age(self):
        self.send('health', json.dumps(HEALTH).encode(), True)
        obs = self.send('motion', json.dumps(IDLE))
        self.assertFalse(obs['motion'])
        self.assertIsNone(obs['room_empty'])
        self.assertIsNone(obs['fall'])
        self.assertEqual(obs['alarm_control'], 'NONE')
        self.assertEqual(obs['person_association'], 'UNKNOWN')
        self.assertEqual(obs['device_timestamp_ms'], 42000)
        self.assertEqual(obs['received_ms'], 100)
        self.assertIn(DEVICE, self.sensor.advisory(2100))
        self.assertNotIn(DEVICE, self.sensor.advisory(2101))

    def test_offline_invalidates_and_does_not_replay(self):
        self.send('health', HEALTH, True)
        self.send('motion', MOTION)
        self.send('health', {'status': 'offline', 'online': False}, True)
        self.assertEqual(self.sensor.advisory(101), {})
        with self.assertRaises(ValueError):
            self.send('motion', dict(MOTION, timestamp_ms=42001))
        self.send('health', HEALTH, True)
        self.assertEqual(self.sensor.advisory(101), {})

    def test_requires_health_and_live_motion(self):
        with self.assertRaises(ValueError):
            self.send('motion', MOTION)
        self.send('health', HEALTH, True)
        with self.assertRaises(ValueError):
            self.send('motion', MOTION, True)

    def test_known_device_and_observed_topical_contract(self):
        for topic in (f'{PREFIX}/0000000000000000/motion', f'{BASE}/fault',
                      f'{BASE}/motion/extra', f'other/{DEVICE}/motion'):
            with self.subTest(topic=topic), self.assertRaises(ValueError):
                self.sensor.ingest(topic, MOTION, False, 100)

    def test_reordered_duplicate_and_bad_values(self):
        self.send('health', HEALTH, True)
        self.send('motion', MOTION)
        for overrides in ({}, {'timestamp_ms': 1}, {'timestamp_ms': True},
                          {'score': float('nan')}, {'score': float('inf')},
                          {'score': True}, {'state': 'presence'}):
            with self.subTest(fields=overrides), self.assertRaises(ValueError):
                self.send('motion', dict(MOTION, **overrides))

    def test_reject_undocumented_health_variants(self):
        for body in ('online', {'state': 'online'}, {'status': 'ok', 'online': 1}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.send('health', body, True)


class ProductTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / 'product'
        self.cfg = json.loads((folder / 'config.sim.json').read_text())
        self.uwb = json.loads((folder / 'examples/demo.jsonl').read_text().splitlines()[0])
        self.uwb['wall_s'] = 100
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        # Presence check only; this UWB fixture has no ranges and must not run it.
        (self.base / 'not-run').touch()
        self.cfg['solver'] = 'not-run'

    def send(self, product, kind, body, retain=False, t=0):
        return product.step({'topic': f'{BASE}/{kind}', 'payload': body,
                             'retained': retain, 'received_s': t,
                             'frame_id': self.cfg['frame_id']})

    def test_disabled_by_default_and_config_rejects_unknown_room(self):
        with self.assertRaises(ValueError):
            self.send(Product(self.cfg, self.base), 'health', HEALTH, True)
        with self.assertRaisesRegex(ValueError, 'habitación'):
            Product(dict(self.cfg, espectre_devices={DEVICE: 'missing'}), self.base)

    def test_advisory_isolated_from_product_and_existing_uwb(self):
        actual = Product(dict(self.cfg, espectre_devices={DEVICE: 'salon'}), self.base)
        control = Product(self.cfg, self.base)
        self.send(actual, 'health', HEALTH, True, t=5)
        obs = self.send(actual, 'motion', IDLE, t=6)
        self.assertEqual(obs['accepted'], 'ESPECTRE_AUXILIARY')
        self.assertEqual(obs['observation']['room_id'], 'salon')
        self.assertEqual(actual.consumer.csi, {})
        self.assertEqual(actual.clock, control.clock)
        self.assertEqual(actual.step(self.uwb), control.step(self.uwb))
        self.assertEqual(actual.snapshot(1), control.snapshot(1))
        self.assertEqual(list(actual.alerts.historial), list(control.alerts.historial))


if __name__ == '__main__':
    unittest.main()
