#!/usr/bin/env python3
"""Tests del cliente MQTT 3.1.1 QoS0 contra un broker de prueba en loopback
escrito aqui mismo. SIMULADO: nunca un broker real ni el de Nico."""
import socket
import struct
import sys
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (HERE, ROOT / 'mqtt'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from mqtt_client import MqttClient, MqttError, _read_packet, _enc_utf, _enc_remaining
from lazarillo_topics import topic_match


def wait_for(cond, timeout=3.0, what='condicion'):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError('timeout esperando %s' % what)


class MiniBroker:
    """Broker MQTT 3.1.1 minimo de prueba: CONNACK ok, SUBACK QoS0, PINGRESP,
    PUBLISH QoS0 a suscriptores con comodines. Solo loopback, solo tests."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(5)
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self.clients = []   # (conn, filters)
        self.pings = 0
        self.lock = threading.Lock()
        self._stop = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        filters = []
        entry = (conn, filters)
        try:
            t, _f, _b = _read_packet(conn)  # CONNECT
            if t != 1:
                return
            conn.sendall(b'\x20\x02\x00\x00')  # CONNACK ok
            with self.lock:
                self.clients.append(entry)
            while True:
                t, _f, body = _read_packet(conn)
                if t == 8:  # SUBSCRIBE
                    pid = struct.unpack('!H', body[:2])[0]
                    i = 2
                    granted = []
                    while i < len(body):
                        ln = struct.unpack('!H', body[i:i + 2])[0]
                        filters.append(body[i + 2:i + 2 + ln].decode())
                        i += 2 + ln
                        granted.append(body[i])
                        i += 1
                    conn.sendall(b'\x90' + _enc_remaining(2 + len(granted))
                                 + struct.pack('!H', pid) + bytes(granted))
                elif t == 12:  # PINGREQ
                    conn.sendall(b'\xd0\x00')
                    with self.lock:
                        self.pings += 1
                elif t == 14:  # DISCONNECT
                    break
        except (OSError, MqttError):
            pass
        finally:
            with self.lock:
                if entry in self.clients:
                    self.clients.remove(entry)
            try:
                conn.close()
            except OSError:
                pass

    def publish(self, topic, payload, retain=False):
        data = _enc_utf(topic) + (payload.encode() if isinstance(payload, str) else payload)
        pkt = bytes([0x30 | (1 if retain else 0)]) + _enc_remaining(len(data)) + data
        with self.lock:
            targets = [c for c, fs in self.clients
                       if any(topic_match(f, topic) for f in fs)]
        for c in targets:
            c.sendall(pkt)

    def drop_all(self):
        with self.lock:
            conns = [c for c, _ in self.clients]
        for c in conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass

    def close(self):
        self._stop = True
        self.drop_all()
        try:
            self.sock.close()
        except OSError:
            pass


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.broker = MiniBroker()
        self.msgs = []
        self.states = []
        self.lock = threading.Lock()

    def tearDown(self):
        self.broker.close()

    def make_client(self, **kw):
        args = dict(host='127.0.0.1', port=self.broker.port,
                    client_id='test-svc', filters=['uwb/tag/+/status'],
                    on_message=lambda t, p, r: (self.lock.acquire(),
                                                self.msgs.append((t, p, r)),
                                                self.lock.release()),
                    on_state=lambda s, d: (self.lock.acquire(),
                                           self.states.append(s),
                                           self.lock.release()),
                    keepalive_s=1, backoff_initial_s=0.1, backoff_max_s=0.4,
                    io_timeout_s=0.2)
        args.update(kw)
        c = MqttClient(**args)
        c.start()
        return c

    def state_count(self, s):
        with self.lock:
            return self.states.count(s)

    def test_connect_subscribe_receive(self):
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT')
            self.broker.publish('uwb/tag/7/status', '{"seq":0}')
            wait_for(lambda: len(self.msgs) == 1, what='PUBLISH')
            topic, payload, retained = self.msgs[0]
            self.assertEqual(topic, 'uwb/tag/7/status')
            self.assertEqual(payload, b'{"seq":0}')
            self.assertFalse(retained)
        finally:
            c.close()

    def test_retained_flag_propagates(self):
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT')
            self.broker.publish('uwb/tag/7/status', '{"seq":0}', retain=True)
            wait_for(lambda: len(self.msgs) == 1, what='PUBLISH retained')
            self.assertTrue(self.msgs[0][2])
        finally:
            c.close()

    def test_reconnect_with_backoff_and_resubscribe(self):
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT')
            self.broker.drop_all()
            wait_for(lambda: self.state_count('CONNECTED') == 2,
                     what='reconexion')
            self.assertGreaterEqual(self.state_count('DISCONNECTED'), 1)
            self.assertGreaterEqual(self.state_count('RECONNECTING'), 1)
            # la suscripcion se restablece sola tras reconectar
            self.broker.publish('uwb/tag/8/status', '{"seq":1}')
            wait_for(lambda: len(self.msgs) == 1, what='PUBLISH tras reconexion')
            self.assertEqual(self.msgs[0][0], 'uwb/tag/8/status')
        finally:
            c.close()

    def test_keepalive_ping(self):
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT')
            wait_for(lambda: self.broker.pings >= 1, timeout=3.0, what='PINGREQ')
        finally:
            c.close()

    def test_ping_sent_despite_incoming_telemetry(self):
        # _last_io se refresca al recibir PUBLISH; el keepalive MQTT depende
        # del ultimo paquete ENVIADO por el cliente. Con telemetria entrante
        # continua debe seguir habiendo PINGREQ.
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT')
            end = time.monotonic() + 1.6
            seq = 0
            while time.monotonic() < end:
                self.broker.publish('uwb/tag/7/status',
                                    '{"seq":%d}' % seq)
                seq += 1
                time.sleep(0.05)
            wait_for(lambda: self.broker.pings >= 1, timeout=2.0,
                     what='PINGREQ con trafico entrante')
        finally:
            c.close()

    def test_last_sent_advances_on_ping(self):
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT')
            first = c._last_sent
            wait_for(lambda: self.broker.pings >= 1, timeout=3.0, what='PINGREQ')
            self.assertGreater(c._last_sent, first)
        finally:
            c.close()

    def test_non_loopback_refused(self):
        with self.assertRaises(ValueError):
            MqttClient('10.0.0.1', 1883, 'x', ['uwb/#'], lambda *a: None)
        with self.assertRaises(ValueError):
            MqttClient('example.com', 1883, 'x', ['uwb/#'], lambda *a: None)


if __name__ == '__main__':
    unittest.main()
