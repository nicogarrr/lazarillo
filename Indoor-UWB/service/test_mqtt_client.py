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

TEST_PW = 'secreto' + '-de-prueba'  # literal de test, no un secreto real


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

    def __init__(self, tls_context=None):
        self.tls_context = tls_context
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(5)
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self.clients = []   # (conn, filters)
        self.connect_bodies = []  # cuerpos CONNECT crudos (auth/TLS tests)
        self.pings = 0
        self.lock = threading.Lock()
        self._stop = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
                if self.tls_context is not None:
                    try:
                        conn = self.tls_context.wrap_socket(conn, server_side=True)
                    except OSError:
                        continue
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
            with self.lock:
                self.connect_bodies.append(_b)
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

    def test_auth_connect_flags_and_payload(self):
        c = self.make_client(username='servicio', password=TEST_PW)
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT auth')
            body = self.broker.connect_bodies[0]
            # variable header: 'MQTT' + nivel 4 + flags + keepalive(2)
            self.assertEqual(body[6], 4)
            self.assertEqual(body[7] & 0xC2, 0xC2)  # user+pass+clean session
            self.assertIn(b'servicio', body)
            self.assertIn(b'secreto-de-prueba', body)
        finally:
            c.close()

    def test_anonymous_connect_unchanged_without_auth(self):
        c = self.make_client()
        try:
            wait_for(lambda: self.state_count('CONNECTED') == 1, what='CONNECT anon')
            body = self.broker.connect_bodies[0]
            self.assertEqual(body[7], 0x02)  # solo clean session, como siempre
        finally:
            c.close()

    def test_password_without_username_and_bad_ca_refused(self):
        with self.assertRaises(ValueError):
            MqttClient('127.0.0.1', 1883, 'x', ['uwb/#'], lambda *a: None,
                       password=TEST_PW)
        with self.assertRaises(ValueError):
            MqttClient('127.0.0.1', 8883, 'x', ['uwb/#'], lambda *a: None,
                       tls_ca_file='/no/existe/ca.crt')

    def test_tls_against_plaintext_broker_fails_closed(self):
        # Broker en claro + cliente TLS: el handshake falla, nunca hay
        # CONNECT en claro (ni credenciales) y nunca CONNECTED.
        import ssl as _ssl
        ca = _ssl.get_default_verify_paths().cafile
        if not ca:
            self.skipTest('sin bundle CA del sistema para el ensayo')
        c = self.make_client(username='servicio', password=TEST_PW,
                             tls_ca_file=ca, tls_server_hostname='localhost')
        try:
            wait_for(lambda: self.state_count('DISCONNECTED') >= 1,
                     timeout=5.0, what='fallo TLS')
            self.assertEqual(self.state_count('CONNECTED'), 0)
            # El MiniBroker puede parsear el ClientHello como un paquete
            # cualquiera; lo que no puede aparecer es un CONNECT en claro
            # con el usuario o el secreto.
            for body in self.broker.connect_bodies:
                self.assertNotIn(b'servicio', body)
                self.assertNotIn(b'secreto-de-prueba', body)
                self.assertNotIn(b'MQTT', body)
        finally:
            c.close()

    def test_tls_auth_roundtrip_with_local_ca(self):
        # CA y certificado de servidor generados en el test (openssl local,
        # loopback): CONNECTED solo si TLS verifica y auth viaja cifrada.
        import shutil, ssl as _ssl, subprocess, tempfile
        if not shutil.which('openssl'):
            self.skipTest('sin openssl para generar la CA de ensayo')
        with tempfile.TemporaryDirectory() as d:
            def sh(*args):
                subprocess.run(args, check=True, capture_output=True)
            sh('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
               '-keyout', d + '/ca.key', '-out', d + '/ca.crt', '-days', '1',
               '-subj', '/CN=lazarillo-test-ca')
            sh('openssl', 'req', '-newkey', 'rsa:2048', '-nodes',
               '-keyout', d + '/srv.key', '-out', d + '/srv.csr',
               '-subj', '/CN=localhost')
            with open(d + '/ext.cnf', 'w') as f:
                f.write('subjectAltName=DNS:localhost,IP:127.0.0.1\n')
            sh('openssl', 'x509', '-req', '-in', d + '/srv.csr',
               '-CA', d + '/ca.crt', '-CAkey', d + '/ca.key', '-CAcreateserial',
               '-out', d + '/srv.crt', '-days', '1', '-extfile', d + '/ext.cnf')
            ctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(d + '/srv.crt', d + '/srv.key')
            ctx.minimum_version = _ssl.TLSVersion.TLSv1_2
            broker = MiniBroker(tls_context=ctx)
            try:
                c = MqttClient('127.0.0.1', broker.port, 'test-svc',
                               ['uwb/tag/+/status'],
                               lambda t, p, r: self.msgs.append((t, p, r)),
                               on_state=lambda s, dd: self.states.append(s),
                               keepalive_s=1, backoff_initial_s=0.1,
                               backoff_max_s=0.4, io_timeout_s=0.2,
                               username='servicio',
                               password=TEST_PW,
                               tls_ca_file=d + '/ca.crt',
                               tls_server_hostname='localhost')
                c.start()
                try:
                    wait_for(lambda: self.state_count('CONNECTED') == 1,
                             timeout=5.0, what='CONNECT TLS+auth')
                    self.assertEqual(broker.connect_bodies[0][7] & 0xC2, 0xC2)
                    broker.publish('uwb/tag/7/status', '{"seq":0}')
                    wait_for(lambda: len(self.msgs) == 1, what='PUBLISH TLS')
                finally:
                    c.close()
            finally:
                broker.close()


if __name__ == '__main__':
    unittest.main()
