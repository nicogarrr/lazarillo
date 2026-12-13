"""Formato wire CSI compartido por el adaptador UDP del host.

Unica definicion de la trama ``edge_vitals_pkt_t`` de 32 bytes (ADR-018,
magic 0xC5110002) que el firmware CSI emite por UDP y que el consumidor
local decodifica.Este modulo SOLO describe bytes: no abre sockets, no
publica, no decide nada sobre personas ni alarmas.

La CSI es advisory: de aqui no sale identidad de persona ni supresion de
alarma. El ``boot_id`` no existe en el cable: no se fabrica aqui.
"""
import hashlib
import hmac
import math
import struct
from collections import namedtuple

MAGIC = 0xC5110002
STRUCT_FORMAT = '<IBBH IbB2sffII'
SIZE = 32

# Escalado del cable (enteros -> latidos por minuto). El valor 0 significa
# "no medido" y se traduce a None en la capa semantica del consumidor.
BREATHING_SCALE = 100
HEARTRATE_SCALE = 10000

# Bits de flags: presence / fall / motion. Cualquier otro bit se rechaza.
FLAG_PRESENCE = 1
FLAG_FALL = 2
FLAG_MOTION = 4
FLAGS_MASK = FLAG_PRESENCE | FLAG_FALL | FLAG_MOTION

# Campos crudos del cable: se exponen sin interpretacion; la conversion a
# semantica de fusion (flags -> booleanos, escalado a bpm) vive en consumer.py.
EdgeVitals = namedtuple(
    "EdgeVitals", "node flags br hr rssi count motion presence ts_ms")


def unpack_edge_vitals(packet):
    """Decodifica y valida un paquete ``edge_vitals_pkt_t`` de 32 bytes.

    Valida longitud, magic, flags y finitud de los canales analogicos.
    La autorizacion de origen (IP/clave de nodo) y la pertenencia a zona NO
    son competencia de esta capa: siguen en ``Consumer.ingest_udp`` (que usa
    sign/verify_edge_vitals de este modulo cuando hay claves configuradas).

    ValueError con el mismo vocabulario que el consumidor usaba antes:
    'UDP length', 'UDP magic', 'UDP values'.
    """
    if len(packet) != SIZE:
        raise ValueError('UDP length')
    (magic, node, flags, br, hr, rssi, count, _res,
     motion, presence, ts, _res2) = struct.unpack(STRUCT_FORMAT, packet)
    if magic != MAGIC:
        raise ValueError('UDP magic')
    if flags & ~FLAGS_MASK:
        raise ValueError('UDP values')
    if not (math.isfinite(motion) and math.isfinite(presence)):
        raise ValueError('UDP values')
    return EdgeVitals(
        node=str(node), flags=flags, br=br, hr=hr, rssi=rssi, count=count,
        motion=motion, presence=presence, ts_ms=ts)


# ---------- Autenticacion de nodo CSI (opt-in, tras configuracion) ----------
# Sobre autenticado: trama de 32B + tag HMAC-SHA256 truncado a 16B (128 bits)
# sobre un dominio propio. Sin claves configuradas el consumidor sigue
# aceptando la trama legacy de 32B (simulacion/replay intactos); con claves,
# SOLO se acepta el sobre firmado por la clave de ESE nodo (fail-closed) y
# la allowlist de IP sigue aplicando como segunda barrera. El tag cubre toda
# la trama, incluido ts_ms: un paquete capturado no se puede reemitir con
# otro timestamp, y la monotonicidad de ts_ms del consumidor caza el replay
# literal. La clave nunca viaja en el cable ni vive en el repo (secretos.py).
AUTH_TAG_SIZE = 16
AUTH_PACKET_SIZE = SIZE + AUTH_TAG_SIZE
_AUTH_DOMAIN = b'lazarillo/csi-edge-vitals/auth/1\x00'
MIN_NODE_KEY_LEN = 32  # caracteres del secreto; claves cortas se rechazan


def _node_key_bytes(key):
    if isinstance(key, str):
        key = key.encode('utf-8')
    if not isinstance(key, (bytes, bytearray)) or len(key) < MIN_NODE_KEY_LEN:
        raise ValueError('UDP auth key too short')
    return bytes(key)


def sign_edge_vitals(key, packet):
    """Firma una trama de 32B -> sobre de 48B. Para el nodo/simulador que
    emite; el firmware ESP32 firma igual (main/csi_auth.c, espejo byte a
    byte con el mismo vector dorado en ambos tests)."""
    if len(packet) != SIZE:
        raise ValueError('UDP length')
    tag = hmac.new(_node_key_bytes(key), _AUTH_DOMAIN + bytes(packet),
                   hashlib.sha256).digest()[:AUTH_TAG_SIZE]
    return bytes(packet) + tag


def verify_edge_vitals(key, packet):
    """Verifica el sobre de 48B y devuelve la trama de 32B.

    ValueError('UDP auth') ante longitud o tag invalidos; comparacion en
    tiempo constante. No dice QUE fallo mas alla de eso."""
    if len(packet) != AUTH_PACKET_SIZE:
        raise ValueError('UDP auth')
    body, tag = bytes(packet[:SIZE]), bytes(packet[SIZE:])
    expected = hmac.new(_node_key_bytes(key), _AUTH_DOMAIN + body,
                        hashlib.sha256).digest()[:AUTH_TAG_SIZE]
    if not hmac.compare_digest(tag, expected):
        raise ValueError('UDP auth')
    return body


def packet_node_id(packet):
    """node_id crudo de una trama/sobre sin validar (para elegir la clave
    antes de verificar). None si ni siquiera cabe la cabecera."""
    if len(packet) < 5:
        return None
    return str(packet[4])
