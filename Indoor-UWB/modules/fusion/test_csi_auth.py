"""Auth HMAC de nodos CSI (opt-in). SIMULADO: sin nodo ni red reales.

Sin claves: trama legacy de 32B (simulacion/replay intactos).
Con claves: solo sobre firmado de 48B del nodo correcto + IP en allowlist.
"""
import struct
import unittest

from consumer import Consumer
from csi_wire import (AUTH_PACKET_SIZE, MAGIC, STRUCT_FORMAT,
                      sign_edge_vitals, verify_edge_vitals)

KEY1 = 'clave-nodo-uno-de-prueba-0123456789abcdef'
KEY2 = 'clave-nodo-dos-de-prueba-0123456789abcdef'


def packet(node=1, ts=1000, flags=1):
    return struct.pack(STRUCT_FORMAT, MAGIC, node, flags, 1200, 700000,
                       -50, 1, b'\x00\x00', 0.1, 3.0, ts, 0)


class WireAuthTest(unittest.TestCase):
    def test_sign_verify_roundtrip(self):
        signed = sign_edge_vitals(KEY1, packet())
        self.assertEqual(len(signed), AUTH_PACKET_SIZE)
        self.assertEqual(verify_edge_vitals(KEY1, signed), packet())

    def test_wrong_key_and_tamper_rejected(self):
        signed = sign_edge_vitals(KEY1, packet())
        with self.assertRaises(ValueError):
            verify_edge_vitals(KEY2, signed)
        tampered = bytearray(signed)
        tampered[5] ^= 1  # flags: presencia inventada
        with self.assertRaises(ValueError):
            verify_edge_vitals(KEY1, bytes(tampered))
        with self.assertRaises(ValueError):
            verify_edge_vitals(KEY1, packet())  # legacy no es sobre

    def test_golden_envelope_shared_with_firmware(self):
        # Mismo vector que tests/host/test_csi_auth.c del firmware: si un
        # lado cambia dominio/tag/clave, el otro test tambien cae.
        signed = sign_edge_vitals(KEY1, packet())
        self.assertEqual(
            signed.hex(),
            '020011c50101b00460ae0a00ce010000cdcccc3d00004040'
            'e803000000000000e219ba7fc393d1514730ee1e91c4e409')

    def test_short_key_rejected(self):
        with self.assertRaises(ValueError):
            sign_edge_vitals('corta', packet())


class ConsumerAuthTest(unittest.TestCase):
    def setUp(self):
        self.c = Consumer({'0': [0, 0, 0]}, '/bin/true', {'1': 'salon'},
                          frame_id='test-frame')
        self.sources = {'1': '127.0.0.1'}
        self.keys = {'1': KEY1}

    def test_legacy_without_keys_unchanged(self):
        obs = self.c.ingest_udp(packet(ts=1000), '127.0.0.1', self.sources,
                                received_ms=1000)
        self.assertEqual(obs['node_id'], 1)
        self.assertTrue(obs['presence'])

    def test_signed_accepted_with_keys(self):
        obs = self.c.ingest_udp(sign_edge_vitals(KEY1, packet(ts=1000)),
                                '127.0.0.1', self.sources, received_ms=1000,
                                node_keys=self.keys)
        self.assertEqual(obs['room_id'], 'salon')

    def test_unsigned_rejected_when_keys_configured(self):
        # Aunque la IP este en la allowlist: sin firma no entra.
        with self.assertRaises(ValueError):
            self.c.ingest_udp(packet(ts=1000), '127.0.0.1', self.sources,
                              received_ms=1000, node_keys=self.keys)

    def test_other_node_key_rejected(self):
        with self.assertRaises(ValueError):
            self.c.ingest_udp(sign_edge_vitals(KEY2, packet(ts=1000)),
                              '127.0.0.1', self.sources, received_ms=1000,
                              node_keys=self.keys)

    def test_signed_but_wrong_ip_still_rejected(self):
        with self.assertRaises(ValueError):
            self.c.ingest_udp(sign_edge_vitals(KEY1, packet(ts=1000)),
                              '127.0.0.2', self.sources, received_ms=1000,
                              node_keys=self.keys)

    def test_replay_of_signed_packet_rejected_by_ts(self):
        signed = sign_edge_vitals(KEY1, packet(ts=1000))
        self.c.ingest_udp(signed, '127.0.0.1', self.sources,
                          received_ms=1000, node_keys=self.keys)
        with self.assertRaises(ValueError):
            self.c.ingest_udp(signed, '127.0.0.1', self.sources,
                              received_ms=2000, node_keys=self.keys)


if __name__ == '__main__':
    unittest.main()
