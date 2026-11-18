"""Formato wire CSI compartido por el adaptador UDP del host.

Unica definicion de la trama ``edge_vitals_pkt_t`` de 32 bytes (ADR-018,
magic 0xC5110002) que el firmware CSI emite por UDP y que el consumidor
local decodifica.Este modulo SOLO describe bytes: no abre sockets, no
publica, no decide nada sobre personas ni alarmas.

La CSI es advisory: de aqui no sale identidad de persona ni supresion de
alarma. El ``boot_id`` no existe en el cable: no se fabrica aqui.
"""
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
    La autorizacion de origen (IP/identificador) y la pertenencia a zona NO
    son competencia de esta capa: siguen en ``Consumer.ingest_udp``.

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
