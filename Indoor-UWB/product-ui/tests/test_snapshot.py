#!/usr/bin/env python3
"""Contrato del snapshot de operación y fixture de la UI. [simulado]"""
import json
import unittest
from pathlib import Path
import _path  # noqa: F401
from snapshot import build_snapshot, validate_snapshot, health_of, SCHEMA
from occupancy import occupancy_from_tags, FRESH_S, STALE_S

FIXTURE = Path(__file__).resolve().parent.parent / "ui" / "demo_snapshot.json"


class Salud(unittest.TestCase):
    def test_health_of(self):
        self.assertEqual(health_of(None), "SIN_DATOS")
        self.assertEqual(health_of(0.5), "FRESCO")
        self.assertEqual(health_of(5.0), "VIEJO")
        self.assertEqual(health_of(60.0), "SIN_DATOS")
        with self.assertRaises(ValueError):
            health_of(-1)
        with self.assertRaises(ValueError):
            health_of(float("nan"))


class Contrato(unittest.TestCase):
    def test_build_ok(self):
        s = build_snapshot(evidence="SIMULADO", generated_at_s=10.0,
                           bridge_availability="online",
                           tags=[{"id": 1, "zone": "salon", "x": 1.0, "y": 2.0,
                                  "z": None, "fix_valid": True, "age_s": 0.5}],
                           zones=[{"id": "salon"}],
                           eldercare=[{"tag": 1, "state": "OK"}])
        self.assertEqual(s["schema"], SCHEMA)
        self.assertEqual(s["tags"][0]["health"], "FRESCO")
        self.assertEqual(s["zones"][0]["occupied"], True)
        self.assertEqual(s["zones"][0]["count"], 1)

    def test_ocupacion_expira_con_tag_ciego(self):
        # Auditoría del piloto: un tag SIN_DATOS NO confirma ocupación.
        s = build_snapshot(evidence="SIMULADO", generated_at_s=130.0,
                           bridge_availability="online",
                           tags=[{"id": 1, "zone": "salon", "fix_valid": True, "age_s": 0.0},
                                 {"id": 2, "zone": "cocina", "age_s": 130.0}],
                           zones=[{"id": "salon"}, {"id": "cocina"}, {"id": "bano"}])
        por_id = {z["id"]: z for z in s["zones"]}
        self.assertIs(por_id["salon"]["occupied"], True)    # confirmada
        self.assertIsNone(por_id["cocina"]["occupied"])     # UNKNOWN: stale, sin confirmar
        self.assertEqual(por_id["cocina"]["stale_count"], 1)
        self.assertEqual(por_id["cocina"]["count"], 0)
        self.assertIs(por_id["bano"]["occupied"], False)    # sin tags: libre

    def test_zones_derivadas_de_occupancy_from_tags(self):
        tags = [{"id": 1, "zone": "salon", "fix_valid": True, "age_s": 0.5},
                {"id": 2, "zone": "cocina", "fix_valid": True, "age_s": 130.0}]
        zonas = [{"id": "salon", "name": "Salón"}, {"id": "cocina"}]
        s = build_snapshot(evidence="SIMULADO", generated_at_s=130.0,
                           bridge_availability="online", tags=tags, zones=zonas,
                           fresh_s=FRESH_S, stale_s=STALE_S)
        der = occupancy_from_tags(tags, zonas, FRESH_S, STALE_S)
        for z in s["zones"]:
            for k in ("occupied", "count", "stale_count"):
                self.assertEqual(z[k], der[z["id"]][k], (z["id"], k))

    def test_invalid_fix_never_confirms_occupancy(self):
        s = build_snapshot(evidence="SIMULADO", generated_at_s=1, bridge_availability="online",
            tags=[{"id": 1, "zone": "room", "age_s": 0, "fix_valid": False}], zones=[{"id": "room"}])
        self.assertIsNone(s["zones"][0]["occupied"])
        self.assertEqual(s["zones"][0]["count"], 0)
        with self.assertRaises(ValueError):
            build_snapshot(evidence="SIMULADO", generated_at_s=1, bridge_availability="online", fresh_s=float("nan"))

    def test_rechazos(self):
        with self.assertRaises(ValueError):  # procedencia obligatoria y cerrada
            build_snapshot(evidence="mas o menos real", generated_at_s=1.0,
                           bridge_availability="online")
        with self.assertRaises(ValueError):  # NaN jamás llega a la UI
            build_snapshot(evidence="SIMULADO", generated_at_s=1.0,
                           bridge_availability="online",
                           tags=[{"id": 1, "x": float("nan")}])
        with self.assertRaises(ValueError):  # tags duplicados
            build_snapshot(evidence="SIMULADO", generated_at_s=1.0,
                           bridge_availability="online",
                           tags=[{"id": 1}, {"id": 1}])

    def test_fixture_ui_valido(self):
        snap = json.loads(FIXTURE.read_text(encoding="utf-8"))
        rebuild = validate_snapshot(snap)
        self.assertEqual(snap["evidence"], "SIMULADO")
        self.assertEqual([t["health"] for t in rebuild["tags"]],
                         [t["health"] for t in snap["tags"]])
        estados = {e["state"] for e in snap["eldercare"]}
        self.assertIn("AVISO", estados)     # quietud CON datos
        self.assertIn("NO_DATOS", estados)  # vacío de datos: distinto de quietud
        por_id = {z["id"]: z for z in snap["zones"]}
        self.assertIsNone(por_id["cocina"]["occupied"])  # tag ciego: sin confirmar
        self.assertIs(por_id["salon"]["occupied"], True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
