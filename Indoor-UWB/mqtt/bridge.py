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
- Deriva la ocupación de TODOS los tags con `occupancy_from_tags` (la misma
  función pura que usa el snapshot de la UI): ON solo si hay confirmación;
  la edad del tag expira la ocupación, así que un tag que deja de enviar
  deja de marcar ocupado. `tick()` permite refrescar sin mensajes nuevos.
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
from occupancy import occupancy_from_tags, tag_health, FRESH_S, STALE_S
from ha_discovery import plan_discovery, tag_discovery, dumps


class Bridge:
    def __init__(self, plan, prefix="homeassistant", state_hz=1.0,
                 clock=time.monotonic, max_tags=64,
                 fresh_s=FRESH_S, stale_s=STALE_S):
        if not (is_finite(state_hz) and state_hz > 0):
            raise ValueError("state_hz positivo requerido")
        if not (isinstance(max_tags, int) and 1 <= max_tags <= 1024):
            raise ValueError("max_tags 1..1024 requerido")
        if not (is_finite(fresh_s) and is_finite(stale_s) and 0 <= fresh_s <= stale_s):
            raise ValueError("0 <= fresh_s <= stale_s finitos requerido")
        self.plan = validate_plan(plan)
        self.zones = [z["id"] for z in self.plan["zones"]]
        self.prefix = prefix
        self.min_period = 1.0 / state_hz
        self.clock = clock
        self.max_tags = max_tags
        self.fresh_s = fresh_s
        self.stale_s = stale_s
        self.client = None
        self.known_tags = []            # orden de aparición
        self.tag_zone = {}              # tag -> id de zona o UNKNOWN_ZONE
        self.tag_last_seen = {}         # tag -> clock() del último mensaje recibido
        self.tag_fix_valid = {}         # tag -> si el último mensaje traía fix
        self._last_state_pub = {}       # tag -> clock()
        self._last_occ_pub = {}         # zona -> último payload publicado (dedupe)

    # ---------- ciclo de vida ----------
    def attach(self, client):
        """Conecta al broker: discovery de zonas, availability online y suscripción."""
        self.client = client
        client.publish(BRIDGE_AVAILABILITY, ONLINE, retain=True)
        for topic, payload in plan_discovery(self.plan, self.prefix):
            client.publish(topic, dumps(payload), retain=True)
        client.subscribe(FW_STATUS_FILTER, self.handle_message)
        # No publicamos OFF "en vacío": la entidad HA se queda 'unknown'
        # hasta que haya evidencia real (o expire una ocupación previa).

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
        now = self.clock()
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

        # Un mensaje recibido prueba que el tag sigue vivo aunque no tenga
        # fix: solo la edad (now - last_seen) expira la ocupación.
        self.tag_last_seen[tag] = now
        self.tag_fix_valid[tag] = bool(have_fix)

        if have_fix:
            zone = zone_at(self.plan, x, y, z) or UNKNOWN_ZONE
            state = {"x": x, "y": y, "z": z, "zone": zone, "fix_valid": True,
                     "seq": msg.get("seq")}
        else:
            zone = UNKNOWN_ZONE
            state = {"x": None, "y": None, "z": None, "zone": zone,
                     "fix_valid": False, "seq": msg.get("seq")}

        zone_changed = self._set_zone(tag, zone)
        last = self._last_state_pub.get(tag)
        if zone_changed or last is None or now - last >= self.min_period:
            self.client.publish(tag_state_topic(tag), dumps(state))
            self._last_state_pub[tag] = now

        self.refresh_occupancy(now)

    # ---------- zonas ----------
    def _set_zone(self, tag, zone):
        prev = self.tag_zone.get(tag)
        if prev == zone:
            return False
        self.tag_zone[tag] = zone
        self.client.publish(tag_zone_topic(tag), zone, retain=True)
        return True

    def _tags_snapshot(self, now):
        """Tags crudos para occupancy_from_tags, con edad desde el último mensaje."""
        out = []
        for tag, zone in self.tag_zone.items():
            last = self.tag_last_seen.get(tag)
            age = None if last is None else max(0.0, now - last)
            out.append({"id": tag, "zone": zone,
                        "fix_valid": self.tag_fix_valid.get(tag, False),
                        "age_s": age})
        return out

    def refresh_occupancy(self, now=None):
        """Recalcula y publica ON/OFF + JSON por zona. Sin red, solo el cliente.

        Llamar tras cada mensaje y periódicamente (tick) para que expiren los
        tags que dejan de enviar aunque no llegue nada más.
        """
        if self.client is None:
            return {}
        now = self.clock() if now is None else now
        tags = self._tags_snapshot(now)
        occ = occupancy_from_tags(tags, self.zones, self.fresh_s, self.stale_s)
        buckets = {zid: {"fresh": [], "stale": []} for zid in self.zones}
        for t in tags:
            if t["zone"] not in buckets:
                continue  # UNKNOWN no es "persona ausente" de ninguna zona
            health = tag_health(t, self.fresh_s, self.stale_s)[0]
            key = "stale" if (health == "SIN_DATOS" or not t["fix_valid"]) else "fresh"
            buckets[t["zone"]][key].append(t["id"])
        for zid, v in occ.items():
            payload = {
                "occupied": v["occupied"],
                "count": len(buckets[zid]["fresh"]),
                "tags": sorted(buckets[zid]["fresh"]),
                "stale_count": len(buckets[zid]["stale"]),
            }
            # Zona nunca ocupada: no publicar OFF por defecto (HA 'unknown'
            # hasta la primera evidencia). Sí publicamos ON, UNKNOWN y la
            # expiración posterior de una ocupación ya conocida.
            if zid not in self._last_occ_pub and v["occupied"] is False:
                continue
            if self._last_occ_pub.get(zid) == payload:
                continue
            # ON solo con confirmación: None (ciego) y False (libre) -> OFF.
            self.client.publish(zone_occupied_topic(zid),
                                "ON" if v["occupied"] is True else "OFF", retain=True)
            self.client.publish(zone_occupancy_topic(zid), dumps(payload), retain=True)
            self._last_occ_pub[zid] = payload
        return occ

    def tick(self, now=None):
        """Alias explícito para el refresco periódico de frescura de tags."""
        return self.refresh_occupancy(now)
