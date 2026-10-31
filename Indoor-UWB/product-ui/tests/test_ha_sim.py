#!/usr/bin/env python3
"""HA simulado consumiendo el puente de verdad: discovery -> entidades con
estado, occupancy on/off, availability y borrado de config. [simulado]"""
import json
import unittest
import _path  # noqa: F401
from bridge import Bridge
from sim_broker import SimBroker
from ha_sim import SimHA

PLAN = {"version": 1, "units": "m", "zones": [
    {"id": "salon", "name": "Salón", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}]}


def montar():
    broker = SimBroker()
    ha = SimHA()
    cli = broker.connect("ha-sim")
    cli.subscribe("homeassistant/#", ha.handle)
    cli.subscribe("lazarillo/#", ha.handle)
    clock = [100.0]
    bridge = Bridge(PLAN, clock=lambda: clock[0])
    bridge.attach(broker.connect("puente"))
    return broker, ha, clock, bridge


def estado_tag(x, y, seq=1, fix=True):
    return json.dumps({"position": {"x": x, "y": y, "z": None},
                       "fix_valid": fix, "seq": seq})


class Entidades(unittest.TestCase):
    def test_discovery_zonas(self):
        _, ha, _, _ = montar()
        e = ha.entity("binary_sensor.lazarillo_zone_salon_occupied")
        self.assertIsNotNone(e)
        # el puente publica ocupación al primer cambio de zona: hasta entonces, HA la vería
        # "unknown" (vacío de datos visible, nunca un OFF inventado)
        self.assertEqual(e["state"], "unknown")
        self.assertTrue(e["available"])

    def test_tag_aparece_y_se_mueve(self):
        broker, ha, clock, _ = montar()
        pub = broker.connect("tag7")
        pub.publish("uwb/tag/7/status", estado_tag(1.0, 1.0))
        e = ha.entity("sensor.lazarillo_tag7_position_x")
        self.assertIsNotNone(e)
        self.assertEqual(e["state"], "1.0")
        self.assertEqual(ha.entity("sensor.lazarillo_tag7_zone")["state"], "salon")
        self.assertEqual(ha.entity("binary_sensor.lazarillo_zone_salon_occupied")["state"], "on")
        clock[0] += 1.0
        pub.publish("uwb/tag/7/status", estado_tag(9.0, 9.0, seq=2))  # fuera de zona
        self.assertEqual(ha.entity("binary_sensor.lazarillo_zone_salon_occupied")["state"], "off")
        self.assertEqual(ha.entity("sensor.lazarillo_tag7_zone")["state"], "UNKNOWN")

    def test_fix_invalido_no_inventa_posicion(self):
        broker, ha, _, _ = montar()
        pub = broker.connect("tag3")
        pub.publish("uwb/tag/3/status", estado_tag(None, None, fix=False))
        self.assertEqual(ha.entity("sensor.lazarillo_tag3_position_x")["state"], "unknown")
        # un tag sin fix no ocupa ninguna zona: occupancy sigue "unknown", no OFF
        self.assertEqual(ha.entity("binary_sensor.lazarillo_zone_salon_occupied")["state"], "unknown")

    def test_availability(self):
        _, ha, _, bridge = montar()
        bridge.detach()
        for eid, e in ha.entities().items():
            self.assertFalse(e["available"], f"{eid} debería estar no disponible")

    def test_borrar_config_retained_vacio(self):
        broker, ha, _, _ = montar()
        eid = "binary_sensor.lazarillo_zone_salon_occupied"
        self.assertIn(eid, ha.entities())
        broker.connect("admin").publish(
            "homeassistant/binary_sensor/lazarillo_zone_salon/occupied/config", "", retain=True)
        self.assertNotIn(eid, ha.entities())

    def test_config_corrupta_se_ignora(self):
        broker, ha, _, _ = montar()
        n = len(ha.entities())
        broker.connect("ruido").publish("homeassistant/sensor/x/y/config", "{no json", retain=True)
        self.assertEqual(len(ha.entities()), n)
        self.assertGreaterEqual(ha.ignored, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
