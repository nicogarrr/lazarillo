#!/usr/bin/env python3
"""Discovery de HA: forma de tópicos y payloads. [simulado; claves leídas de la doc de HA]"""
import json
import re
import unittest
import _path  # noqa: F401
from ha_discovery import tag_discovery, zone_discovery, plan_discovery, dumps
from lazarillo_topics import (BRIDGE_AVAILABILITY, valid_publish_topic,
    tag_state_topic, tag_zone_topic, zone_occupied_topic, zone_occupancy_topic)

PLAN = {"version": 1, "units": "m", "zones": [
    {"id": "salon", "name": "Salón", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
    {"id": "bano", "polygon": [[4, 0], [6, 0], [6, 4], [4, 4]]}]}
DISCO_RE = re.compile(r"^homeassistant/(sensor|binary_sensor)/[A-Za-z0-9_]+/[A-Za-z0-9_]+/config$")


class Forma(unittest.TestCase):
    def test_tag_discovery(self):
        msgs = tag_discovery(1)
        self.assertEqual(len(msgs), 4)  # x, y, z, zona
        uids = set()
        for topic, payload in msgs:
            self.assertRegex(topic, DISCO_RE)
            self.assertTrue(valid_publish_topic(topic))
            self.assertNotIn(payload["unique_id"], uids)
            uids.add(payload["unique_id"])
            self.assertEqual(payload["availability_topic"], BRIDGE_AVAILABILITY)
            self.assertEqual(payload["device"]["identifiers"], ["lazarillo_tag_1"])
            json.dumps(payload)  # serializable
        by_obj = {t.split("/")[-2]: p for t, p in msgs}
        self.assertEqual(by_obj["position_x"]["state_topic"], tag_state_topic(1))
        self.assertEqual(by_obj["position_x"]["value_template"], "{{ value_json.x }}")
        self.assertEqual(by_obj["position_x"]["unit_of_measurement"], "m")
        self.assertEqual(by_obj["zone"]["state_topic"], tag_zone_topic(1))
        self.assertNotIn("value_template", by_obj["zone"])  # texto plano (id de zona)

    def test_zone_discovery(self):
        msgs = zone_discovery("salon", "Salón")
        self.assertEqual(len(msgs), 2)
        by_obj = {t.split("/")[-2]: p for t, p in msgs}
        occ = by_obj["occupied"]
        self.assertEqual(occ["state_topic"], zone_occupied_topic("salon"))
        self.assertEqual((occ["payload_on"], occ["payload_off"]), ("ON", "OFF"))
        self.assertEqual(occ["device_class"], "occupancy")
        cnt = by_obj["tag_count"]
        self.assertEqual(cnt["state_topic"], zone_occupancy_topic("salon"))
        self.assertEqual(cnt["value_template"], "{{ value_json.count }}")
        self.assertEqual(cnt["json_attributes_topic"], zone_occupancy_topic("salon"))

    def test_plan_discovery_cubre_todas_las_zonas(self):
        msgs = plan_discovery(PLAN)
        self.assertEqual(len(msgs), 4)  # 2 zonas x 2 entidades
        self.assertTrue(any("salon" in t for t, _ in msgs))
        self.assertTrue(any("bano" in t for t, _ in msgs))

    def test_prefix_personalizado(self):
        topic, _ = tag_discovery(2, prefix="ha")[0]
        self.assertTrue(topic.startswith("ha/sensor/"))

    def test_sin_entidades_sin_fuente(self):
        """Lección RuView 'Not announced': ni caída ni vitales ni pose aquí."""
        for topic, payload in plan_discovery(PLAN) + tag_discovery(1):
            self.assertNotIn("event", topic)  # la caída la anunciará su módulo
            for prohibido in ("fall", "heart", "breath", "pose"):
                self.assertNotIn(prohibido, payload["unique_id"])

    def test_dumps_estable(self):
        self.assertEqual(dumps({"b": 1, "a": 2}), '{"a": 2, "b": 1}')


if __name__ == "__main__":
    unittest.main()
