"""Puente UWB -> zonas -> Home Assistant. SIMULADO hasta enchufarlo a un
cliente MQTT real (paho, por ejemplo): aquí el "cliente" es cualquier objeto
con publish(topic, payload, retain=False) y subscribe(filtro, callback), y en
los tests es un sim_broker.SimClient. Este PR no publica en ningún broker real.

Lo que hace:
- Se suscribe a uwb/tag/+/status [tópico real del firmware].
- Descarta mensajes corruptos o sin fix válido: nunca inventa posiciones
  (null explícito en vez de 0; lección del firmware y de RuView).
- Calcula la zona con zones_plan.zone_at (borde excluido, prioridades).
- Publica estado fino como mucho a state_hz (RuView midió 37,9 msg/s
  publicando por frame; la zona sí sale inmediata al cambiar) [leído de
  Indoor-UWB/modules/csi/docs/integrations/home-assistant.md].
- Anuncia cada tag nuevo por discovery al aparecer (identidad estable por id).
"""
import json
import time

from lazarillo_topics import (
    BRIDGE_AVAILABILITY, ONLINE, OFFLINE, UNKNOWN_ZONE,
    FW_STATUS_FILTER, parse_fw_status_topic,
    tag_state_topic, tag_zone_topic, zone_occupied_topic, zone_occupancy_topic,
)
from zones_plan import validate_plan, zone_at, is_finite
from ha_discovery import plan_discovery, tag_discovery, dumps


class Bridge:
    def __init__(self, plan, prefix="homeassistant", state_hz=1.0,
                 clock=time.monotonic, max_tags=64):
        if not (is_finite(state_hz) and state_hz > 0):
            raise ValueError("state_hz positivo requerido")
        if not (isinstance(max_tags, int) and 1 <= max_tags <= 1024):
            raise ValueError("max_tags 1..1024 requerido")
        self.plan = validate_plan(plan)
        self.prefix = prefix
        self.min_period = 1.0 / state_hz
        self.clock = clock
        self.max_tags = max_tags
        self.client = None
        self.known_tags = []            # orden de aparición
        self.tag_zone = {}              # tag -> id de zona o UNKNOWN_ZONE
        self.zone_members = {z["id"]: set() for z in self.plan["zones"]}
        self._last_state_pub = {}       # tag -> clock()

    # ---------- ciclo de vida ----------
    def attach(self, client):
        """Conecta al broker: discovery de zonas, availability online y suscripción."""
        self.client = client
        client.publish(BRIDGE_AVAILABILITY, ONLINE, retain=True)
        for topic, payload in plan_discovery(self.plan, self.prefix):
            client.publish(topic, dumps(payload), retain=True)
        client.subscribe(FW_STATUS_FILTER, self.handle_message)

    def detach(self):
        """Availability offline (con broker real esto sería también el LWT)."""
        if self.client is not None:
            self.client.publish(BRIDGE_AVAILABILITY, OFFLINE, retain=True)
            self.client = None

    # ---------- mensajes ----------
    def handle_message(self, topic, payload):
        tag = parse_fw_status_topic(topic)
        if tag is None or self.client is None:
            return
        try:
            msg = json.loads(payload)
        except (ValueError, TypeError):
            return  # corrupto: se ignora, no se inventa nada
        if not isinstance(msg, dict):
            return
        if tag not in self.known_tags:
            if len(self.known_tags) >= self.max_tags:
                return  # techo defensivo: no crear entidades HA sin límite
            self.known_tags.append(tag)
            for t, p in tag_discovery(tag, self.prefix):
                self.client.publish(t, dumps(p), retain=True)

        pos = msg.get("position")
        pos = pos if isinstance(pos, dict) else {}
        x, y, z = pos.get("x"), pos.get("y"), pos.get("z")
        z = z if is_finite(z) else None
        have_fix = msg.get("fix_valid") is True and is_finite(x) and is_finite(y)

        if have_fix:
            zone = zone_at(self.plan, x, y, z) or UNKNOWN_ZONE
            state = {"x": x, "y": y, "z": z, "zone": zone, "fix_valid": True,
                     "seq": msg.get("seq")}
        else:
            zone = UNKNOWN_ZONE
            state = {"x": None, "y": None, "z": None, "zone": zone,
                     "fix_valid": False, "seq": msg.get("seq")}

        zone_changed = self._set_zone(tag, zone)
        now = self.clock()
        last = self._last_state_pub.get(tag)
        if zone_changed or last is None or now - last >= self.min_period:
            self.client.publish(tag_state_topic(tag), dumps(state))
            self._last_state_pub[tag] = now

    # ---------- zonas ----------
    def _set_zone(self, tag, zone):
        prev = self.tag_zone.get(tag)
        if prev == zone:
            return False
        self.tag_zone[tag] = zone
        if prev in self.zone_members:
            self.zone_members[prev].discard(tag)
        if zone in self.zone_members:
            self.zone_members[zone].add(tag)
        self.client.publish(tag_zone_topic(tag), zone, retain=True)
        for zid in {prev, zone} & set(self.zone_members):
            members = sorted(self.zone_members[zid])
            self.client.publish(zone_occupied_topic(zid),
                                "ON" if members else "OFF", retain=True)
            self.client.publish(zone_occupancy_topic(zid),
                                dumps({"count": len(members), "tags": members}),
                                retain=True)
        return True
