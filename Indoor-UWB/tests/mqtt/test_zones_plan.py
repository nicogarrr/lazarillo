#!/usr/bin/env python3
"""Plan de zonas: validación y localización. [simulado; geometría calculada]"""
import json
import unittest
from pathlib import Path
import _path  # noqa: F401
from zones_plan import validate_plan, zone_at

EJEMPLOS = Path(__file__).resolve().parents[2] / "mqtt" / "examples"


def plan(**extra):
    p = {"version": 1, "units": "m", "zones": [
        {"id": "a", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
        {"id": "b", "polygon": [[4, 0], [8, 0], [8, 4], [4, 4]]}]}
    p.update(extra)
    return p


class Validacion(unittest.TestCase):
    def test_ok_minimo(self):
        p = plan()
        self.assertIs(validate_plan(p), p)  # devuelve el mismo plan validado

    def test_version_y_unidades(self):
        with self.assertRaises(ValueError):
            validate_plan({"version": 2, "units": "m", "zones": plan()["zones"]})
        with self.assertRaises(ValueError):
            validate_plan({"version": 1, "units": "cm", "zones": plan()["zones"]})

    def test_ids_unicos_y_seguros(self):
        p = plan()
        p["zones"].append({"id": "a", "polygon": [[10, 10], [11, 10], [11, 11]]})
        with self.assertRaises(ValueError):
            validate_plan(p)
        for bad in ("", "con espacio", "con/barra", "con+mas", "x" * 65, 5):
            q = plan()
            q["zones"][0]["id"] = bad
            with self.assertRaises(ValueError, msg=repr(bad)):
                validate_plan(q)

    def test_poligonos_malos(self):
        base = plan()["zones"][0]
        for bad in ([[0, 0], [1, 0]],                       # <3 vértices
                    [[0, 0], [4, 0], [4, 4], [0, 0]],       # duplicado
                    [[0, 0], [4, 4], [0, 3], [4, 0]],       # auto-intersección
                    [[0, 0], [0, 0], [0, 0]],               # degenerado
                    [[0, 0], [4, 0], [4, float("nan")]],    # no finito
                    [[0, 0], [4, 0], [4, 501]],             # fuera de rango
                    [[0, 0, 0], [4, 0], [4, 4]]):           # 3D no vale
            q = plan()
            q["zones"][0] = dict(base, polygon=bad)
            with self.assertRaises(ValueError, msg=repr(bad)):
                validate_plan(q)

    def test_campos_opcionales(self):
        q = plan()
        q["zones"][0].update(kind="furniture", priority=1, inhibits_fall=True,
                             z_min=0.0, z_max=0.8, name="Cama")
        validate_plan(q)
        for malo in ({"kind": "nave"}, {"priority": 1.5}, {"priority": True},
                     {"inhibits_fall": "si"}, {"z_min": 0.8}, {"z_min": 1.0, "z_max": 0.5},
                     {"name": 7}):
            r = plan()
            r["zones"][0].update(malo)
            with self.assertRaises(ValueError, msg=repr(malo)):
                validate_plan(r)


class Localizacion(unittest.TestCase):
    def test_dentro_fuera_borde(self):
        p = validate_plan(plan())
        self.assertEqual(zone_at(p, 2, 2), "a")
        self.assertEqual(zone_at(p, 6, 2), "b")
        self.assertIsNone(zone_at(p, 4, 2))    # borde compartido
        self.assertIsNone(zone_at(p, 20, 2))   # fuera
        self.assertIsNone(zone_at(p, float("nan"), 2))

    def test_solape_sin_prioridad_es_none(self):
        p = plan()
        p["zones"].append({"id": "c", "polygon": [[1, 1], [3, 1], [3, 3], [1, 3]]})
        validate_plan(p)
        self.assertIsNone(zone_at(p, 2, 2))

    def test_prioridad_desempata_anidadas(self):
        p = plan()
        p["zones"].append({"id": "cama", "priority": 1,
                           "polygon": [[1, 1], [3, 1], [3, 3], [1, 3]]})
        validate_plan(p)
        self.assertEqual(zone_at(p, 2, 2), "cama")

    def test_franja_z(self):
        p = plan()
        p["zones"].append({"id": "cama", "priority": 1, "z_min": 0.0, "z_max": 0.8,
                           "polygon": [[1, 1], [3, 1], [3, 3], [1, 3]]})
        validate_plan(p)
        self.assertEqual(zone_at(p, 2, 2, 0.4), "cama")
        self.assertEqual(zone_at(p, 2, 2, 1.2), "a")   # de pie: habitación
        self.assertEqual(zone_at(p, 2, 2), "cama")     # sin z: no filtra

    def test_politica_unique_ignora_prioridad(self):
        """priority (default) y unique (estricto) son semánticas distintas."""
        p = plan()
        p["zones"].append({"id": "cama", "priority": 1,
                           "polygon": [[1, 1], [3, 1], [3, 3], [1, 3]]})
        validate_plan(p)
        self.assertEqual(zone_at(p, 2, 2), "cama")                    # gana priority
        self.assertEqual(zone_at(p, 2, 2, policy="priority"), "cama")
        self.assertIsNone(zone_at(p, 2, 2, policy="unique"))          # 2 candidatas -> UNKNOWN
        self.assertEqual(zone_at(p, 6, 2, policy="unique"), "b")      # única, sin solape

    def test_politica_invalida(self):
        with self.assertRaises(ValueError):
            zone_at(plan(), 2, 2, policy="otra")

    def test_borde_y_tangencia_no_cuentan(self):
        p = validate_plan(plan())
        self.assertIsNone(zone_at(p, 4, 2))          # borde compartido
        self.assertIsNone(zone_at(p, 4, 2, policy="unique"))
        p["zones"].append({"id": "tangente", "polygon": [[8, 0], [9, 0], [9, 1]]})
        validate_plan(p)
        self.assertIsNone(zone_at(p, 8, 2))          # fuera, tras la arista


class EjemplosReales(unittest.TestCase):
    """Los 3 usos del repo cargan y localizan. [simulado]"""
    def test_los_tres_escenarios(self):
        for f in ("zones_hogar_ha.json", "zones_ancianos.json", "zones_pista.json"):
            with open(EJEMPLOS / f) as fh:
                p = validate_plan(json.load(fh))
            self.assertGreaterEqual(len(p["zones"]), 3, f)

    def test_compatibilidad_scan_room(self):
        """Los fixtures de tools/scan-room deben validar aquí sin cambios."""
        sr = Path(__file__).resolve().parents[2] / "tools" / "scan-room" / "fixtures"
        for f in ("home.json", "court.json"):
            with open(sr / f) as fh:
                p = validate_plan(json.load(fh))
            self.assertTrue(p["zones"], f)


if __name__ == "__main__":
    unittest.main()
