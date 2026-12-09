#!/usr/bin/env python3
"""Cliente MQTT 3.1.1 minimo para el servicio en vivo (brecha 2).

Alcance HONESTO (todo lo demas queda fuera y se etiqueta):
- Solo QoS0, solo loopback (127.0.0.1 / ::1 / localhost), sin auth ni TLS:
  la identidad/ACL/TLS del broker es la brecha 3 (security), no esta capa.
- Solo ingreso: SUBSCRIBE de uwb/tag/+/status y (LEGACY/TEST-ONLY, sin
  productor de firmware) lazarillo/csi/+/activity y PUBLISH entrantes. NO
  publica nada de negocio: solo CONNECT/SUBSCRIBE/PINGREQ/DISCONNECT.
- Reconexion automatica con backoff exponencial acotado y resuscripcion.
- QoS>0 entrante se consume pero NO se asiente (PUBACK): contrato QoS0.
- SIMULADO: probado contra un broker de prueba en loopback, nunca contra el
  broker de Nico ni contra hardware. No hay nada medido en placa aqui.
"""
import socket
import struct
import sys
import threading
import time
from pathlib import Path

# Guarda loopback compartida con todo el repo (Indoor-UWB/security).
_SEC = Path(__file__).resolve().parents[1] / 'security'
if str(_SEC) not in sys.path:
    sys.path.insert(0, str(_SEC))
from auth import require_loopback  # noqa: E402


class MqttError(Exception):
    pass


def _enc_utf(s):
    b = s.encode('utf-8')
    return struct.pack('!H', len(b)) + b


def _enc_remaining(n):
    out = b''
    while True:
        d = n % 128
        n //= 128
        if n:
            d |= 0x80
        out += bytes([d])
        if not n:
            return out


def _read_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise MqttError('conexion cerrada por el broker')
        buf += chunk
    return buf


def _read_packet(sock):
    """Lee un paquete MQTT. Devuelve (tipo, flags, cuerpo). Puede lanzar
    socket.timeout (idle; el llamador decide) o MqttError/OSError (conexion)."""
    b = _read_exact(sock, 1)[0]
    mult = 1
    rem = 0
    while True:
        d = _read_exact(sock, 1)[0]
        rem += (d & 0x7F) * mult
        if not d & 0x80:
            break
        mult *= 128
        if mult > 128 ** 3:
            raise MqttError('remaining length invalido')
    return b >> 4, b & 0x0F, (_read_exact(sock, rem) if rem else b'')


class MqttClient:
    """Cliente de ingreso con reconexion. Un hilo propio; los callbacks se
    llaman desde ese hilo (el transporte del servicio es thread-safe).

    on_message(topic:str, payload:bytes, retained:bool)
    on_state(estado:str, detalle:dict)  # CONNECTED/DISCONNECTED/RECONNECTING
    """

    def __init__(self, host, port, client_id, filters, on_message, on_state=None,
                 keepalive_s=30, backoff_initial_s=0.2, backoff_max_s=5.0,
                 io_timeout_s=0.5):
        require_loopback(host)  # AuthError (ValueError) si no es loopback
        if not (isinstance(port, int) and 1 <= port <= 65535):
            raise ValueError('puerto invalido')
        if not filters:
            raise ValueError('al menos un filtro de suscripcion')
        for v in (keepalive_s, backoff_initial_s, backoff_max_s, io_timeout_s):
            if not (isinstance(v, (int, float)) and v > 0):
                raise ValueError('timeouts/backoff positivos requeridos')
        if backoff_max_s < backoff_initial_s:
            raise ValueError('backoff_max_s >= backoff_initial_s')
        if int(keepalive_s) > 65535:
            raise ValueError('keepalive_s cabe en uint16 MQTT')
        self.host, self.port = host, port
        self.client_id = client_id
        self.filters = list(filters)
        self.on_message = on_message
        self.on_state = on_state or (lambda state, detail: None)
        self.keepalive = int(keepalive_s)
        self.bo0, self.bo_max = float(backoff_initial_s), float(backoff_max_s)
        self.io_timeout = float(io_timeout_s)
        self._stop = threading.Event()
        self._sock = None
        self._pid = 0
        self._thread = None
        self._last_sent = None   # ultimo paquete ENVIADO al broker (keepalive)
        self._last_io = None     # ultima actividad de red (diagnostico)

    # -- ciclo de vida ----------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name='lazarillo-mqtt-client')
        self._thread.start()

    def close(self):
        self._stop.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.sendall(bytes([0xE0, 0x00]))  # DISCONNECT
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=5)

    # -- internos ---------------------------------------------------------
    def _send(self, type_flags, body):
        self._sock.sendall(bytes([type_flags]) + _enc_remaining(len(body)) + body)

    def _run(self):
        backoff = self.bo0
        while not self._stop.is_set():
            try:
                self._connect()
                self.on_state('CONNECTED', {'host': self.host, 'port': self.port})
                backoff = self.bo0
                self._read_loop()
            except socket.timeout as e:
                self.on_state('DISCONNECTED', {'reason': 'timeout: %s' % e})
            except (OSError, MqttError) as e:
                self.on_state('DISCONNECTED', {'reason': str(e)})
            finally:
                if self._sock is not None:
                    try:
                        self._sock.close()
                    except OSError:
                        pass
                    self._sock = None
            if self._stop.is_set():
                break
            self.on_state('RECONNECTING', {'backoff_s': backoff})
            self._stop.wait(backoff)  # espera interrumpible al cerrar
            backoff = min(backoff * 2, self.bo_max)

    def _blocking_packet(self):
        try:
            return _read_packet(self._sock)
        except socket.timeout:
            raise MqttError('timeout esperando respuesta del broker')

    def _connect(self):
        self._sock = socket.create_connection((self.host, self.port), timeout=5)
        self._sock.settimeout(self.io_timeout)
        vh = _enc_utf('MQTT') + bytes([4, 0x02]) + struct.pack('!H', self.keepalive)
        self._send(0x10, vh + _enc_utf(self.client_id))  # CONNECT clean session
        t, _f, body = self._blocking_packet()
        if t != 2 or len(body) != 2:
            raise MqttError('CONNACK esperado')
        if body[1] != 0:
            raise MqttError('broker rechazo la conexion rc=%d' % body[1])
        self._pid = (self._pid + 1) & 0xFFFF or 1
        sub = struct.pack('!H', self._pid)
        for f in self.filters:
            sub += _enc_utf(f) + b'\x00'  # QoS0
        self._send(0x82, sub)  # SUBSCRIBE
        t, _f, body = self._blocking_packet()
        if t != 9 or len(body) < 3 or struct.unpack('!H', body[:2])[0] != self._pid:
            raise MqttError('SUBACK esperado')
        if any(q == 0x80 for q in body[2:]):
            raise MqttError('suscripcion rechazada por el broker')
        now = time.monotonic()
        self._last_sent = now
        self._last_io = now
        self._last_ping = None
        self._ping_outstanding = False

    def _read_loop(self):
        while not self._stop.is_set():
            try:
                t, flags, body = _read_packet(self._sock)
            except socket.timeout:
                self._maybe_ping()
                continue
            self._last_io = time.monotonic()
            if t == 3:  # PUBLISH entrante
                retain = bool(flags & 1)
                qos = (flags >> 1) & 3
                if len(body) < 2:
                    self._maybe_ping()
                    continue
                tl = struct.unpack('!H', body[:2])[0]
                topic = body[2:2 + tl].decode('utf-8', 'replace')
                idx = 2 + tl + (2 if qos else 0)  # packet id si QoS>0 (no se asiente)
                self.on_message(topic, body[idx:], retain)
            elif t == 13:  # PINGRESP
                self._ping_outstanding = False
            # demas tipos (PUBACK y similares) no aplican a un cliente QoS0
            # Telemetria entrante NO cuenta como trafico enviado: el broker
            # exige PINGREQ por silencio del CLIENTE. Decide _last_sent.
            self._maybe_ping()

    def _maybe_ping(self):
        now = time.monotonic()
        if self._ping_outstanding and self._last_ping is not None \
                and now - self._last_ping > 2 * self.keepalive:
            raise MqttError('PINGRESP perdido; broker o red caidos')
        if self._last_sent is None or now - self._last_sent >= self.keepalive:
            self._send(0xC0, b'')  # PINGREQ
            self._last_ping = now
            self._ping_outstanding = True
            self._last_sent = now
