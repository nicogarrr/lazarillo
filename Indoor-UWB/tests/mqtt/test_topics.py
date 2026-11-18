#!/usr/bin/env python3
"""Tópicos: builders, parseo y comodines MQTT. [simulado]"""
import unittest
import _path  # noqa: F401
from lazarillo_topics import (fw_status_topic, fw_diag_topic, parse_fw_status_topic,
    tag_state_topic, tag_zone_topic, zone_occupied_topic, zone_occupancy_topic,
    csi_activity_topic, parse_csi_activity_topic,
    discovery_topic, valid_publish_topic, valid_filter, topic_match,
    BRIDGE_AVAILABILITY, FW_STATUS_FILTER, CSI_ACTIVITY_FILTER, ALERTAS_TOPIC)


class Builders(unittest.TestCase):
    def test_fw_topics(self):
        self.assertEqual(fw_status_topic(3), "uwb/tag/3/status")
        self.assertEqual(fw_diag_topic(3), "uwb/tag/3/diag")

    def test_bridge_topics(self):
        self.assertEqual(tag_state_topic(1), "lazarillo/tag/1/state")
        self.assertEqual(tag_zone_topic(1), "lazarillo/tag/1/zone")
        self.assertEqual(zone_occupied_topic("salon"), "lazarillo/zone/salon/occupied")
        self.assertEqual(zone_occupancy_topic("salon"), "lazarillo/zone/salon/occupancy")

    def test_csi_y_alertas(self):
        self.assertEqual(CSI_ACTIVITY_FILTER, "lazarillo/csi/+/activity")
        self.assertEqual(ALERTAS_TOPIC, "lazarillo/alertas")
        self.assertEqual(csi_activity_topic("salon"), "lazarillo/csi/salon/activity")
        self.assertEqual(csi_activity_topic(7), "lazarillo/csi/7/activity")
        self.assertEqual(parse_csi_activity_topic("lazarillo/csi/salon/activity"), "salon")
        for bad in ("lazarillo/csi/salon/state", "uwb/tag/7/status", "",
                    "lazarillo/csi//activity", None, 5):
            self.assertIsNone(parse_csi_activity_topic(bad), bad)
        with self.assertRaises(ValueError):
            csi_activity_topic("con/barra")
        self.assertTrue(topic_match(CSI_ACTIVITY_FILTER,
                                    csi_activity_topic("salon")))

    def test_discovery_topic(self):
        self.assertEqual(discovery_topic("sensor", "lazarillo_tag1", "zone"),
                         "homeassistant/sensor/lazarillo_tag1/zone/config")
        self.assertEqual(discovery_topic("sensor", "n", "o", prefix="ha"), "ha/sensor/n/o/config")

    def test_parse_fw_status(self):
        self.assertEqual(parse_fw_status_topic("uwb/tag/7/status"), 7)
        for bad in ("uwb/tag/7/diag", "uwb/tag/x/status", "uwb/tag/7/status/extra",
                    "lazarillo/tag/7/state", "uwb/tag//status", ""):
            self.assertIsNone(parse_fw_status_topic(bad), bad)

    def test_filter_matches_real_firmware_topic(self):
        self.assertTrue(topic_match(FW_STATUS_FILTER, "uwb/tag/12/status"))


class Validacion(unittest.TestCase):
    def test_publish_topic(self):
        self.assertTrue(valid_publish_topic(BRIDGE_AVAILABILITY))
        for bad in ("", "a/+/b", "a/#", "/a", "a/", "a//b", None, 5):
            self.assertFalse(valid_publish_topic(bad), bad)

    def test_filter(self):
        for good in ("#", "a/#", "a/+", "+/+", "a/b"):
            self.assertTrue(valid_filter(good), good)
        for bad in ("", "a#", "a/#/b", "a/+b", "a/b#c"):
            self.assertFalse(valid_filter(bad), bad)


class Comodines(unittest.TestCase):
    """Casos de la semántica MQTT: '+' un nivel, '#' cero o más al final."""
    CASOS = [
        ("#", "a/b/c", True), ("a/#", "a", True), ("a/#", "a/b/c", True),
        ("a/+", "a/b", True), ("a/+", "a/b/c", False), ("a/+", "a", False),
        ("+/+", "a/b", True), ("a/b", "a/b", True), ("a/b", "a/c", False),
        ("a/+/c", "a/b/c", True), ("a/+/c", "a/b/d", False),
        ("uwb/tag/+/status", "uwb/tag/1/status", True),
        ("uwb/tag/+/status", "uwb/tag/1/diag", False),
        ("lazarillo/#", "lazarillo/bridge/availability", True),
        ("homeassistant/#", "homeassistant/sensor/n/o/config", True),
    ]
    def test_tabla(self):
        for filt, topic, want in self.CASOS:
            self.assertEqual(topic_match(filt, topic), want, (filt, topic))


if __name__ == "__main__":
    unittest.main()
