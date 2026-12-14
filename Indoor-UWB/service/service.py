#!/usr/bin/env python3
"""Servicio en vivo lazarillo (brecha 2 de docs/PRODUCTO_ESTADO.md).

La MISMA tuberia validada del replay offline (product/lazarillo.py, clase
Product, SIN modificarla) alimentada en vivo por adaptadores MQTT y UDP a
traves de UN UNICO transporte interno:

    adaptadores (MQTT sim/tcp loopback, UDP loopback)
        -> SingleTransport (cola acotada, 1 esquema de item, 1 orden)
        -> ServiceCore (sincrono, sin hilos ni reloj propio)
        -> Product.step / Consumer.ingest_udp  (logica ya validada)

Propiedades:
- PARIDAD replay<->vivo: el registro de sesion (JSONL) captura cada item con
  su received_s en el orden procesado; replay_session lo vuelve a ejecutar
  sobre un Product nuevo y produce resultados/eventos identicos. Las lineas
  kind="mqtt" del registro son, ademas, entrada valida de
  product/lazarillo.py -> paridad con la entrada offline byte a byte.
- DOS RELOJES: received_s (monotono en vivo / replay) ordena; wall_s (epoch,
  estampado al encolar) es el unico que usan eldercare (dia/noche) y alertas.
  Ambos se registran y replay_session los reproduce; si un registro viejo no
  trae wall_s se avisa y se usa received_s como fallback documentado.
- TIMERS sin mensajes nuevos: el nucleo recibe ticks aunque no llegue nada y
  emite TAG_NO_DATA / TAG_DATA_RESUMED (por tag+boot) y CSI_ADVISORY_EXPIRED
  (por nodo, misma ventana de frescura que el consumer). NO toca ElderMonitor:
  la quietud/inmovilidad solo avanza con muestras reales, como en el replay;
  TAG_NO_DATA es un aviso de DATOS/dispositivo, nunca de persona.
- CSI REAL: el firmware emite edge-vitals de 32B por UDP. handle_udp ->
  Product.ingest_udp guarda la observacion y actualiza el hint de estancia
  vacia de los ElderMonitor de esa zona. La ruta MQTT
  lazarillo/csi/+/activity es LEGACY/TEST-ONLY (sin productor de firmware).
- RECHAZO fail-closed por mensaje: un mensaje malo se rechaza y se cuenta, el
  servicio sigue (el replay offline aborta: diferencia deliberada documentada).
- BACKPRESSURE: cola llena -> drop_oldest + contador + evento. Nunca silencioso.
- REBOOT/SEQ/FRESHNESS por tag: heredados del consumer/Product validados
  (seq estricto por (tag,boot), boot retirado rechazado, fix_age_ms acotado).

LIMITES (etiquetados): solo loopback / broker simulado; QoS0; auth/TLS MQTT
y auth HMAC de nodos CSI son OPT-IN tras configuracion segura (mqtt.auth/
mqtt.tls, udp.auth; secretos fuera del repo via security/secretos.py) y sin
configurar el comportamiento es el historico de simulacion; frame_id lo afirma la configuracion, no el dispositivo; el
SimBroker en proceso no propaga el bit retained a suscriptores (el cliente
TCP si); sin publicacion ni egreso; NINGUNA alerta llega a personas: los
eventos quedan en un flujo JSONL local. SIMULADO en loopback, NO PROBADO en
hardware. CSI nunca suprime alarmas (ni aqui ni en la tuberia).
"""
import argparse
import base64
import json
import math
import queue
import re
import socket
import sys
import threading
import time
import warnings
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / 'product', ROOT / 'mqtt', ROOT / 'modules' / 'fusion',
           ROOT / 'modules', ROOT / 'eldercare', ROOT / 'security'):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# IDs de esquema y etiquetas de evidencia: unica fuente de verdad en contracts/.
_CONTRACTS = Path(__file__).resolve().parents[2] / 'contracts'
if str(_CONTRACTS) not in sys.path:
    sys.path.insert(0, str(_CONTRACTS))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from lazarillo import Product            # tuberia offline validada (intacta)
from sim_broker import SimBroker         # broker MQTT simulado en proceso
from lazarillo_topics import FW_STATUS_FILTER, topic_match
from espectre.espectre_motion import EspectreMotion, PREFIX as ESPECTRE_PREFIX
from auth import require_loopback        # guarda compartida (Indoor-UWB/security)
from secretos import load_secret         # secretos fuera del repo (env LAZARILLO_* o 0600)
from identifiers import SCHEMA_SERVICE, EVIDENCE_SIMULATED_SERVICE

# LEGACY/TEST-ONLY: no firmware publishes this topic (the ESP32 node emits
# 32-byte edge-vitals over UDP; Product.ingest_udp is the real path). Kept for
# backwards-compatible replay/tests, never presented as the primary CSI path.
CSI_ACTIVITY_FILTER = 'lazarillo/csi/+/activity'
_PRIMARY_MQTT_FILTERS = (FW_STATUS_FILTER, CSI_ACTIVITY_FILTER)
# Aliases conservados por compatibilidad con tests y llamadores externos.
SERVICE_SCHEMA = SCHEMA_SERVICE
EVIDENCE = EVIDENCE_SIMULATED_SERVICE


def _positive(v, name):
    if not (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and v > 0):
        raise ValueError('%s debe ser positivo y finito' % name)
    return v


_NAME_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')


def _validate_mqtt_security(m, mode):
    """mqtt.auth / mqtt.tls (opt-in, fail-closed).

    - En modo sim no se aceptan: darian una falsa sensacion de seguridad
      sobre un broker en proceso sin red.
    - La contrasena NUNCA va en la config: auth.secret es el NOMBRE del
      secreto (env LAZARILLO_* o fichero 0600 fuera del repo, secretos.py).
      Una clave 'password' en la config se rechaza explicitamente.
    - Auth sin TLS solo con allow_plaintext_loopback=true explicito (la
      credencial viajaria en claro, aunque sea loopback); por defecto, error.
    - TLS exige ca_file; no hay opcion de no verificar el certificado.
    """
    auth = m.get('auth')
    tls = m.get('tls')
    if mode != 'tcp':
        if auth or tls:
            raise ValueError('mqtt.auth/mqtt.tls solo en modo tcp (en sim no hay red que proteger)')
        return
    if tls is not None:
        if not isinstance(tls, dict) or set(tls) - {'ca_file', 'server_hostname'}:
            raise ValueError('mqtt.tls: claves admitidas ca_file, server_hostname')
        if not (isinstance(tls.get('ca_file'), str) and tls['ca_file']):
            raise ValueError('mqtt.tls.ca_file requerido (sin CA no hay TLS verificado)')
        if 'server_hostname' in tls and not (isinstance(tls['server_hostname'], str)
                                             and tls['server_hostname']):
            raise ValueError('mqtt.tls.server_hostname invalido')
    if auth is not None:
        if not isinstance(auth, dict):
            raise ValueError('mqtt.auth debe ser objeto')
        if 'password' in auth:
            raise ValueError('mqtt.auth.password prohibida: usa auth.secret (nombre, fuera del repo)')
        if set(auth) - {'username', 'secret', 'secrets_dir',
                        'allow_plaintext_loopback'}:
            raise ValueError('mqtt.auth: claves admitidas username, secret, '
                             'secrets_dir, allow_plaintext_loopback')
        if not _NAME_RE.match(str(auth.get('username') or '')):
            raise ValueError('mqtt.auth.username invalido')
        if not _NAME_RE.match(str(auth.get('secret') or '')):
            raise ValueError('mqtt.auth.secret (nombre del secreto) requerido')
        if not tls and auth.get('allow_plaintext_loopback') is not True:
            raise ValueError('mqtt.auth sin mqtt.tls exige '
                             'allow_plaintext_loopback=true explicito')


def _validate_udp_auth(u):
    """udp.auth (opt-in): HMAC por nodo CSI. required debe ser true y cada
    nodo nombra su secreto; con auth activa la trama legacy sin firmar se
    rechaza aunque la IP este en la allowlist (Consumer.ingest_udp)."""
    auth = u.get('auth')
    if auth is None:
        return
    if not isinstance(auth, dict) or set(auth) - {'required', 'node_secrets',
                                                  'secrets_dir'}:
        raise ValueError('udp.auth: claves admitidas required, node_secrets, secrets_dir')
    if auth.get('required') is not True:
        raise ValueError('udp.auth.required debe ser true (o quita udp.auth)')
    ns = auth.get('node_secrets')
    if not isinstance(ns, dict) or not ns:
        raise ValueError('udp.auth.node_secrets no vacio requerido')
    for node, secret in ns.items():
        if not str(node).isdigit():
            raise ValueError('udp.auth.node_secrets: nodo %r no numerico' % (node,))
        if not _NAME_RE.match(str(secret or '')):
            raise ValueError('udp.auth.node_secrets[%s]: nombre de secreto invalido' % node)


def _load_mqtt_credentials(m):
    """(username, password, tls_ca_file, tls_server_hostname) o Nones."""
    auth, tls = m.get('auth'), m.get('tls')
    username = password = None
    if auth:
        username = auth['username']
        password = load_secret(auth['secret'], auth.get('secrets_dir'))
    return (username, password,
            (tls or {}).get('ca_file'), (tls or {}).get('server_hostname'))


def _load_csi_node_keys(u):
    """{node_id_str: clave} desde secretos fuera del repo, o None (legacy)."""
    auth = u.get('auth')
    if not auth:
        return None
    return {str(node): load_secret(secret, auth.get('secrets_dir'))
            for node, secret in auth['node_secrets'].items()}


def validate_service_config(cfg):
    """Contrato lazarillo/service/1. Devuelve config normalizada con defaults."""
    if not isinstance(cfg, dict) or cfg.get('schema') != SERVICE_SCHEMA:
        raise ValueError('schema %s requerido' % SERVICE_SCHEMA)
    m = dict(cfg.get('mqtt') or {'mode': 'sim'})
    mode = m.get('mode', 'sim')
    if mode not in ('sim', 'tcp'):
        raise ValueError('mqtt.mode debe ser sim o tcp')
    if mode == 'tcp':
        require_loopback(m.get('host', '127.0.0.1'))
        if not (isinstance(m.get('port'), int) and 1 <= m['port'] <= 65535):
            raise ValueError('mqtt.port invalido')
        r = dict(m.get('reconnect') or {})
        _positive(r.get('initial_s', 0.2), 'reconnect.initial_s')
        _positive(r.get('max_s', 5.0), 'reconnect.max_s')
        if r.get('max_s', 5.0) < r.get('initial_s', 0.2):
            raise ValueError('reconnect.max_s >= initial_s')
        _positive(m.get('keepalive_s', 30), 'keepalive_s')
        m['reconnect'] = r
    _validate_mqtt_security(m, mode)
    u = dict(cfg.get('udp') or {})
    if u.get('enabled'):
        require_loopback(u.get('bind', '127.0.0.1'))
        if not (isinstance(u.get('port'), int) and 1 <= u['port'] <= 65535):
            raise ValueError('udp.port invalido')
    _validate_udp_auth(u)
    t = dict(cfg.get('transport') or {})
    cap = t.get('capacity', 1024)
    if not (isinstance(cap, int) and cap > 0):
        raise ValueError('transport.capacity entero positivo')
    if t.get('drop_policy', 'oldest') != 'oldest':
        raise ValueError('unica politica soportada: drop oldest')
    ti = dict(cfg.get('timers') or {})
    if not (isinstance(ti.get('tick_ms', 100), int) and ti.get('tick_ms', 100) > 0):
        raise ValueError('timers.tick_ms entero positivo')
    _positive(ti.get('no_data_s', 900), 'timers.no_data_s')
    cem = ti.get('csi_expiry_ms')
    if cem is not None and not (isinstance(cem, int) and cem > 0):
        raise ValueError('timers.csi_expiry_ms entero positivo o null (= csi_max_age_ms)')
    h = dict(cfg.get('history') or {})
    for k in ('max_results', 'max_events'):
        v = h.get(k, 10000)
        if not (isinstance(v, int) and v > 0):
            raise ValueError('history.%s entero positivo' % k)
        h[k] = v
    return {'mqtt': m, 'udp': u, 'transport': t, 'timers': ti, 'history': h}


class ServiceCore:
    """Nucleo sincrono y deterministico: sin hilos, sin reloj propio. El
    llamador (runtime en vivo o replay) da `now` monotonico en segundos.
    results guarda los dicts EXACTOS de Product.step (flujo de paridad con el
    replay offline); events guarda rechazos, timers y salud del servicio."""

    def __init__(self, product, timers, history=None, csi_node_keys=None):
        self.p = product
        self.csi_node_keys = csi_node_keys  # None = legacy/sim sin firmar
        self.no_data_s = timers.get('no_data_s', 900)
        # CSI (~1 Hz) has its own freshness window; UWB keeps max_age_ms.
        self.csi_expiry_ms = timers.get('csi_expiry_ms')
        if not self.csi_expiry_ms:
            consumer = getattr(product, 'consumer', None)
            if consumer is not None and hasattr(consumer, 'csi_max_age_ms'):
                self.csi_expiry_ms = consumer.csi_max_age_ms
            else:
                self.csi_expiry_ms = product.cfg.get('csi_max_age_ms', 2000)
        h = history or {}
        # Historial ACOTADO (ring buffer): memoria constante en sesiones
        # largas. Los totales siempre cuentan todo; el buffer guarda los
        # ultimos N. La paridad replay<->vivo se mantiene: ambos acotan igual.
        self.results = deque(maxlen=h.get('max_results', 10000))
        self.events = deque(maxlen=h.get('max_events', 10000))
        self.results_total = 0
        self.events_total = 0
        self.last_fix = {}      # (tag_id, boot_id) -> received_s ultimo fix aceptado
        self.no_data = set()    # claves (tag,boot) actualmente sin datos
        self.csi_expired = set()
        self.accepted = 0
        self.rejected = 0
        self._seen_dropped = 0

    def _event(self, t, type_, wall=None, **kw):
        ev = {'kind': 'service' if type_.startswith(('REJECTED', 'BACKPRESSURE')) else 'timer',
              't': t, 'type': type_, 'evidence': EVIDENCE}
        ev.update(kw)
        self.events_total += 1
        self.events.append(ev)
        if type_ in ('TAG_NO_DATA','TAG_DATA_RESUMED'):
            self.p.data_event(kw['tag_id'],'no_datos' if type_=='TAG_NO_DATA' else 'datos_ok',
                              t,wall_t=wall if wall is not None else t)

    def handle_mqtt(self, envelope, now):
        """Un sobre normalizado {received_s,wall_s,frame_id,topic,payload,retained}."""
        topic = envelope.get('topic')
        if isinstance(topic, str) and (topic == ESPECTRE_PREFIX or
                                      topic.startswith(ESPECTRE_PREFIX + '/')):
            # El núcleo del servicio no comparte el ingress ESPectre del replay offline.
            return None
        try:
            r = self.p.step(envelope)
        except (ValueError, KeyError, TypeError) as e:
            self.rejected += 1
            self._event(now, 'REJECTED_MQTT', reason=str(e),
                        topic=envelope.get('topic'))
            return None
        except Exception as e:  # solver/IPC o cualquier fallo interno: no matar el bucle
            self.rejected += 1
            self._event(now, 'REJECTED_MQTT',
                        reason='internal %s: %s' % (type(e).__name__, e),
                        topic=envelope.get('topic'), internal_error=True)
            return None
        self.accepted += 1
        wall = envelope.get('wall_s', now)
        pos = (r or {}).get('position')
        if pos:
            key = (pos['tag_id'], pos['boot_id'])
            # Reboot: el boot nuevo SUPERSIDE al viejo. Sin esto, el last_fix
            # del boot viejo seguiria generando TAG_NO_DATA aunque el tag
            # viviera en el boot nuevo.
            for old in [k for k in self.last_fix if k[0] == key[0] and k != key]:
                del self.last_fix[old]
                was_silent = old in self.no_data
                self.no_data.discard(old)
                self._event(now, 'TAG_BOOT_SUPERSEDED', wall=wall, tag_id=key[0],
                            old_boot_id=old[1], new_boot_id=key[1],
                            old_boot_was_no_data=was_silent,
                            note='el boot viejo deja de vigilarse; vive el nuevo')
            prev = self.last_fix.get(key)
            self.last_fix[key] = now
            if key in self.no_data:
                self.no_data.discard(key)
                self._event(now, 'TAG_DATA_RESUMED', wall=wall, tag_id=key[0], boot_id=key[1],
                            silent_s=round(now - prev, 3) if prev is not None else None)
        self.results_total += 1
        self.results.append(r)
        return r

    def handle_udp(self, packet, source_ip, now, wall_s=None):
        """Paquete CSI edge de 32B: MISMA logica validada (Consumer.ingest_udp)
        sobre la MISMA instancia de consumer que usa Product, y ademas guarda
        la observacion y actualiza el hint CSI de la zona del elder."""
        try:
            obs = self.p.ingest_udp(packet, source_ip, now,
                                    node_keys=self.csi_node_keys)
        except (ValueError, KeyError, TypeError) as e:
            self.rejected += 1
            self._event(now, 'REJECTED_UDP', reason=str(e), source_ip=source_ip)
            return False
        except Exception as e:  # nunca matar el bucle por un paquete
            self.rejected += 1
            self._event(now, 'REJECTED_UDP',
                        reason='internal %s: %s' % (type(e).__name__, e),
                        source_ip=source_ip, internal_error=True)
            return False
        self.accepted += 1
        self._event(now, 'UDP_OBSERVATION', wall=wall_s, node_id=obs['node_id'],
                    zone=obs['room_id'], source_ip=source_ip,
                    presence=obs['presence'],
                    csi_room_empty=not obs['presence'],
                    note='hint CSI solo prioriza; nunca suprime alarmas')
        return True

    def on_tick(self, now, wall_now=None):
        """Timers que corren AUNQUE no lleguen mensajes. Solo salud de datos;
        nunca fabrica evidencia de persona ni toca la dinamica de ElderMonitor.
        `wall_now` (epoch) alimenta alertas; si falta se usa `now` (tests)."""
        wall = now if wall_now is None else wall_now
        for key in sorted(self.last_fix):
            silent = now - self.last_fix[key]
            if silent > self.no_data_s and key not in self.no_data:
                self.no_data.add(key)
                self._event(now, 'TAG_NO_DATA', wall=wall, tag_id=key[0], boot_id=key[1],
                            silent_s=round(silent, 3),
                            note='aviso de datos/dispositivo, NUNCA de persona; no suprime nada')
        self.p.tick(wall)
        csi = self.p.consumer.csi
        for node in sorted(csi):
            age_ms = now * 1000 - csi[node][0]
            if age_ms > self.csi_expiry_ms:
                if node not in self.csi_expired:
                    self.csi_expired.add(node)
                    self._event(now, 'CSI_ADVISORY_EXPIRED', node_id=node,
                                age_ms=int(age_ms),
                                note='aviso CSI caducado por edad de recepcion; solo prioriza, nunca suprime')
            else:
                self.csi_expired.discard(node)

    def sync_drops(self, dropped_total, now):
        if dropped_total > self._seen_dropped:
            self._seen_dropped = dropped_total
            self._event(now, 'BACKPRESSURE_DROP', dropped_total=dropped_total,
                        policy='drop_oldest',
                        note='cola llena: se descarta el item mas viejo; contado, nunca silencioso')

    def health(self):
        return {'schema': SERVICE_SCHEMA, 'evidence': EVIDENCE,
                'accepted': self.accepted, 'rejected': self.rejected,
                'dropped': self._seen_dropped,
                'results_total': self.results_total,
                'events_total': self.events_total,
                'results_buffered': len(self.results),
                'events_buffered': len(self.events),
                'tags_known': sorted([list(k) for k in self.last_fix]),
                'tags_no_data': sorted([list(k) for k in self.no_data]),
                'csi_expired': sorted(self.csi_expired),
                'external_notifications': 'NONE',
                'alarm_control': 'NONE'}


class SingleTransport:
    """UN unico transporte interno: una cola acotada, un unico esquema de item
    (received_s, wall_s, kind, datos...), un unico orden. Los adaptadores
    estampan received_s (monotono) y wall_s (epoch) bajo candado."""

    def __init__(self, capacity, clock, wall_clock=None):
        if not (isinstance(capacity, int) and capacity > 0):
            raise ValueError('capacity entero positivo')
        self.q = queue.Queue(maxsize=capacity)
        self.clock = clock
        self.wall_clock = wall_clock or time.time
        self.lock = threading.Lock()
        self.dropped = 0

    def put(self, item):
        with self.lock:
            t = self.clock()
            wall = self.wall_clock()
            while self.q.full():
                try:
                    self.q.get_nowait()
                    self.dropped += 1
                except queue.Empty:
                    break
            self.q.put_nowait((t, wall) + tuple(item))
            return t


def _jsonl_write(fh, obj):
    fh.write(json.dumps(obj, allow_nan=False) + '\n')
    fh.flush()


class LiveService:
    """Runtime en vivo: adaptadores en hilos -> SingleTransport -> bucle del
    nucleo. Registra la sesion (JSONL) para replay/paridad. Solo loopback/sim."""

    def __init__(self, product, service_cfg, record_path=None, clock=None,
                 wall_clock=None, udp_socket_factory=None):
        # udp_socket_factory: transporte UDP inyectable para tests (fake en
        # proceso, sin socket: el loopback UDP esta bloqueado en la VM del
        # banco local). None = socket real, comportamiento de produccion.
        # El fake no prueba la red real; eso sigue sin evidencia local.
        self._udp_socket_factory = udp_socket_factory
        self.cfg = validate_service_config(service_cfg)
        self.p = product
        self.clock = clock or time.monotonic
        self.wall_clock = wall_clock or time.time
        self.core = ServiceCore(product, self.cfg['timers'], self.cfg['history'],
                                csi_node_keys=_load_csi_node_keys(self.cfg['udp']))
        self.transport = SingleTransport(self.cfg['transport'].get('capacity', 1024),
                                         self.clock, self.wall_clock)
        self.record_path = record_path
        self._record = None
        self._stop = threading.Event()
        self._threads = []
        self.broker = None        # SimBroker cuando mqtt.mode == sim
        self.mqtt_client = None   # MqttClient cuando mqtt.mode == tcp
        # Aislamiento: no usa la cola/drop budget de UWB, replay, alertas ni persistencia.
        self._espectre_lock = threading.Lock()
        self._espectre_client = None
        self._espectre_running = False
        self._espectre_devices = dict(product.cfg.get('espectre_devices', {}))
        self._espectre = self._new_espectre_session()
        self.state_lock=threading.RLock()
        self.conn_events = deque(maxlen=1000)     # CONNECTED/DISCONNECTED/RECONNECTING (fuera del registro)

    # -- adaptadores ------------------------------------------------------
    def _start_mqtt(self):
        m = self.cfg['mqtt']
        if m.get('mode', 'sim') == 'sim':
            self.broker = SimBroker()
            client = self.broker.connect('lazarillo-service')
            # SimBroker no propaga el bit retained al suscriptor (limitacion
            # etiquetada); retained se detecta en el cliente TCP.
            for filt in _PRIMARY_MQTT_FILTERS:
                client.subscribe(filt, lambda t, p: self._on_primary_mqtt(t, p, False))
        else:
            import mqtt_client as mc

            rc = m.get('reconnect') or {}
            username, password, ca_file, server_hostname = \
                _load_mqtt_credentials(m)
            self.mqtt_client = mc.MqttClient(
                m.get('host', '127.0.0.1'), m['port'], 'lazarillo-service',
                _PRIMARY_MQTT_FILTERS, self._on_primary_mqtt,
                on_state=lambda s, d: self.conn_events.append(
                    {'state': s, 'detail': d, 't': self.clock()}),
                keepalive_s=m.get('keepalive_s', 30),
                backoff_initial_s=rc.get('initial_s', 0.2),
                backoff_max_s=rc.get('max_s', 5.0),
                username=username, password=password,
                tls_ca_file=ca_file, tls_server_hostname=server_hostname)
            self.mqtt_client.start()

    def _on_primary_mqtt(self, topic, payload, retained):
        # No delegar el filtro al broker: una entrega fuera de suscripción
        # no debe llegar a la cola, a los registros ni al producto principal.
        if isinstance(topic, str) and any(topic_match(f, topic) for f in _PRIMARY_MQTT_FILTERS):
            self.transport.put(('mqtt', topic, payload, bool(retained)))

    def _new_espectre_session(self):
        return EspectreMotion(self._espectre_devices,
                              [z['id'] for z in self.p.cfg['plan']['zones']])

    def _start_espectre(self):
        m = self.cfg['mqtt']
        if not self._espectre_devices or m.get('mode', 'sim') != 'tcp':
            return
        import mqtt_client as mc

        username, password, ca_file, server_hostname = _load_mqtt_credentials(m)
        rc = m.get('reconnect') or {}
        filters = [f'{ESPECTRE_PREFIX}/{device}/{kind}'
                   for device in self._espectre_devices for kind in ('health', 'motion')]
        self._espectre_client = mc.MqttClient(
            m.get('host', '127.0.0.1'), m['port'], 'lazarillo-espectre', filters,
            self._on_espectre_message, on_state=self._on_espectre_state,
            keepalive_s=m.get('keepalive_s', 30),
            backoff_initial_s=rc.get('initial_s', 0.2),
            backoff_max_s=rc.get('max_s', 5.0),
            username=username, password=password,
            tls_ca_file=ca_file, tls_server_hostname=server_hostname)
        with self._espectre_lock:
            self._espectre_running = True
        self._espectre_client.start()

    def _close_espectre(self):
        with self._espectre_lock:
            self._espectre_running = False
            self._espectre.invalidate_transport()
            client, self._espectre_client = self._espectre_client, None
        if client is not None:
            try:
                client.close()
            except Exception as e:
                self._espectre_diagnostic('ESPECTRE_CLEANUP_FAILED', e)

    def _espectre_diagnostic(self, state, exc):
        # Solo tipo; un mensaje de excepción puede contener datos privados.
        self.conn_events.append({'state': state, 'detail': {'error_type': type(exc).__name__},
                                 't': self.clock()})

    def _on_espectre_state(self, state, _detail):
        if state == 'DISCONNECTED':
            with self._espectre_lock:
                # La sesión limpia del nuevo enlace no prueba reinicio de placa.
                self._espectre.invalidate_transport()

    def _on_espectre_message(self, topic, payload, retained):
        with self._espectre_lock:
            if self._stop.is_set() or not self._espectre_running:
                return
            try:
                self._espectre.ingest(topic, payload, retained, int(self.clock() * 1000))
            except (ValueError, TypeError, RecursionError):
                # El movimiento auxiliar mal formado no altera el servicio principal.
                return

    def espectre_advisory(self):
        """Consulta local, sin HTTP, ocupación ni inferencia de salud/alerta."""
        with self._espectre_lock:
            if self._stop.is_set():
                return {}
            return self._espectre.advisory(int(self.clock() * 1000))

    def _udp_loop(self, bind, port):
        if self._udp_socket_factory is not None:
            s = self._udp_socket_factory()
        else:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((bind, port))
        s.settimeout(0.1)
        try:
            while not self._stop.is_set():
                try:
                    packet, src = s.recvfrom(65535)
                except socket.timeout:
                    continue
                except OSError:
                    break
                self.transport.put(('udp', packet, src[0]))
        finally:
            s.close()

    # -- bucle principal --------------------------------------------------
    def start(self):
        if self.record_path:
            self._record = open(self.record_path, 'w')
        self._start_mqtt()
        try:
            self._start_espectre()
        except Exception as e:
            # El sensor es opcional: conservar UWB y arrancar UDP/núcleo.
            self._close_espectre()
            self._espectre_diagnostic('ESPECTRE_START_FAILED', e)
        u = self.cfg['udp']
        if u.get('enabled'):
            th = threading.Thread(target=self._udp_loop, daemon=True,
                                  args=(u.get('bind', '127.0.0.1'), u['port']),
                                  name='lazarillo-udp')
            th.start()
            self._threads.append(th)
        loop = threading.Thread(target=self._loop, daemon=True,
                                name='lazarillo-core')
        loop.start()
        self._threads.append(loop)

    def stop(self, timeout=5):
        self._stop.set()
        self._close_espectre()
        if self.mqtt_client is not None:
            self.mqtt_client.close()
        for th in self._threads:
            th.join(timeout=timeout)

    def _rec(self, obj):
        if self._record is not None:
            _jsonl_write(self._record, obj)

    def _loop(self):
        tick_s = self.cfg['timers'].get('tick_ms', 100) / 1000.0
        while not self._stop.is_set():
            try:
                entry = self.transport.q.get(timeout=tick_s)
            except queue.Empty:
                self._do_tick()
                continue
            self._do_entry(entry)
        while True:  # drenar lo pendiente al parar, en orden
            try:
                entry = self.transport.q.get_nowait()
            except queue.Empty:
                break
            self._do_entry(entry)
        self._do_tick()
        if self._record is not None:
            self._rec({'kind': 'end', 'received_s': self.clock(),
                       'wall_s': self.wall_clock()})
            self._record.close()
            self._record = None

    def _tick_safe(self, t, wall):
        """Un fallo del tick (p.ej. salto de reloj de pared) no mata el bucle."""
        try:
            self.core.on_tick(t, wall)
        except Exception as e:
            self.core.rejected += 1
            self.core._event(t, 'REJECTED_TICK',
                             reason='internal %s: %s' % (type(e).__name__, e),
                             internal_error=True)

    def _do_entry(self, entry):
        with self.state_lock:self._do_entry_locked(entry)

    def _do_entry_locked(self, entry):
        t, wall = entry[0], entry[1]
        if entry[2] == 'mqtt':
            _t, _w, _k, topic, payload, retained = entry
            if not isinstance(topic, str) or not any(topic_match(f, topic) for f in _PRIMARY_MQTT_FILTERS):
                return
            if isinstance(payload, bytes):
                try:
                    payload = payload.decode('utf-8')
                except UnicodeDecodeError:
                    self._rec({'kind': 'mqtt', 'received_s': t, 'wall_s': wall,
                               'frame_id': self.p.cfg['frame_id'], 'topic': topic,
                               'payload_b64': base64.b64encode(payload).decode('ascii'),
                               'retained': bool(retained)})
                    self.core.handle_mqtt(
                        {'received_s': t, 'wall_s': wall,
                         'frame_id': self.p.cfg['frame_id'],
                         'topic': topic, 'payload': payload, 'retained': bool(retained)}, t)
                    self._tick_safe(t, wall)
                    self._rec({'kind':'tick','received_s':t,'wall_s':wall})
                    self.core.sync_drops(self.transport.dropped, t)
                    return
            self._rec({'kind': 'mqtt', 'received_s': t, 'wall_s': wall,
                       'frame_id': self.p.cfg['frame_id'], 'topic': topic,
                       'payload': payload, 'retained': bool(retained)})
            self.core.handle_mqtt(
                {'received_s': t, 'wall_s': wall,
                 'frame_id': self.p.cfg['frame_id'],
                 'topic': topic, 'payload': payload, 'retained': bool(retained)}, t)
        else:
            _t, _w, _k, packet, source_ip = entry
            self._rec({'kind': 'udp', 'received_s': t, 'wall_s': wall,
                       'source_ip': source_ip,
                       'packet_b64': base64.b64encode(packet).decode('ascii')})
            self.core.handle_udp(packet, source_ip, t, wall_s=wall)
        self._tick_safe(t, wall)
        self._rec({'kind':'tick','received_s':t,'wall_s':wall})
        self.core.sync_drops(self.transport.dropped, t)

    def _do_tick(self):
        # Serialize timestamp production with enqueue; never tick past queued input.
        with self.transport.lock:
            if not self.transport.q.empty():return
            with self.state_lock:self._do_tick_locked()

    def _do_tick_locked(self):
        now = self.clock()
        wall = self.wall_clock()
        self._rec({'kind': 'tick', 'received_s': now, 'wall_s': wall})
        self._tick_safe(now, wall)
        self.core.sync_drops(self.transport.dropped, now)


def replay_session(product, service_cfg, session_path):
    """Reejecuta una sesion registrada sobre un Product NUEVO con el mismo
    nucleo. Mismo orden y mismos tiempos (received_s + wall_s) -> mismos
    resultados y eventos. Registros antiguos sin wall_s: aviso y fallback a
    received_s (documentado, no paridad de hora del dia)."""
    cfg = validate_service_config(service_cfg)
    core = ServiceCore(product, cfg['timers'], cfg['history'],
                       csi_node_keys=_load_csi_node_keys(cfg['udp']))
    warned = False
    with open(session_path) as f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            r = json.loads(raw)
            k = r.get('kind')
            t = r['received_s']
            wall = r.get('wall_s')
            if wall is None:
                wall = t
                if not warned:
                    warnings.warn('sesion sin wall_s: se usa received_s para '
                                  'eldercare/alertas (fallback documentado)',
                                  RuntimeWarning, stacklevel=2)
                    warned = True
            if k == 'mqtt':
                payload = r['payload'] if 'payload' in r \
                    else base64.b64decode(r['payload_b64'])
                envelope = {'received_s': t, 'frame_id': r['frame_id'],
                            'topic': r['topic'], 'payload': payload,
                            'retained': r.get('retained', False)}
                if 'wall_s' in r:
                    envelope['wall_s'] = wall
                core.handle_mqtt(envelope, t)
            elif k == 'udp':
                core.handle_udp(base64.b64decode(r['packet_b64']),
                                r['source_ip'], t, wall_s=wall)
            elif k == 'tick':
                core.on_tick(t, wall)
            elif k == 'ack':
                product.alerts.ack(r['alerta_id'],wall,r['principal'])
            elif k == 'end':
                break
            else:
                raise ValueError('linea de sesion desconocida: %r' % (k,))
    return core


def extract_offline_input(session_path, out_path):
    """Extrae las lineas mqtt como fichero de entrada para
    product/lazarillo.py (paridad offline). Solo tienen sentido sesiones sin
    rechazos: lazarillo.py aborta en el primero (fail-fast documentado)."""
    n = 0
    with open(session_path) as f, open(out_path, 'w') as out:
        for raw in f:
            r = json.loads(raw)
            if r.get('kind') != 'mqtt' or 'payload' not in r:
                continue
            line = {'received_s': r['received_s'],
                    'frame_id': r['frame_id'],
                    'topic': r['topic'],
                    'payload': r['payload'],
                    'retained': r.get('retained', False)}
            if 'wall_s' in r:
                line['wall_s'] = r['wall_s']
            out.write(json.dumps(line, allow_nan=False) + '\n')
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description='Servicio en vivo lazarillo (loopback/sim)')
    ap.add_argument('--product-config', required=True)
    ap.add_argument('--service-config', required=True)
    ap.add_argument('--record', help='ruta del registro de sesion JSONL')
    ap.add_argument('--replay', help='reejecuta un registro de sesion y termina')
    ap.add_argument('--duration-s', type=float, help='parada automatica en modo vivo')
    ap.add_argument('--results', default='-', help="'-' = stdout")
    ap.add_argument('--events', default='', help="'-' = stdout; por defecto stderr")
    a = ap.parse_args()
    ppath = Path(a.product_config)
    product = Product(json.loads(ppath.read_text()), ppath.parent)
    scfg = json.loads(Path(a.service_config).read_text())

    results_fh = sys.stdout if a.results == '-' else open(a.results, 'w')
    events_fh = (sys.stderr if a.events == '' else
                 sys.stdout if a.events == '-' else open(a.events, 'w'))

    if a.replay:
        core = replay_session(product, scfg, a.replay)
    else:
        svc = LiveService(product, scfg, record_path=a.record)
        svc.start()
        try:
            if a.duration_s:
                time.sleep(a.duration_s)
            else:
                while True:
                    time.sleep(3600)
        except KeyboardInterrupt:
            pass
        finally:
            svc.stop()
        core = svc.core
    for r in core.results:
        _jsonl_write(results_fh, r)
    for e in core.events:
        _jsonl_write(events_fh, e)
    _jsonl_write(sys.stderr, {'health': core.health()})
    return 0


if __name__ == '__main__':
    sys.exit(main())
