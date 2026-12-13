#!/usr/bin/env python3
"""Tests del servicio en vivo (brecha 2). Todo SIMULADO en loopback/proceso;
nada toca hardware, brokers reales, HA real ni personas."""
import json
import queue
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (HERE, ROOT / 'product', ROOT / 'mqtt'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import service
from lazarillo import Product
from _test_fixture import product_config

PRODUCT_CFG_PATH = ROOT / 'product' / 'config.sim.json'
UDP_PORT = 50599


def make_product():
    # Config sim + solver falso solo para la validacion de existencia: estos
    # tests no ejecutan Rust (no hay binario compilado aqui).
    cfg, path = product_config()
    return Product(cfg, path.resolve().parent)


def svc_cfg(**over):
    cfg = json.loads((HERE / 'examples' / 'service.sim.json').read_text())
    cfg['udp'] = {'enabled': False}
    cfg['timers']['tick_ms'] = 20
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


def env(t, tag=7, boot=1, seq=0, x=2.0, y=2.0, retained=False):
    return {'received_s': t, 'frame_id': 'demo-meters-floor0',
            'topic': 'uwb/tag/%d/status' % tag,
            'payload': {'tag_id': tag, 'boot_id': boot, 'seq': seq, 'units': 'm',
                        'fix_valid': True, 'fix_age_ms': 10, 'z_clamped': False,
                        'position': {'x': x, 'y': y, 'z': 1.0}},
            'retained': retained}


def csi_env(t, node='1', seq=0, active=True):
    return {'received_s': t, 'frame_id': 'demo-meters-floor0',
            'topic': 'lazarillo/csi/%s/activity' % node,
            'payload': {'active': active, 'seq': seq, 'boot_id': 1}}


def udp_packet(node=1, flags=1, ts=1000, br=1500):
    return struct.pack('<IBBH IbB2sffII', 0xC5110002, node, flags, br, 0,
                       -60, 1, b'\0\0', 0.5, 0.9, ts, 0)


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.p = make_product()

    def core(self, **timers):
        t = {'no_data_s': 5, 'csi_expiry_ms': None, 'tick_ms': 20}
        t.update(timers)
        return service.ServiceCore(self.p, t)

    def test_valid_flow_uses_validated_pipeline(self):
        c = self.core()
        r = c.handle_mqtt(env(0.0), 0.0)
        self.assertEqual(r['external_notifications'], 'NONE')
        self.assertEqual(r['position']['mode'], 'UWB_ONLY_CSI_ADVISORY')
        self.assertIn('zone', r)  # el valor lo fija la entrada offline (paridad)
        self.assertTrue(r['ha_simulated_messages'])
        self.assertFalse(r['baseline_experiment']['imu']['enabled'])
        self.assertEqual(c.health()['external_notifications'], 'NONE')

    def test_no_data_timer_fires_without_messages_and_resumes(self):
        c = self.core()
        c.handle_mqtt(env(0.0), 0.0)
        for t in (1.0, 2.0, 3.0, 4.0, 5.0):
            c.on_tick(t)
        self.assertEqual(list(c.events), [])  # aun dentro de la ventana
        c.on_tick(6.0)
        kinds = [e['type'] for e in c.events]
        self.assertEqual(kinds, ['TAG_NO_DATA'])
        self.assertEqual(c.events[0]['tag_id'], 7)
        self.assertIn('NUNCA de persona', c.events[0]['note'])
        c.on_tick(6.5)
        self.assertEqual(len(c.events), 1)  # no repite mientras siga sin datos
        c.handle_mqtt(env(7.0, seq=1), 7.0)
        kinds = [e['type'] for e in c.events]
        self.assertEqual(kinds, ['TAG_NO_DATA', 'TAG_DATA_RESUMED'])
        self.assertAlmostEqual(c.events[1]['silent_s'], 7.0, places=3)
        h = c.health()
        self.assertEqual(h['tags_known'], [[7, 1]])
        self.assertEqual(h['tags_no_data'], [])

    def test_csi_advisory_expires_without_messages(self):
        # CSI (~1 Hz) usa csi_max_age_ms=2000, NO el max_age_ms=500 de UWB.
        c = self.core()
        c.handle_mqtt(csi_env(0.0), 0.0)
        c.on_tick(1.9)
        self.assertEqual(list(c.events), [])
        c.on_tick(2.1)
        self.assertEqual([e['type'] for e in c.events], ['CSI_ADVISORY_EXPIRED'])
        self.assertEqual(c.events[0]['node_id'], '1')
        c.handle_mqtt(csi_env(2.5, seq=1), 2.5)  # dato fresco rearma
        c.on_tick(2.6)
        self.assertEqual(len(c.events), 1)
        c.on_tick(4.6)                            # 2.1 s > 2 s
        self.assertEqual(len(c.events), 2)
        self.assertEqual(c.csi_expiry_ms, 2000)

    def test_csi_expiry_override_does_not_touch_uwb(self):
        c = self.core(csi_expiry_ms=500)
        self.assertEqual(c.csi_expiry_ms, 500)
        self.assertEqual(self.p.consumer.max_age_ms, 500)
        c.handle_mqtt(csi_env(0.0), 0.0)
        c.on_tick(0.6)
        self.assertEqual([e['type'] for e in c.events], ['CSI_ADVISORY_EXPIRED'])

    def test_reject_resilience(self):
        c = self.core()
        c.handle_mqtt(env(0.0), 0.0)
        c.handle_mqtt(env(1.0, seq=1, retained=True), 1.0)      # retained
        c.handle_mqtt(dict(env(2.0, seq=1), payload='no es json{'), 2.0)
        c.handle_mqtt(env(3.0, seq=0), 3.0)                      # seq reordenado
        e = env(4.0, seq=1)
        e['payload']['fix_age_ms'] = 600                          # stale (>500)
        c.handle_mqtt(e, 4.0)
        self.assertEqual(c.rejected, 4)
        self.assertEqual(len(c.results), 1)
        r = c.handle_mqtt(env(5.0, seq=1), 5.0)                   # sigue vivo
        self.assertIsNotNone(r)
        self.assertEqual(c.rejected, 4)
        reasons = [e['reason'] for e in c.events]
        self.assertTrue(any('retained' in r for r in reasons))

    def test_reboot_retires_old_boot(self):
        c = self.core()
        c.handle_mqtt(env(0.0, boot=1, seq=0), 0.0)
        c.handle_mqtt(env(1.0, boot=2, seq=0), 1.0)   # reinicio del tag
        c.handle_mqtt(env(2.0, boot=1, seq=1), 2.0)   # boot viejo: rechazado
        self.assertEqual(c.rejected, 1)
        types = [e['type'] for e in c.events]
        self.assertEqual(types, ['TAG_BOOT_SUPERSEDED', 'REJECTED_MQTT'])
        self.assertEqual(c.events[0]['old_boot_id'], 1)
        self.assertEqual(c.events[0]['new_boot_id'], 2)
        self.assertIn('retired boot', c.events[1]['reason'])
        self.assertEqual(len(self.p.elders), 2)       # estado separado por boot
        self.assertEqual(sorted(c.last_fix), [(7, 2)])

    def test_monotonic_per_tag(self):
        c = self.core()
        c.handle_mqtt(env(1.0, seq=0), 1.0)
        c.handle_mqtt(env(1.0, seq=1), 1.0)           # mismo t, mismo tag: no
        self.assertEqual(c.rejected, 1)
        c.handle_mqtt(env(1.0, tag=8, seq=0), 1.0)    # mismo t, otro tag: si
        self.assertEqual(len(c.results), 2)

    def test_wall_clock_separate_and_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            rec = Path(d) / 'session.jsonl'
            svc = service.LiveService(self.p, svc_cfg(), record_path=str(rec),
                                      clock=lambda: 5.0,
                                      wall_clock=lambda: 1700000000.0)
            svc._record = open(rec, 'w')
            svc.transport.put(('mqtt', 'uwb/tag/7/status',
                               json.dumps(env(0.0)['payload']), False))
            entry = svc.transport.q.get_nowait()
            self.assertEqual(entry[0], 5.0)              # orden: monotono
            self.assertEqual(entry[1], 1700000000.0)     # epoch de pared
            svc._do_entry(entry)
            svc._record.close(); svc._record = None
            lines = [json.loads(x) for x in rec.read_text().splitlines()]
            mqtt = [x for x in lines if x['kind'] == 'mqtt'][0]
            self.assertEqual(mqtt['received_s'], 5.0)
            self.assertEqual(mqtt['wall_s'], 1700000000.0)
            self.assertTrue(all('wall_s' in x for x in lines))
            # replay reproduce el wall_s grabado (paridad)
            rep = service.replay_session(make_product(), svc_cfg(), rec)
            self.assertEqual(rep.results[0]['wall_s'], 1700000000.0)
            self.assertEqual(rep.results[0]['wall_s_source'], 'ENVELOPE')

    def test_replay_without_wall_s_warns_and_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            rec = Path(d) / 'old.jsonl'
            rec.write_text(json.dumps({'kind': 'mqtt', 'received_s': 3.0,
                                       'frame_id': 'demo-meters-floor0',
                                       'topic': 'uwb/tag/7/status',
                                       'payload': env(3.0)['payload'],
                                       'retained': False}) + '\n')
            with self.assertWarns(RuntimeWarning):
                rep = service.replay_session(make_product(), svc_cfg(), rec)
            self.assertEqual(rep.results[0]['wall_s'], 3.0)
            self.assertEqual(rep.results[0]['wall_s_source'], 'RECEIVED_S_FALLBACK')

    def test_internal_product_failure_rejected_loop_alive(self):
        c = self.core()
        orig = self.p.step
        state = {'first': True}

        def boom(envelope):
            if state['first']:
                state['first'] = False
                raise RuntimeError('solver exploded')
            return orig(envelope)

        self.p.step = boom
        try:
            self.assertIsNone(c.handle_mqtt(env(0.0), 0.0))
            self.assertEqual(c.rejected, 1)
            self.assertEqual(c.events[-1]['type'], 'REJECTED_MQTT')
            self.assertIn('RuntimeError', c.events[-1]['reason'])
            self.assertTrue(c.events[-1]['internal_error'])
            r = c.handle_mqtt(env(1.0, seq=1), 1.0)   # el bucle sigue vivo
            self.assertIsNotNone(r)
        finally:
            self.p.step = orig

    def test_tick_internal_failure_is_contained(self):
        svc = service.LiveService(self.p, svc_cfg())
        orig = self.p.tick

        def boom(t):
            raise RuntimeError('wall clock jump')

        self.p.tick = boom
        try:
            svc._do_tick()          # no debe propagar fuera del bucle
            self.assertEqual(svc.core.rejected, 1)
            self.assertEqual(svc.core.events[-1]['type'], 'REJECTED_TICK')
        finally:
            self.p.tick = orig

    def test_udp_observation_updates_elder_hint(self):
        c = self.core()
        c.handle_mqtt(env(0.0), 0.0)                 # elder en 'salon'
        self.assertTrue(c.handle_udp(udp_packet(ts=1000, flags=0),
                                     '127.0.0.1', 1.0))
        self.assertIs(self.p.elders[(7, 1)].csi_empty, True)
        ev = [e for e in c.events if e['type'] == 'UDP_OBSERVATION'][0]
        self.assertEqual(ev['zone'], 'salon')
        self.assertTrue(ev['csi_room_empty'])
        self.assertTrue(c.handle_udp(udp_packet(ts=1001, flags=1),
                                     '127.0.0.1', 2.0))
        self.assertIs(self.p.elders[(7, 1)].csi_empty, False)

    def test_udp_observation_feeds_advisory_and_dup_rejected(self):
        c = self.core()
        self.assertTrue(c.handle_udp(udp_packet(ts=1000), '127.0.0.1', 1.0))
        self.assertFalse(c.handle_udp(udp_packet(ts=1000), '127.0.0.1', 1.1))  # ts dup
        self.assertFalse(c.handle_udp(udp_packet(ts=1001), '10.9.9.9', 1.2))   # ip no autorizada
        r = c.handle_mqtt(env(1.3, seq=0), 1.3)
        adv = r['position']['csi']
        self.assertIn('1', adv)
        self.assertEqual(adv['1']['zone'], 'salon')
        self.assertEqual(r['position']['csi_person_association'], 'UNKNOWN')
        self.assertEqual(r['position']['alarm_control'], 'NONE')
        types = [e['type'] for e in c.events]
        self.assertEqual(types, ['UDP_OBSERVATION', 'REJECTED_UDP', 'REJECTED_UDP'])

    def test_reboot_supersede_stops_old_boot_no_data(self):
        c = self.core()
        c.handle_mqtt(env(0.0, boot=1, seq=0), 0.0)
        c.on_tick(6.0)                                  # (7,1) sin datos
        self.assertEqual([e['type'] for e in c.events], ['TAG_NO_DATA'])
        self.assertEqual(c.events[0]['boot_id'], 1)
        c.handle_mqtt(env(7.0, boot=2, seq=0), 7.0)     # reboot: supersede
        ev = c.events[1]
        self.assertEqual(ev['type'], 'TAG_BOOT_SUPERSEDED')
        self.assertTrue(ev['old_boot_was_no_data'])
        self.assertEqual(c.no_data, set())
        self.assertEqual(sorted(c.last_fix), [(7, 2)])
        for t in (8.0, 9.0, 10.0, 11.0):                # (7,1) nunca vuelve
            c.on_tick(t)
        self.assertEqual(len(c.events), 2)
        c.on_tick(13.0)                                 # solo (7,2) puede caducar
        self.assertEqual(c.events[2]['type'], 'TAG_NO_DATA')
        self.assertEqual(c.events[2]['boot_id'], 2)
        self.assertEqual(len(c.events), 3)

    def test_bounded_history_ring_buffer(self):
        c = self.core()
        c.results = c.results.__class__(maxlen=3)       # acota para el test
        c.events = c.events.__class__(maxlen=2)
        for i in range(5):
            c.handle_mqtt(env(float(i), seq=i), float(i))
        self.assertEqual(len(c.results), 3)             # ring: ultimos 3
        self.assertEqual(c.results_total, 5)            # total lo cuenta todo
        self.assertEqual(c.results[0]['position']['seq'], 2)
        for t in range(6, 12):
            c.on_tick(float(t))                         # 1 TAG_NO_DATA
        for i in range(5, 9):                           # 4 eventos mas
            c.handle_mqtt(dict(env(float(i), seq=i), payload='mal{'), float(i))
        self.assertEqual(len(c.events), 2)
        self.assertEqual(c.events_total, 5)
        h = c.health()
        self.assertEqual(h['results_total'], 5)
        self.assertEqual(h['results_buffered'], 3)
        self.assertEqual(h['events_total'], 5)
        self.assertEqual(h['events_buffered'], 2)

    def test_backpressure_drop_oldest_counted(self):
        tr = service.SingleTransport(3, clock=lambda: next(ticks))
        ticks = iter([0.1, 0.2, 0.3, 0.4, 0.5])
        for i in range(5):
            tr.put(('mqtt', 'uwb/tag/7/status', '{}', False))
        self.assertEqual(tr.dropped, 2)
        c = self.core()
        c.sync_drops(tr.dropped, 1.0)
        self.assertEqual(c.events[0]['type'], 'BACKPRESSURE_DROP')
        self.assertEqual(c.events[0]['dropped_total'], 2)
        c.sync_drops(tr.dropped, 1.1)
        self.assertEqual(len(c.events), 1)
        first = tr.q.get_nowait()
        self.assertEqual(first[0], 0.3)  # los dos mas viejos se descartaron

    def test_loopback_guards(self):
        with self.assertRaises(ValueError):
            service.validate_service_config(
                svc_cfg(mqtt={'mode': 'tcp', 'host': '192.168.1.10', 'port': 1883}))
        with self.assertRaises(ValueError):
            service.validate_service_config(
                svc_cfg(udp={'enabled': True, 'bind': '0.0.0.0', 'port': 50550}))
        with self.assertRaises(ValueError):
            service.validate_service_config({'schema': 'otro'})

    def test_extract_offline_input_format(self):
        with tempfile.TemporaryDirectory() as d:
            sess = Path(d) / 's.jsonl'
            with open(sess, 'w') as f:
                f.write(json.dumps({'kind': 'mqtt', 'received_s': 1.5,
                                    'frame_id': 'f', 'topic': 'uwb/tag/7/status',
                                    'payload': '{"a":1}', 'retained': False}) + '\n')
                f.write(json.dumps({'kind': 'tick', 'received_s': 2.0}) + '\n')
                f.write(json.dumps({'kind': 'udp', 'received_s': 2.5,
                                    'source_ip': '127.0.0.1',
                                    'packet_b64': 'AA=='}) + '\n')
            out = Path(d) / 'in.jsonl'
            self.assertEqual(service.extract_offline_input(sess, out), 1)
            line = json.loads(out.read_text().strip())
            for k in ('received_s', 'frame_id', 'topic', 'payload', 'retained'):
                self.assertIn(k, line)


class SecureConfigTest(unittest.TestCase):
    """mqtt.auth/tls + udp.auth: opt-in fail-closed, sim intacta."""

    def tcp(self, **mqtt):
        base = {'mode': 'tcp', 'host': '127.0.0.1', 'port': 8883}
        base.update(mqtt)
        return svc_cfg(mqtt=base)

    def test_sim_rejects_auth_and_tls(self):
        for mqtt in ({'mode': 'sim', 'auth': {'username': 'servicio',
                                              'secret': 'mqtt-servicio'}},
                     {'mode': 'sim', 'tls': {'ca_file': '/etc/ca.crt'}}):
            with self.assertRaises(ValueError):
                service.validate_service_config(svc_cfg(mqtt=mqtt))

    def test_inline_password_rejected(self):
        with self.assertRaises(ValueError):
            service.validate_service_config(self.tcp(
                tls={'ca_file': '/etc/ca.crt'},
                auth={'username': 'servicio', 'password': 'en-claro'}))

    def test_auth_without_tls_needs_explicit_plaintext(self):
        with self.assertRaises(ValueError):
            service.validate_service_config(self.tcp(
                auth={'username': 'servicio', 'secret': 'mqtt-servicio'}))
        cfg = service.validate_service_config(self.tcp(
            auth={'username': 'servicio', 'secret': 'mqtt-servicio',
                  'allow_plaintext_loopback': True}))
        self.assertEqual(cfg['mqtt']['auth']['username'], 'servicio')

    def test_auth_with_tls_ok_and_tls_needs_ca(self):
        cfg = service.validate_service_config(self.tcp(
            tls={'ca_file': '/etc/lazarillo/ca.crt',
                 'server_hostname': 'localhost'},
            auth={'username': 'servicio', 'secret': 'mqtt-servicio'}))
        self.assertEqual(cfg['mqtt']['tls']['server_hostname'], 'localhost')
        with self.assertRaises(ValueError):
            service.validate_service_config(self.tcp(tls={}))
        with self.assertRaises(ValueError):  # errata = fail-closed
            service.validate_service_config(self.tcp(
                tls={'ca_file': '/etc/ca.crt', 'insecure': True}))

    def test_udp_auth_validation(self):
        ok = svc_cfg(udp={'enabled': True, 'bind': '127.0.0.1', 'port': 50550,
                          'auth': {'required': True,
                                   'node_secrets': {'1': 'csi-nodo-1'}}})
        service.validate_service_config(ok)
        for auth in ({'required': False, 'node_secrets': {'1': 'csi-nodo-1'}},
                     {'required': True, 'node_secrets': {}},
                     {'required': True, 'node_secrets': {'x': 'csi-nodo-1'}}):
            with self.assertRaises(ValueError):
                service.validate_service_config(svc_cfg(
                    udp={'enabled': True, 'bind': '127.0.0.1', 'port': 50550,
                         'auth': auth}))


    def test_udp_auth_end_to_end_via_core_and_env_secret(self):
        # Secreto por env LAZARILLO_* (secretos.py); sin socket: el nucleo
        # sincrono es el mismo camino que usa el runtime en vivo.
        import os
        from unittest import mock
        sys.path.insert(0, str(ROOT / 'modules' / 'fusion'))
        from csi_wire import sign_edge_vitals
        key = 'clave-nodo-uno-de-prueba-0123456789abcdef'
        cfg = svc_cfg(udp={'enabled': True, 'bind': '127.0.0.1', 'port': 50550,
                           'auth': {'required': True,
                                    'node_secrets': {'1': 'csi-nodo-1'}}})
        with mock.patch.dict(os.environ, {'LAZARILLO_CSI_NODO_1': key}):
            keys = service._load_csi_node_keys(
                service.validate_service_config(cfg)['udp'])
        core = service.ServiceCore(make_product(), {'no_data_s': 10}, {},
                                   csi_node_keys=keys)
        self.assertFalse(core.handle_udp(udp_packet(ts=2000), '127.0.0.1', 1.0))
        self.assertTrue(core.handle_udp(
            sign_edge_vitals(key, udp_packet(ts=2000)), '127.0.0.1', 2.0))
        self.assertEqual((core.accepted, core.rejected), (1, 1))

    def test_sim_default_unchanged(self):
        cfg = service.validate_service_config(svc_cfg())
        self.assertNotIn('auth', cfg['mqtt'])
        self.assertNotIn('auth', cfg['udp'])

class FakeUdpSocket:
    """Transporte UDP fake en proceso: misma superficie que usa _udp_loop
    (setsockopt/bind/settimeout/recvfrom/close) sin socket real, porque el
    loopback UDP esta bloqueado en la VM del banco local. deliver() inyecta
    el datagrama que en produccion llegaria por la red; no prueba la red."""

    def __init__(self):
        self._q = queue.Queue()
        self.bound = None
        self.timeout = None
        self.closed = False

    def setsockopt(self, *args):
        pass

    def bind(self, addr):
        self.bound = addr

    def settimeout(self, timeout):
        self.timeout = timeout

    def recvfrom(self, _bufsize):
        try:
            return self._q.get(timeout=self.timeout or 0.1)
        except queue.Empty:
            raise socket.timeout

    def deliver(self, packet, src=('127.0.0.1', 50599)):
        self._q.put((packet, src))

    def close(self):
        self.closed = True

class LiveParityTest(unittest.TestCase):
    """Sesion en vivo limpia (hilo real, broker simulado + UDP fake) ->
    registro -> (a) replay del servicio: identico; (b) lazarillo.py offline
    sobre las lineas mqtt extraidas: resultados byte a byte identicos."""

    def test_live_replay_offline_parity(self):
        with tempfile.TemporaryDirectory() as d:
            record = str(Path(d) / 'session.jsonl')
            cfg = svc_cfg(udp={'enabled': True, 'bind': '127.0.0.1', 'port': UDP_PORT})
            product = make_product()
            product_cfg_path = product.base / 'config.json'
            udp_fake = FakeUdpSocket()
            svc = service.LiveService(product, cfg, record_path=record,
                                      udp_socket_factory=lambda: udp_fake)
            svc.start()
            try:
                fw = svc.broker.connect('fw-sim')
                for i in range(4):
                    fw.publish('uwb/tag/7/status', json.dumps(
                        {'tag_id': 7, 'boot_id': 1, 'seq': i, 'units': 'm',
                         'fix_valid': True, 'fix_age_ms': 10, 'z_clamped': False,
                         'position': {'x': 2.0 + 0.1 * i, 'y': 2.0, 'z': 1.0}}))
                    time.sleep(0.03)
                fw.publish('lazarillo/csi/1/activity',
                           json.dumps({'active': True, 'seq': 0, 'boot_id': 1}))
                udp_fake.deliver(udp_packet(ts=2000))
                time.sleep(0.05)
                fw.publish('uwb/tag/7/status', json.dumps(
                    {'tag_id': 7, 'boot_id': 1, 'seq': 4, 'units': 'm',
                     'fix_valid': True, 'fix_age_ms': 10, 'z_clamped': False,
                     'position': {'x': 2.5, 'y': 2.2, 'z': 1.0}}))
                time.sleep(0.3)
            finally:
                svc.stop()
            self.assertEqual(udp_fake.bound, ('127.0.0.1', UDP_PORT))
            self.assertTrue(udp_fake.closed)
            live = svc.core
            self.assertEqual(live.rejected, 0)
            self.assertEqual(len(live.results), 6)  # 5 uwb + 1 csi advisory
            adv = live.results[-1]['position']['csi']
            self.assertIn('1', adv)  # la observacion UDP alimenta el advisory
            self.assertIn('UDP_OBSERVATION', [e['type'] for e in live.events])

            # (a) replay del servicio: resultados y eventos identicos
            rep = service.replay_session(make_product(), cfg, record)
            dump = lambda xs: [json.dumps(x, allow_nan=False) for x in xs]
            self.assertEqual(dump(rep.results), dump(live.results))
            self.assertEqual(dump(rep.events), dump(live.events))

            # (b) paridad offline: las lineas mqtt son entrada de lazarillo.py
            offline_in = Path(d) / 'offline.jsonl'
            self.assertEqual(service.extract_offline_input(record, offline_in), 6)
            proc = subprocess.run(
                [sys.executable, str(ROOT / 'product' / 'lazarillo.py'),
                 '--config', str(product_cfg_path), '--input', str(offline_in)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            offline_lines = [l for l in proc.stdout.splitlines() if l.strip()]
            self.assertEqual(offline_lines, dump(live.results))  # byte a byte


class LiveRejectTest(unittest.TestCase):
    def test_live_service_survives_garbage(self):
        cfg = svc_cfg()
        svc = service.LiveService(make_product(), cfg)
        svc.start()
        try:
            fw = svc.broker.connect('fw-sim')
            fw.publish('uwb/tag/7/status', 'basura no json{')
            fw.publish('uwb/tag/7/status', json.dumps(
                {'tag_id': 7, 'boot_id': 1, 'seq': 0, 'units': 'm',
                 'fix_valid': True, 'fix_age_ms': 10, 'z_clamped': False,
                 'position': {'x': 2.0, 'y': 2.0, 'z': 1.0}}))
            time.sleep(0.3)
        finally:
            svc.stop()
        self.assertEqual(svc.core.rejected, 1)
        self.assertEqual(len(svc.core.results), 1)
        self.assertEqual(svc.core.results[0]['position']['tag_id'], 7)


class LiveTcpTest(unittest.TestCase):
    """Servicio completo sobre el cliente MQTT TCP loopback: conecta, recibe,
    sobrevive a un corte del broker (reconexion con backoff + resuscripcion)
    y sigue recibiendo. Broker de prueba local, nada real."""

    def test_live_over_tcp_with_reconnect(self):
        from test_mqtt_client import MiniBroker, wait_for
        broker = MiniBroker()
        try:
            cfg = svc_cfg(mqtt={'mode': 'tcp', 'host': '127.0.0.1',
                                'port': broker.port, 'keepalive_s': 1,
                                'reconnect': {'initial_s': 0.1, 'max_s': 0.4}})
            svc = service.LiveService(make_product(), cfg)
            svc.start()
            try:
                wait_for(lambda: any(e['state'] == 'CONNECTED'
                                     for e in svc.conn_events), what='CONNECT')
                msg = lambda s: json.dumps(
                    {'tag_id': 7, 'boot_id': 1, 'seq': s, 'units': 'm',
                     'fix_valid': True, 'fix_age_ms': 10, 'z_clamped': False,
                     'position': {'x': 2.0, 'y': 2.0, 'z': 1.0}})
                broker.publish('uwb/tag/7/status', msg(0))
                wait_for(lambda: len(svc.core.results) == 1, what='primer fix')
                broker.drop_all()
                wait_for(lambda: sum(1 for e in svc.conn_events
                                     if e['state'] == 'CONNECTED') >= 2,
                         timeout=5.0, what='reconexion')
                broker.publish('uwb/tag/7/status', msg(1))
                wait_for(lambda: len(svc.core.results) == 2,
                         what='fix tras reconexion')
                states = [e['state'] for e in svc.conn_events]
                self.assertIn('DISCONNECTED', states)
                self.assertIn('RECONNECTING', states)
            finally:
                svc.stop()
        finally:
            broker.close()


if __name__ == '__main__':
    unittest.main()
