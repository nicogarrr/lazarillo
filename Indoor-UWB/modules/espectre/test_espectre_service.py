"""Prueba TCP de loopback: broker mínimo de prueba, no firmware ni red doméstica."""
import json
import socket
import struct
import sys
import time
from contextlib import contextmanager
from unittest.mock import patch

import unittest
import test_espectre_motion as replay
from test_espectre_motion import BASE, DEVICE, HEALTH, MOTION, ROOT

sys.path.insert(0, str(ROOT / 'service'))
from mqtt_client import _enc_remaining, _enc_utf, _read_packet
from service import LiveService, SERVICE_SCHEMA


@contextmanager
def listener():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        sock.listen()
        sock.settimeout(3)
        yield sock


def send(sock, flags, payload):
    sock.sendall(bytes([flags]) + _enc_remaining(len(payload)) + payload)


def publish(sock, topic, body, retain=False):
    send(sock, 0x30 | int(retain), _enc_utf(topic) + json.dumps(body).encode())


def accept(sock):
    conn, _ = sock.accept()
    conn.settimeout(2)
    try:
        assert _read_packet(conn)[0] == 1
        send(conn, 0x20, b'\x00\x00')
        typ, _, body = _read_packet(conn)
        assert typ == 8
        filters, cursor = [], 2
        while cursor < len(body):
            length, = struct.unpack_from('!H', body, cursor)
            filters.append(body[cursor+2:cursor+2+length].decode())
            cursor += length + 3
        send(conn, 0x90, body[:2] + b'\x00' * len(filters))
        return conn, filters
    except BaseException:
        conn.close()
        raise


class ServiceTests(unittest.TestCase):
    # Reuse only fixture setup.
    setUp = replay.ProductTests.setUp

    def eventually(self, predicate):
        deadline = time.monotonic() + 2
        while not predicate():
            if time.monotonic() > deadline:
                self.fail('no se observó el estado esperado en loopback')
            time.sleep(0.01)

    def test_tcp_advisory_stale_disconnect_and_reconnect(self):
        from lazarillo import Product
        prod = Product(dict(self.cfg, espectre_devices={DEVICE: 'salon'}), self.base)
        clock = [1.0]
        with listener() as broker:
            svc = LiveService(prod, {'schema': SERVICE_SCHEMA,
                                     'mqtt': {'mode': 'tcp', 'port': broker.getsockname()[1]}},
                              clock=lambda: clock[0])
            svc.start()
            self.addCleanup(svc.stop)
            peers = {}
            for _ in range(2):
                conn, filters = accept(broker)
                self.addCleanup(conn.close)
                peers[tuple(filters)] = conn
            conn = peers[(f'{BASE}/health', f'{BASE}/motion')]
            self.assertIn(('uwb/tag/+/status', 'lazarillo/csi/+/activity'), peers)
            with conn:
                publish(conn, f'{BASE}/health', HEALTH, True)
                publish(conn, f'{BASE}/motion', MOTION, True)
                publish(conn, f'{BASE}/motion', dict(MOTION, timestamp_ms=42001))
                self.eventually(lambda: DEVICE in svc.espectre_advisory())
                self.assertEqual(svc.espectre_advisory()[DEVICE]['device_timestamp_ms'], 42001)
                clock[0] = 3.001
                self.assertEqual(svc.espectre_advisory(), {})
                publish(conn, f'{BASE}/motion', dict(MOTION, timestamp_ms=42002))
                self.eventually(lambda: DEVICE in svc.espectre_advisory())
            self.eventually(lambda: not svc.espectre_advisory())
            conn, _ = accept(broker)
            with conn:
                # Reconnect must not restore the prior observation; only fresh motion does.
                self.assertEqual(svc.espectre_advisory(), {})
                publish(conn, f'{BASE}/health', HEALTH, True)
                publish(conn, f'{BASE}/motion', dict(MOTION, timestamp_ms=42003))
                self.eventually(lambda: DEVICE in svc.espectre_advisory())
                publish(conn, f'{BASE}/health', {'status': 'offline', 'online': False}, True)
                self.eventually(lambda: not svc.espectre_advisory())
                self.assertEqual(prod.consumer.csi, {})
                self.assertEqual(prod.latest, {})
                self.assertEqual(list(prod.alerts.historial), [])
                self.assertEqual(svc.transport.q.qsize(), 0)
                svc.stop()

    def test_primary_ingress_filters_before_queue_and_core(self):
        from lazarillo import Product
        prod = Product(dict(self.cfg, espectre_devices={DEVICE: 'salon'}), self.base)
        svc = LiveService(prod, {'schema': SERVICE_SCHEMA, 'mqtt': {'mode': 'tcp', 'port': 1883}})
        # Use the actual callback registration with an in-process transport stub.
        with patch('mqtt_client.MqttClient') as client:
            svc._start_mqtt()
            callback = client.call_args.args[4]
            callback(f'{BASE}/health', HEALTH, True)
            callback(f'{BASE}/motion', MOTION, False)
            self.assertTrue(svc.transport.q.empty())
            callback(self.uwb['topic'], self.uwb['payload'], False)
            self.assertEqual(svc.transport.q.qsize(), 1)
        with patch.object(prod, 'step') as product_step:
            self.assertIsNone(svc.core.handle_mqtt({'topic': f'{BASE}/motion'}, 0))
            product_step.assert_not_called()
        with patch.object(svc, '_rec') as record:
            svc._do_entry((0, 100, 'mqtt', f'{BASE}/motion', MOTION, False))
            record.assert_not_called()
        self.assertEqual(svc.core.accepted, 0)
        self.assertEqual(svc.core.rejected, 0)
        self.assertEqual(prod.espectre.advisory(0), {})

    def test_dedicated_ingress_accepts_only_allowed_device_and_message_types(self):
        from lazarillo import Product
        prod = Product(dict(self.cfg, espectre_devices={DEVICE: 'salon'}), self.base)
        svc = LiveService(prod, {'schema': SERVICE_SCHEMA, 'mqtt': {'mode': 'tcp', 'port': 1883}})
        with patch('mqtt_client.MqttClient') as client:
            svc._start_espectre()
            callback = client.call_args.args[4]
            callback(self.uwb['topic'], self.uwb['payload'], False)
            unknown_base = f'{BASE.rsplit("/", 1)[0]}/0000000000000000'
            callback(f'{unknown_base}/health', HEALTH, True)
            callback(f'{unknown_base}/motion', MOTION, False)
            callback(f'{BASE}/health', HEALTH, True)
            callback(f'{BASE}/fault', MOTION, False)
            self.assertEqual(svc.espectre_advisory(), {})
            callback(f'{BASE}/motion', MOTION, False)
            self.assertIn(DEVICE, svc.espectre_advisory())
        self.assertTrue(svc.transport.q.empty())
        self.assertEqual(prod.latest, {})
        self.assertEqual(list(prod.alerts.historial), [])

    def test_aux_startup_failure_cleans_up_and_keeps_primary_running(self):
        from lazarillo import Product
        prod = Product(dict(self.cfg, espectre_devices={DEVICE: 'salon'}), self.base)
        svc = LiveService(prod, {'schema': SERVICE_SCHEMA, 'mqtt': {'mode': 'tcp', 'port': 1883}},
                          clock=lambda: 1.0, wall_clock=lambda: 100.0)
        with patch('mqtt_client.MqttClient') as client:
            primary, auxiliary = unittest.mock.Mock(), unittest.mock.Mock()
            def create(*args, **kwargs):
                if args[2] == 'lazarillo-service':
                    return primary
                def partial_start():
                    args[4](f'{BASE}/health', HEALTH, True)
                    args[4](f'{BASE}/motion', MOTION, False)
                    raise RuntimeError('diagnostic must not record exception text')
                auxiliary.start.side_effect = partial_start
                # Cleanup failure is also isolated from primary startup/shutdown.
                auxiliary.close.side_effect = OSError('internal detail')
                return auxiliary
            client.side_effect = create
            try:
                svc.start()
                primary.start.assert_called_once_with()
                auxiliary.close.assert_called_once_with()
                primary.close.assert_not_called()
                self.assertEqual(svc.espectre_advisory(), {})
                self.assertIsNone(svc._espectre_client)
                self.assertEqual([e['state'] for e in svc.conn_events],
                                 ['ESPECTRE_CLEANUP_FAILED', 'ESPECTRE_START_FAILED'])
                self.assertEqual(svc.conn_events[-1]['detail'], {'error_type': 'RuntimeError'})
                client.call_args_list[0].args[4](self.uwb['topic'], self.uwb['payload'], False)
                self.eventually(lambda: 7 in prod.latest)
                self.assertEqual(svc.core.accepted, 1)
            finally:
                svc.stop()
            primary.close.assert_called_once_with()

    def test_no_transport_when_disabled_or_sim(self):
        from lazarillo import Product
        cases = ((self.cfg, {'mode': 'tcp', 'port': 1883}),
                 (dict(self.cfg, espectre_devices={DEVICE: 'salon'}), {'mode': 'sim'}))
        for cfg, mqtt in cases:
            svc = LiveService(Product(cfg, self.base), {'schema': SERVICE_SCHEMA, 'mqtt': mqtt})
            with patch('mqtt_client.MqttClient') as client:
                svc._start_espectre()
                client.assert_not_called()
            self.assertEqual(svc.espectre_advisory(), {})
