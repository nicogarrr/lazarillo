#!/usr/bin/env python3
"""Contrato del snapshot de operación y fixture de la UI. [simulado]"""
import json
import unittest
from pathlib import Path
import _path  # noqa: F401
from snapshot import build_snapshot, validate_snapshot, health_of, SCHEMA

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
                           zones=[{"id": "salon", "occupied": True, "count": 1}],
                           eldercare=[{"tag": 1, "state": "OK"}])
        self.assertEqual(s["schema"], SCHEMA)
        self.assertEqual(s["tags"][0]["health"], "FRESCO")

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
        snap = json.loads(FIXTURE.read_text())
        rebuild = validate_snapshot(snap)
        self.assertEqual(snap["evidence"], "SIMULADO")
        self.assertEqual([t["health"] for t in rebuild["tags"]],
                         [t["health"] for t in snap["tags"]])
        estados = {e["state"] for e in snap["eldercare"]}
        self.assertIn("AVISO", estados)     # quietud CON datos
        self.assertIn("NO_DATOS", estados)  # vacío de datos: distinto de quietud


if __name__ == "__main__":
    unittest.main(verbosity=2)
