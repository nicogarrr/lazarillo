"""Auto-discovery MQTT de Home Assistant para Lazarillo.

Genera los mensajes ``<prefix>/<component>/<node>/<object>/config`` (a
publicar RETAINED) para que HA cree solo las entidades que el puente
publica de verdad. Lección aplicada de RuView [leído de
Indoor-UWB/modules/csi/docs/integrations/home-assistant.md, sección "Not announced"]:
anunciar entidades sin fuente solo produce entidades clavadas en "unknown",
así que aquí NO hay entidad de caída ni vitales — las añadirá el módulo que
las mida. Claves del payload: doc MQTT discovery de HA [leído] con los
nombres largos (sin abreviaturas) por legibilidad.

Sin conexión a HA real en este PR: la forma de los payloads está probada
estructuralmente en tests [simulado], no contra un HA en marcha
[no comprobado].
"""
import json
from lazarillo_topics import (
    BRIDGE_AVAILABILITY, ONLINE, OFFLINE,
    tag_state_topic, tag_zone_topic, zone_occupied_topic, zone_occupancy_topic,
    discovery_topic,
)

_MANUFACTURER = "Lazarillo (TFM)"


def _availability():
    return {
        "availability_topic": BRIDGE_AVAILABILITY,
        "payload_available": ONLINE,
        "payload_not_available": OFFLINE,
    }


def tag_discovery(tag, prefix="homeassistant"):
    """Entidades por tag: posición x/y/z (m) y zona actual."""
    node = f"lazarillo_tag{tag}"
    dev = {
        "identifiers": [f"lazarillo_tag_{tag}"],
        "name": f"Lazarillo tag {tag}",
        "manufacturer": _MANUFACTURER,
        "model": "ESP32 + DW3000",
    }
    out = []
    for axis in ("x", "y", "z"):
        out.append((discovery_topic("sensor", node, f"position_{axis}", prefix), {
            "name": f"Tag {tag} {axis}",
            "unique_id": f"{node}_position_{axis}",
            "device_class": "distance",
            "state_class": "measurement",
            "unit_of_measurement": "m",
            "state_topic": tag_state_topic(tag),
            "value_template": "{{ value_json." + axis + " }}",
            "device": dev,
            **_availability(),
        }))
    out.append((discovery_topic("sensor", node, "zone", prefix), {
        "name": f"Tag {tag} zona",
        "unique_id": f"{node}_zone",
        "icon": "mdi:map-marker-outline",
        "state_topic": tag_zone_topic(tag),
        "device": dev,
        **_availability(),
    }))
    return out


def zone_discovery(zone_id, name=None, prefix="homeassistant"):
    """Entidades por zona: ocupada (binary_sensor) y nº de tags (sensor)."""
    node = f"lazarillo_zone_{zone_id}"
    pretty = name or zone_id
    dev = {
        "identifiers": [f"lazarillo_zone_{zone_id}"],
        "name": f"Lazarillo zona {pretty}",
        "manufacturer": _MANUFACTURER,
        "model": "zona lógica (polígono UWB)",
    }
    occ_topic = zone_occupancy_topic(zone_id)
    return [
        (discovery_topic("binary_sensor", node, "occupied", prefix), {
            "name": f"{pretty} ocupada",
            "unique_id": f"{node}_occupied",
            "device_class": "occupancy",
            "state_topic": zone_occupied_topic(zone_id),
            "payload_on": "ON",
            "payload_off": "OFF",
            "device": dev,
            **_availability(),
        }),
        (discovery_topic("sensor", node, "tag_count", prefix), {
            "name": f"{pretty} tags",
            "unique_id": f"{node}_tag_count",
            "state_class": "measurement",
            "state_topic": occ_topic,
            "value_template": "{{ value_json.count }}",
            "json_attributes_topic": occ_topic,
            "json_attributes_template": "{{ {'tags': value_json.tags} | tojson }}",
            "device": dev,
            **_availability(),
        }),
    ]


def plan_discovery(plan, prefix="homeassistant"):
    """Discovery de todas las zonas del plan (los tags se anuncian al aparecer)."""
    out = []
    for z in plan["zones"]:
        out.extend(zone_discovery(z["id"], z.get("name"), prefix))
    return out


def dumps(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)
