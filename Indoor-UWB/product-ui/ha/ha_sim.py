"""Home Assistant SIMULADO: consumidor mínimo de MQTT discovery.

Sirve para probar FUNCIONALMENTE que los payloads de mqtt/ha_discovery.py
producen entidades con el estado correcto cuando el puente publica, sin
instalar Home Assistant (€0, determinista). Implementa solo el subconjunto
de discovery que Lazarillo emite de verdad [leído de la doc MQTT discovery
de HA]:

- tópico ``<prefix>/<sensor|binary_sensor>/<nodo>/<objeto>/config`` retained;
  payload vacío = borrar la entidad (comportamiento de HA).
- ``state_topic`` con ``value_template`` de la forma ``{{ value_json.K }}``
  (la única que emite ha_discovery); sin template, el payload en crudo.
- ``payload_on``/``payload_off`` en binary_sensor.
- ``availability_topic`` con ``payload_available``/``payload_not_available``;
  la entidad es no-disponible hasta que su availability diga lo contrario
  solo si HA lo haría así: aquí, disponible por defecto hasta recibir
  payload_not_available (comportamiento documentado de HA MQTT).
- ``json_attributes_*`` se acepta en el config pero NO se evalúa
  (subconjunto mínimo, anotado como no implementado).

NO es Home Assistant: Jinja completo, registro de dispositivos/áreas,
UI, history y el parseo real de HA quedan NO PROBADOS aquí. La entidad se
nombra ``<componente>.<nodo>_<objeto>`` (HA usaría un slug de ``name``;
diferencia documentada, no relevante para probar estados y disponibilidad).
"""
import json
import re

CONFIG_RE = re.compile(
    r"^(?P<prefix>[A-Za-z0-9_]+)/(?P<comp>sensor|binary_sensor)/"
    r"(?P<node>[A-Za-z0-9_]+)/(?P<obj>[A-Za-z0-9_]+)/config$")
VALUE_JSON_RE = re.compile(r"^\{\{\s*value_json\.([A-Za-z0-9_]+)\s*\}\}$")


class Entity:
    def __init__(self, comp, node, obj, cfg):
        self.entity_id = f"{comp}.{node}_{obj}"
        self.comp = comp
        self.unique_id = cfg.get("unique_id")
        self.name = cfg.get("name")
        self.state_topic = cfg.get("state_topic")
        self.availability_topic = cfg.get("availability_topic")
        self.payload_available = cfg.get("payload_available", "online")
        self.payload_not_available = cfg.get("payload_not_available", "offline")
        self.payload_on = cfg.get("payload_on", "ON")
        self.payload_off = cfg.get("payload_off", "OFF")
        tmpl = cfg.get("value_template")
        m = VALUE_JSON_RE.match(tmpl) if isinstance(tmpl, str) else None
        self.value_key = m.group(1) if m else None
        self.unsupported_template = isinstance(tmpl, str) and m is None
        self.state = None     # str; None = sin estado todavía ("unknown" en HA)
        self.available = True


class SimHA:
    """Registro de entidades alimentado mensaje a mensaje, en orden de broker."""

    def __init__(self, prefix="homeassistant"):
        self.prefix = prefix
        self._entities = {}        # entity_id -> Entity
        self._by_state_topic = {}  # state_topic -> [Entity]
        self._availability = {}    # availability_topic -> último payload recibido
        self.ignored = 0           # mensajes fuera del subconjunto soportado

    def handle(self, topic, payload):
        """Un mensaje MQTT (topic, payload str), en el orden en que el broker lo entrega."""
        m = CONFIG_RE.match(topic)
        if m and m.group("prefix") == self.prefix:
            self._handle_config(m.group("comp"), m.group("node"), m.group("obj"), payload)
            return
        if topic in self._availability or self._is_availability_topic(topic):
            self._availability[topic] = payload
            self._recompute_availability(topic)
            return
        targets = self._by_state_topic.get(topic)
        if targets:
            for e in targets:
                e.state = self._extract(e, payload)
            return
        self.ignored += 1

    # ---------- internos ----------
    def _handle_config(self, comp, node, obj, payload):
        entity_id = f"{comp}.{node}_{obj}"
        if payload == "":
            self._remove(entity_id)
            return
        try:
            cfg = json.loads(payload)
        except (ValueError, TypeError):
            self.ignored += 1
            return
        if not isinstance(cfg, dict) or not isinstance(cfg.get("unique_id"), str):
            self.ignored += 1
            return
        self._remove(entity_id)  # reconfigurar = sustituir
        e = Entity(comp, node, obj, cfg)
        self._entities[entity_id] = e
        if e.state_topic:
            self._by_state_topic.setdefault(e.state_topic, []).append(e)
        if e.availability_topic and e.availability_topic in self._availability:
            e.available = self._availability[e.availability_topic] == e.payload_available

    def _remove(self, entity_id):
        prev = self._entities.pop(entity_id, None)
        if prev is not None and prev.state_topic in self._by_state_topic:
            self._by_state_topic[prev.state_topic] = [
                e for e in self._by_state_topic[prev.state_topic] if e is not prev]

    def _is_availability_topic(self, topic):
        return any(e.availability_topic == topic for e in self._entities.values())

    def _extract(self, e, payload):
        if e.value_key is None:
            raw = payload
        else:
            try:
                data = json.loads(payload)
            except (ValueError, TypeError):
                return None  # payload de estado corrupto: entidad sin estado, no inventado
            v = data.get(e.value_key) if isinstance(data, dict) else None
            raw = None if v is None else str(v)
        if e.comp == "binary_sensor":
            if raw == e.payload_on:
                return "on"
            if raw == e.payload_off:
                return "off"
        return raw

    def _recompute_availability(self, topic):
        last = self._availability[topic]
        for e in self._entities.values():
            if e.availability_topic == topic:
                e.available = last == e.payload_available

    # ---------- inspección ----------
    def entities(self):
        """{entity_id: {state, available, name}} ordenado; state 'unknown' = sin estado."""
        return {eid: {"state": (e.state if e.state is not None else "unknown"),
                      "available": e.available,
                      "name": e.name}
                for eid, e in sorted(self._entities.items())}

    def entity(self, entity_id):
        return self.entities().get(entity_id)
