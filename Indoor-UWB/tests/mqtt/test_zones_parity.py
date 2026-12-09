#!/usr/bin/env python3
"""Paridad de los tres consumidores del plano de zonas.

La semantica vive SOLO en mqtt/zones_core.py. Este test comprueba con las
MISMAS posiciones/zonas que:

- mqtt/zones_plan.zone_at (producto/HA/instalador),
- tools/scan-room/zones.Monitor (scan-room),
- eldercare/rules.ElderMonitor._raw_zone (reglas 2D),

devuelven lo mismo: borde excluido, solape sin prioridad -> UNKNOWN,
prioridad maxima desempata, y z_min/z_max solo filtra con z finita.
[SIMULADO; geometria calculada, sin hardware]
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT / "mqtt", ROOT / "tools" / "scan-room", ROOT / "eldercare"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from zones_plan import validate_plan, zone_at  # noqa: E402
import zones as scan_zones  # noqa: E402
import rules  # noqa: E402

PLAN = {
    "version": 1,
    "units": "m",
    "zones": [
        {"id": "room", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
        {"id": "bed", "priority": 1, "z_min": 0.0, "z_max": 0.8,
         "polygon": [[1, 1], [3, 1], [3, 3], [1, 3]]},
    ],
}
POSITIONS = [
    (2.0, 2.0),    # dentro de room y bed
    (0.5, 0.5),    # solo room
    (4.0, 2.0),    # borde compartido -> UNKNOWN
    (20.0, 2.0),   # fuera
]


def scan_zone(plan, x, y, z=None):
    value = scan_zones.Monitor(plan).step(0.0, x, y, z=z)["zone"]
    return None if value == "UNKNOWN" else value


def rules_zone(plan, x, y):
    return rules.ElderMonitor(plan)._raw_zone(x, y)


class Paridad(unittest.TestCase):
    def test_misma_posicion_sin_z(self):
        plan = validate_plan(PLAN)
        for x, y in POSITIONS:
            expected = zone_at(plan, x, y)
            self.assertEqual(scan_zone(plan, x, y), expected, (x, y))
            self.assertEqual(rules_zone(plan, x, y), expected, (x, y))

    def test_prioridad_y_franja_z(self):
        plan = validate_plan(PLAN)
        for z, expected in ((0.4, "bed"), (1.2, "room"), (None, "bed")):
            self.assertEqual(zone_at(plan, 2, 2, z), expected)
            self.assertEqual(scan_zone(plan, 2, 2, z), expected)
        # eldercare es 2D: sin z siempre aplica prioridad (no filtra altura)
        self.assertEqual(rules_zone(plan, 2, 2), "bed")

    def test_solape_sin_prioridad_unknown(self):
        plan = {"version": 1, "units": "m", "zones": [
            {"id": "a", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
            {"id": "b", "polygon": [[1, 1], [3, 1], [3, 3], [1, 3]]}]}
        validate_plan(plan)
        for consumer in (lambda: zone_at(plan, 2, 2),
                         lambda: scan_zone(plan, 2, 2),
                         lambda: rules_zone(plan, 2, 2)):
            self.assertIsNone(consumer())

    def test_validacion_unica(self):
        bad = {"version": 1, "units": "m", "zones": [
            {"id": "a", "polygon": [[0, 0], [4, 4], [0, 3], [4, 0]]}]}
        for validate in (validate_plan, scan_zones.validate,
                         rules.validate_plan):
            with self.assertRaises(ValueError):
                validate(bad)


if __name__ == "__main__":
    unittest.main()
