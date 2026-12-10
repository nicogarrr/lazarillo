#!/usr/bin/env python3
"""Puente extremo a extremo contra el broker simulado. [simulado]

El mensaje de entrada copia el formato real del firmware (campos y nulos)
[leído de Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino].
"""
import json
import unittest
import _path  # noqa: F401
from sim_broker import SimBroker
from bridge import Bridge
from lazarillo_topics import BRIDGE_AVAILABILITY, UNKNOWN_ZONE

PLAN = {"version": 1, "units": "m", "zones": [
    {"id": "salon", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
    {"id": "dormitorio", "polygon": [[4, 0], [8, 0], [8, 4], [4, 4]]}]}


def fw_status(tag, x, y, z=0.5, fix=True, seq=1):
    """Formato verbatim del firmware: nulls, units y mapas de anclas incluidos."""
    return json.dumps({
        "tag_id": tag, "timestamp_ms": 1234, "seq": seq, "utc_s": None,
        "boot_id": 7, "units": "m", "sigma_m": [0.08, 0.08, 0.21],
        "fix_valid": fix, "fix_age_ms": 12 if fix else None, "z_clamped": False,
        "position": {"x": x, "y": y, "z": z},
        "anchor_distances": {"1": 2.31, "2": 3.02},
        "anchor_nlos": {"1": False, "2": False},
        "anchor_rssi": {"1": -78.5, "2": -80.1},
        "anchor_fp": {"1": -82.0, "2": -84.3}})


class Reloj:
    def __init__(self):
        self.t = 0.0
    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.broker = SimBroker()
        self.reloj = Reloj()
        self.bridge = Bridge(PLAN, clock=self.reloj, state_hz=1.0)
        self.bridge.attach(self.broker.connect("puente"))
        self.fw = self.broker.connect("fw")

    def retained(self, topic):
        return self.broker.retained(topic)

    def states(self, tag):
        return [json.loads(p) for (c, t, p, r) in self.broker.messages
                if t == f"lazarillo/tag/{tag}/state"]


class CicloDeVida(Base):
    def test_attach_publica_availability_y_discovery_de_zonas(self):
        self.assertEqual(self.retained(BRIDGE_AVAILABILITY), "online")
        topics = self.broker.retained_topics()
        self.assertIn("homeassistant/binary_sensor/lazarillo_zone_salon/occupied/config", topics)
        self.assertIn("homeassistant/sensor/lazarillo_zone_dormitorio/tag_count/config", topics)
        # discovery retained: un suscriptor tardío (HA reiniciado) lo recibe
        got = []
        self.broker.connect("ha").subscribe("homeassistant/#", lambda t, p: got.append(t))
        self.assertEqual(len(got), 4)

    def test_detach_publica_offline(self):
        self.bridge.detach()
        self.assertEqual(self.retained(BRIDGE_AVAILABILITY), "offline")


class PosicionYZonas(Base):
    def test_tag_aparece(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2))
        self.assertEqual(self.retained("lazarillo/tag/1/zone"), "salon")
        self.assertEqual(self.retained("lazarillo/zone/salon/occupied"), "ON")
        occ = json.loads(self.retained("lazarillo/zone/salon/occupancy"))
        self.assertEqual(occ, {"count": 1, "tags": [1],
                               "occupied": True, "stale_count": 0})
        # discovery del tag, dinámico y retained
        self.assertIsNotNone(self.retained("homeassistant/sensor/lazarillo_tag1/zone/config"))
        st = self.states(1)[-1]
        self.assertEqual((st["x"], st["y"], st["z"], st["zone"]), (2, 2, 0.5, "salon"))
        self.assertTrue(st["fix_valid"])

    def test_cambio_de_zona_mueve_ocupacion(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2))
        self.reloj.t = 1.0
        self.fw.publish("uwb/tag/1/status", fw_status(1, 6, 2, seq=2))
        self.assertEqual(self.retained("lazarillo/tag/1/zone"), "dormitorio")
        self.assertEqual(self.retained("lazarillo/zone/salon/occupied"), "OFF")
        self.assertEqual(json.loads(self.retained("lazarillo/zone/salon/occupancy"))["count"], 0)
        self.assertEqual(json.loads(self.retained("lazarillo/zone/dormitorio/occupancy"))["tags"], [1])

    def test_fuera_de_zona_es_unknown(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, 50, 50))
        self.assertEqual(self.retained("lazarillo/tag/1/zone"), UNKNOWN_ZONE)

    def test_dos_tags_en_una_zona(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2))
        self.fw.publish("uwb/tag/2/status", fw_status(2, 1, 1))
        occ = json.loads(self.retained("lazarillo/zone/salon/occupancy"))
        self.assertEqual(occ, {"count": 2, "tags": [1, 2],
                               "occupied": True, "stale_count": 0})
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2, fix=False, seq=2))
        occ = json.loads(self.retained("lazarillo/zone/salon/occupancy"))
        self.assertEqual(occ, {"count": 1, "tags": [2],
                               "occupied": True, "stale_count": 0})

    def test_sin_fix_no_inventa_posicion(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2, fix=False))
        self.assertEqual(self.retained("lazarillo/tag/1/zone"), UNKNOWN_ZONE)
        st = self.states(1)[-1]
        self.assertIsNone(st["x"])
        self.assertFalse(st["fix_valid"])

    def test_posicion_null_no_inventa(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, None, None, z=None))
        self.assertEqual(self.retained("lazarillo/tag/1/zone"), UNKNOWN_ZONE)

    def test_basura_json_se_ignora_del_todo(self):
        salidas = lambda: [m for m in self.broker.messages if m[0] == "puente"]
        antes = len(salidas())
        for malo in ("no json", "[]", "null"):
            self.fw.publish("uwb/tag/1/status", malo)
        self.fw.publish("uwb/tag/1/diag", "{}")       # otro tópico
        self.fw.publish("uwb/tag/x/status", "{}")     # id no numérico
        self.assertEqual(len(salidas()), antes)       # el puente no publica nada
        self.assertEqual(self.bridge.known_tags, [])

    def test_dict_sin_fix_registra_tag_con_null_explicito(self):
        # Mensaje JSON válido pero sin posición usable: el tag existe (discovery)
        # y se dice UNKNOWN/null, nunca se inventa un 0,0.
        self.fw.publish("uwb/tag/1/status", json.dumps({"position": "raro"}))
        self.assertEqual(self.bridge.known_tags, [1])
        self.assertEqual(self.retained("lazarillo/tag/1/zone"), UNKNOWN_ZONE)
        self.assertIsNone(self.states(1)[-1]["x"])

    def test_estado_estrangulado_pero_zona_inmediata(self):
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2, seq=1))
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2.1, 2.1, seq=2))  # <1s: sin state
        self.assertEqual(len(self.states(1)), 1)
        self.fw.publish("uwb/tag/1/status", fw_status(1, 6, 2, seq=3))      # cambio de zona: sí
        self.assertEqual(len(self.states(1)), 2)
        self.reloj.t = 2.0
        self.fw.publish("uwb/tag/1/status", fw_status(1, 6.1, 2, seq=4))    # tras el periodo: sí
        self.assertEqual(len(self.states(1)), 3)
        self.assertEqual(self.states(1)[-1]["seq"], 4)

    def test_sin_estados_sin_fuente(self):
        """Nada sale por tópicos de caída/vitales: no es área de este puente."""
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2))
        for (_, t, _, _) in self.broker.messages:
            self.assertNotIn("fall", t)

    def test_max_tags(self):
        bridge = Bridge(PLAN, clock=self.reloj, max_tags=1)
        bridge.attach(self.broker.connect("puente2"))
        self.fw.publish("uwb/tag/1/status", fw_status(1, 2, 2))
        self.fw.publish("uwb/tag/2/status", fw_status(2, 2, 2))
        self.assertEqual(bridge.known_tags, [1])


if __name__ == "__main__":
    unittest.main()
