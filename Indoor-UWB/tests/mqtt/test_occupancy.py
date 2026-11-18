#!/usr/bin/env python3
"""Ocupación tri-estado: función pura + paridad bridge/snapshot. [simulado]"""
import json
import sys
import unittest
from pathlib import Path

import _path  # noqa: F401  (añade Indoor-UWB/mqtt)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "product-ui" / "ha"))

from occupancy import occupancy_from_tags, health_of, FRESH_S, STALE_S  # noqa: E402
from sim_broker import SimBroker  # noqa: E402
from bridge import Bridge  # noqa: E402
from snapshot import build_snapshot  # noqa: E402

PLAN = {"version": 1, "units": "m", "label": "SIMULADO", "zones": [
    {"id": "salon", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}]}
ZONAS = [{"id": "salon"}, {"id": "cocina"}]


def tag(tid, zone, age, fix=True):
    return {"id": tid, "zone": zone, "fix_valid": fix, "age_s": age}


def status(seq, x=2, y=2):
    return json.dumps({"tag_id": 1, "seq": seq, "fix_valid": True,
                       "position": {"x": x, "y": y, "z": None}})


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FuncionPura(unittest.TestCase):
    def test_triestado(self):
        o = occupancy_from_tags([
            tag(1, "salon", 0.0),                 # FRESCO: confirma
            tag(2, "salon", 5.0),                 # VIEJO: sigue confirmando
            tag(3, "cocina", 20.0),               # SIN_DATOS: ciego
            tag(4, "cocina", 0.0, fix=False),     # sin fix: ciego
            tag(5, "UNKNOWN", 0.0),               # no es ausencia de nadie
        ], ZONAS, FRESH_S, STALE_S)
        self.assertEqual(o["salon"], {"occupied": True, "count": 2, "stale_count": 0})
        self.assertEqual(o["cocina"], {"occupied": None, "count": 0, "stale_count": 2})
        self.assertEqual(health_of(5.0), "VIEJO")
        self.assertEqual(health_of(20.0), "SIN_DATOS")

    def test_sin_tags_es_false(self):
        o = occupancy_from_tags([], ZONAS, FRESH_S, STALE_S)
        self.assertIs(o["cocina"]["occupied"], False)
        self.assertEqual(o["cocina"]["stale_count"], 0)

    def test_ids_de_zona_ok(self):
        self.assertEqual(occupancy_from_tags([tag(1, "salon", 0)], ["salon"], 2, 10),
                         {"salon": {"occupied": True, "count": 1, "stale_count": 0}})

    def test_fail_closed(self):
        for kw in ({"fresh_s": float("nan"), "stale_s": 10},
                   {"fresh_s": 2, "stale_s": 1},
                   {"fresh_s": -1, "stale_s": 10}):
            with self.assertRaises(ValueError):
                occupancy_from_tags([], ZONAS, **kw)
        with self.assertRaises(ValueError):
            occupancy_from_tags([tag(1, "salon", -1)], ZONAS, 2, 10)
        with self.assertRaises(ValueError):
            occupancy_from_tags([], [{"id": "a"}, {"id": "a"}], 2, 10)


class ParidadBridgeSnapshot(unittest.TestCase):
    def test_tag_que_se_queda_ciego(self):
        """Mismo tag, misma edad: bridge y snapshot responden igual."""
        reloj = Reloj()
        broker = SimBroker()
        bridge = Bridge(PLAN, clock=reloj, fresh_s=2.0, stale_s=10.0)
        bridge.attach(broker.connect("puente"))
        fw = broker.connect("fw")
        fw.publish("uwb/tag/1/status", status(1))

        topic = "lazarillo/zone/salon/occupied"
        self.assertEqual(broker.retained(topic), "ON")
        vivo = json.loads(broker.retained("lazarillo/zone/salon/occupancy"))
        self.assertEqual((vivo["occupied"], vivo["count"], vivo["stale_count"]),
                         (True, 1, 0))

        snap_vivo = build_snapshot(
            evidence="SIMULADO", generated_at_s=0.0, bridge_availability="online",
            tags=[tag(1, "salon", 0.0)], zones=[{"id": "salon"}],
            fresh_s=2.0, stale_s=10.0)
        self.assertIs(snap_vivo["zones"][0]["occupied"], True)
        self.assertEqual(broker.retained(topic),
                         "ON" if snap_vivo["zones"][0]["occupied"] is True else "OFF")

        # El tag deja de enviar: solo avanza el reloj, no llega ningún mensaje.
        reloj.t = 20.0
        bridge.tick()
        self.assertEqual(broker.retained(topic), "OFF")
        ciego = json.loads(broker.retained("lazarillo/zone/salon/occupancy"))
        self.assertEqual((ciego["occupied"], ciego["count"], ciego["stale_count"]),
                         (None, 0, 1))

        snap_ciego = build_snapshot(
            evidence="SIMULADO", generated_at_s=20.0, bridge_availability="online",
            tags=[tag(1, "salon", 20.0)], zones=[{"id": "salon"}],
            fresh_s=2.0, stale_s=10.0)
        z = snap_ciego["zones"][0]
        self.assertIsNone(z["occupied"])       # UNKNOWN, NO 'persona ausente'
        self.assertEqual((z["count"], z["stale_count"]), (ciego["count"], ciego["stale_count"]))
        self.assertEqual(broker.retained(topic), "ON" if z["occupied"] is True else "OFF")

    def test_sin_fix_expira_igual_que_sin_datos(self):
        bridge = Bridge(PLAN, clock=Reloj(), fresh_s=2.0, stale_s=10.0)
        broker = SimBroker()
        bridge.attach(broker.connect("puente"))
        broker.connect("fw").publish(
            "uwb/tag/1/status",
            json.dumps({"tag_id": 1, "seq": 1, "fix_valid": False, "position": {}}))
        # Zona nunca ocupada: no se publica OFF (HA sigue 'unknown'); en
        # cualquier caso NO hay confirmación, igual que en el snapshot.
        self.assertIsNone(broker.retained("lazarillo/zone/salon/occupied"))
        snap = build_snapshot(
            evidence="SIMULADO", generated_at_s=0.0, bridge_availability="online",
            tags=[tag(1, "salon", 0.0, fix=False)], zones=[{"id": "salon"}],
            fresh_s=2.0, stale_s=10.0)
        self.assertIsNone(snap["zones"][0]["occupied"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
