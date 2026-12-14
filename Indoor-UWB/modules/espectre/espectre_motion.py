"""Consumidor independiente de movimiento Native MQTT v1 de ESPectre.

Sin red, comandos, vitales, ocupación ni decisiones de alarma. No incluye
firmware, SDK ni modelos. Contrato: docs/API.md de ESPectre.
"""
import json
import re

SCHEMA = 'lazarillo/espectre/observation/1'
PREFIX = 'espectre/v1/devices'
MAX_AGE_MS = 2000  # Ventana de recepción de diseño, no medida.
_DEVICE = re.compile(r'[a-f0-9]{16}')


def validate_devices(devices, zone_ids):
    if not isinstance(devices, dict) or len(devices) > 32:
        raise ValueError('espectre_devices: mapa de hasta 32 placas requerido')
    for device, room in devices.items():
        if not isinstance(device, str) or not _DEVICE.fullmatch(device):
            raise ValueError('ESPectre: device_id debe tener 16 dígitos hexadecimales en minúsculas')
        if not isinstance(room, str) or room not in zone_ids:
            raise ValueError('ESPectre: la habitación debe estar declarada en el plano')


def _uint(value, limit=2**64):
    return type(value) is int and 0 <= value < limit


class EspectreMotion:
    def __init__(self, devices, zone_ids):
        validate_devices(devices, zone_ids)
        self._devices = dict(devices)
        self._online = set()
        self._last = {}
        self._observations = {}

    def ingest(self, topic, payload, retained, received_ms):
        parts = topic.split('/')
        if len(parts) != 5 or '/'.join(parts[:3]) != PREFIX:
            raise ValueError('ESPectre: tópico fuera del contrato Native v1')
        device, kind = parts[3:]
        if device not in self._devices or kind not in ('health', 'motion'):
            raise ValueError('ESPectre: placa o tipo de mensaje no habilitado')
        if type(retained) is not bool or not _uint(received_ms):
            raise ValueError('ESPectre: metadatos de recepción inválidos')
        if retained and kind == 'motion':
            raise ValueError('ESPectre: movimiento retenido no admitido')
        if isinstance(payload, (str, bytes)):
            if len(payload) > 2048:
                raise ValueError('ESPectre: mensaje demasiado largo')
            payload = json.loads(payload)
        if not isinstance(payload, dict):
            raise ValueError('ESPectre: se requiere un objeto JSON')
        if kind == 'health':
            state = payload.get('status'), payload.get('online')
            if state[0] == 'offline' and state[1] is False:
                self._online.discard(device)
                self._observations.pop(device, None)
            elif state[0] == 'ok' and state[1] is True:
                self._online.add(device)
            else:
                raise ValueError('ESPectre: disponibilidad inválida')
            return None
        if device not in self._online:
            raise ValueError('ESPectre: espera disponibilidad antes de aceptar movimiento')
        ts, state, score = (payload.get(k) for k in ('timestamp_ms', 'state', 'score'))
        if not _uint(ts) or state not in ('idle', 'motion'):
            raise ValueError('ESPectre: timestamp/estado de movimiento inválido')
        if type(score) not in (int, float) or not (-1e308 <= score <= 1e308):
            raise ValueError('ESPectre: score debe ser un número finito')
        if ts <= self._last.get(device, -1):
            raise ValueError('ESPectre: reloj reiniciado o evento reordenado; reiniciar sesión local')
        self._last[device] = ts
        obs = {'schema': SCHEMA, 'device_id': device, 'room_id': self._devices[device],
               'device_timestamp_ms': ts, 'received_ms': received_ms,
               'motion': state == 'motion', 'score': float(score), 'room_empty': None,
               'person_association': 'UNKNOWN', 'fall': None, 'alarm_control': 'NONE',
               'freshness': 'RECEIVE_AGE_ONLY', 'evidence': 'UNVERIFIED_TRANSPORT'}
        self._observations[device] = obs
        return dict(obs)

    def invalidate_transport(self):
        self._online.clear()
        self._observations.clear()

    def advisory(self, now_ms):
        return {dev: dict(obs) for dev, obs in self._observations.items()
                if 0 <= now_ms - obs['received_ms'] <= MAX_AGE_MS}
