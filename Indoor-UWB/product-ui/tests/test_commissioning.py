#!/usr/bin/env python3
"""Comisionado HA: validación de config, plan discovery, revisión en seco y
publicación en broker simulado. [simulado; sin red]"""
import json
import unittest
import _path  # noqa: F401
import commissioning
from commissioning import (discovery_plan, validate_config, review_report,
                           publish_plan, PahoLoopbackClient)


def cfg_ok():
    return {
        "schema": "lazarillo/product/1",
        "evidence": "SIMULATED_CONFIGURATION_NOT_INSTALLATION",
        "frame_id": "demo-meters-floor0",
        "units": "m",
        "plan": {"version": 1, "units": "m", "zones": [
            {"id": "salon", "name": "Salón", "polygon": [[0, 0], [5, 0], [5, 4], [0, 4]]},
            {"id": "cocina", "polygon": [[5, 0], [8, 0], [8, 4], [5, 4]]}]},
        "anchors_m": {"0": [0, 0, 0], "1": [4, 0, 0], "2": [0, 4, 0], "3": [0, 0, 3]},
        "max_age_ms": 500,
        "imu_enabled": False,
        "network": "DISABLED",
    }


class Validacion(unittest.TestCase):
    def test_config_valida(self):
        plan = validate_config(cfg_ok())
        self.assertEqual(len(plan["zones"]), 2)

    def test_rechazos(self):
        casos = []
        c = cfg_ok(); c["schema"] = "otro"; casos.append(c)
        c = cfg_ok(); c["units"] = "cm"; casos.append(c)
        c = cfg_ok(); c["frame_id"] = ""; casos.append(c)
        c = cfg_ok(); c["evidence"] = "confía en mí"; casos.append(c)
        c = cfg_ok(); c["plan"]["zones"][0]["polygon"] = [[0, 0], [1, 1]]; casos.append(c)
        c = cfg_ok(); c["anchors_m"]["0"] = [0, 0, float("nan")]; casos.append(c)
        c = cfg_ok(); c["anchors_m"] = {}; casos.append(c)
        c = cfg_ok(); c["max_age_ms"] = -1; casos.append(c)
        for i, c in enumerate(casos):
            with self.assertRaises(ValueError, msg=f"caso {i} debía rechazarse"):
                validate_config(c)

    def test_discovery_plan(self):
        msgs = discovery_plan(cfg_ok())
        self.assertEqual(msgs[0][0], "lazarillo/bridge/availability")
        self.assertTrue(all(r for _, _, r in msgs))  # todo retained
        self.assertEqual(len(msgs), 1 + 2 * 2)       # availability + 2 entidades por zona
        for topic, payload, _ in msgs[1:]:
            self.assertTrue(topic.startswith("homeassistant/"))
            json.loads(payload)                       # payload JSON válido

    def test_review_no_publica(self):
        rep = review_report(cfg_ok())
        self.assertIn("REVISIÓN", rep)
        self.assertIn("no se ha publicado nada", rep)
        self.assertIn("NO PROBADO en HA", rep)

    def test_publish_sim(self):
        from sim_broker import SimBroker
        broker = SimBroker()
        msgs = discovery_plan(cfg_ok())
        publish_plan(msgs, broker.connect("test"))
        self.assertEqual(broker.retained("lazarillo/bridge/availability"), "online")
        self.assertEqual(len(broker.retained_topics()), len(msgs))

    def test_guardia_loopback(self):
        with self.assertRaises(ValueError):
            PahoLoopbackClient("192.168.1.10", 1883)  # nunca el broker de Nico
        with self.assertRaises(ValueError):
            PahoLoopbackClient("mqtt.ejemplo.com", 1883)


if __name__ == "__main__":
    unittest.main(verbosity=2)
