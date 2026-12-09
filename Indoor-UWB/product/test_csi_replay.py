#!/usr/bin/env python3
"""Replay CSI edge-vitals (32 B) por el mismo camino que ServiceCore.handle_udp.

SIMULADO: paquetes sinteticos con el layout real; no hay hardware ni CSI real.
"""
import base64
import binascii
import json
import struct
import tempfile
import unittest
from pathlib import Path

from _test_fixture import make_product
import csi_replay


def packet(ts=1000, flags=1, node=1):
    return struct.pack('<IBBH IbB2sffII', 0xC5110002, node, flags,
                       1200, 0, -50, 1, b'\0\0', 0.1, 3.0, ts, 0)


class TestReplay(unittest.TestCase):
    def setUp(self):
        self.p = make_product()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write_jsonl(self, lines):
        p = self.dir / 'csi.jsonl'
        p.write_text('\n'.join(json.dumps(x) for x in lines) + '\n')
        return p

    def test_jsonl_injects_into_product_and_updates_hint(self):
        p = self.write_jsonl([
            {'received_s': 1.0, 'source_ip': '127.0.0.1',
             'packet_hex': packet(ts=1000, flags=1).hex()},
            {'received_s': 1.1, 'source_ip': '127.0.0.1',
             'packet_b64': base64.b64encode(packet(ts=1001, flags=0)).decode()},
        ])
        rep = csi_replay.replay(self.p, p)
        self.assertEqual(rep['rejected'], [])
        self.assertEqual([a['presence'] for a in rep['accepted']], [True, False])
        self.assertEqual(rep['accepted'][1]['room_id'], 'salon')
        self.assertTrue(rep['accepted'][1]['csi_room_empty'])
        # Product.step (UWB) recoge el hint fresco de la zona del elder
        self.p.step(self.env(1.2))
        self.assertTrue(self.p.elders[(7, 1)].csi_empty)

    def test_csv_hex_accepted(self):
        p = self.dir / 'csi.csv'
        p.write_text('received_s,source_ip,packet_hex\n'
                     '1.0,127.0.0.1,%s\n' % packet(ts=1000, flags=1).hex())
        rep = csi_replay.replay(self.p, p)
        self.assertEqual(len(rep['accepted']), 1)
        self.assertFalse(rep['accepted'][0]['csi_room_empty'])

    def test_bad_packets_rejected_soft(self):
        p = self.write_jsonl([
            {'received_s': 0.9, 'source_ip': '127.0.0.1', 'packet_hex': '00'},
            {'received_s': 0.95, 'source_ip': '10.0.0.9',
             'packet_hex': packet(ts=1000).hex()},          # IP no autorizada
            {'received_s': 1.0, 'source_ip': '127.0.0.1',
             'packet_hex': packet(ts=1001).hex()},          # valido
            {'received_s': 0.5, 'source_ip': '127.0.0.1',
             'packet_hex': packet(ts=1002).hex()},          # received_s retrocede
        ])
        rep = csi_replay.replay(self.p, p)
        self.assertEqual(len(rep['accepted']), 1)
        self.assertEqual([r['line'] for r in rep['rejected']], [1, 2, 4])
        self.assertIn('32 bytes', rep['rejected'][0]['reason'])

    def env(self, t):
        return {'received_s': t, 'wall_s': 1700000000.0 + t,
                'frame_id': self.p.cfg['frame_id'],
                'topic': 'uwb/tag/7/status',
                'payload': {'tag_id': 7, 'boot_id': 1, 'seq': 1, 'units': 'm',
                            'fix_valid': True, 'fix_age_ms': 10,
                            'z_clamped': False,
                            'position': {'x': 2, 'y': 2, 'z': 1}}}


if __name__ == '__main__':
    unittest.main()
