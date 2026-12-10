#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_player_zone_plan.py - guarda de los DOS caminos de get_player_zone.

El modulo ``movement_replay`` depende de pandas/matplotlib/sklearn, que no
siempre estan instalados en el runner (ver requirements-tests.txt). Para que
esta guarda sea SIEMPRE ejecutable con la stdlib se extrae por AST el codigo
REAL del metodo (y de la constante MQTT_ZONES_DIR) y se ejecuta aislado; el
plan v1 se carga del archivo real mqtt/zones_plan.py. No se copia la logica
ni se tocan goldens ni resultados numericos.

Uso: python3 host/test_player_zone_plan.py  (desde cualquier cwd).
"""
import ast
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # Indoor-UWB/
REPLAY = ROOT / "replay" / "movement_replay.py"
ZONES = ROOT / "mqtt" / "zones_plan.py"


def _extract_get_player_zone():
    """Extrae el metodo real y la constante de ruta, sin importar el modulo."""
    if not REPLAY.is_file():
        raise AssertionError("falta %s" % REPLAY)
    src = REPLAY.read_text(encoding="utf-8")
    tree = ast.parse(src)
    assigns, fn = [], None
    for node in tree.body:
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "MQTT_ZONES_DIR"
                        for t in node.targets)):
            assigns.append(node)
        if isinstance(node, ast.ClassDef) and node.name == "UWBHexagonReplaySystem":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "get_player_zone":
                    fn = item
    if not assigns or fn is None:
        raise AssertionError("no se encontro MQTT_ZONES_DIR / get_player_zone en %s" % REPLAY)
    ns = {"__file__": str(REPLAY), "os": os, "sys": sys}
    exec(compile(ast.Module(body=assigns + [fn], type_ignores=[]),
                 str(REPLAY), "exec"), ns)
    return ns["get_player_zone"], ns["MQTT_ZONES_DIR"]


def _load_zones_plan():
    """Carga el modulo real de zonas por ruta (no depende del PYTHONPATH)."""
    if not ZONES.is_file():
        raise AssertionError("falta %s" % ZONES)
    spec = importlib.util.spec_from_file_location("zones_plan", str(ZONES))
    mod = importlib.util.module_from_spec(spec)
    previous = sys.modules.get("zones_plan")
    sys.modules["zones_plan"] = mod
    spec.loader.exec_module(mod)
    return mod, previous


PLAN = {
    "version": 1,
    "units": "m",
    "label": "plano de prueba",
    "zones": [
        {"id": "salon", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
        {"id": "cocina", "polygon": [[4, 0], [8, 0], [8, 4], [4, 4]]},
    ],
}


def main():
    get_zone, zones_dir = _extract_get_player_zone()
    zp, previous = _load_zones_plan()
    try:
        assert Path(zones_dir).resolve() == (ROOT / "mqtt").resolve(), zones_dir
        zp.validate_plan(PLAN)  # es un plan v1 de verdad, no un dict inventado

        # --- camino 1: sin plan, EXACTAMENTE el comportamiento historico ---
        legacy = [((5, 6), "NORTH ZONE"),     # y >= 5.5
                  ((5, 1), "SOUTH ZONE"),     # y <= 1.8
                  ((9, 3), "EAST ZONE"),      # x >= 4
                  ((1, 3), "WEST ZONE"),      # x <= 2
                  ((3, 3), "CENTER ZONE"),    # 2..4 x 1.8..5.5
                  ((12, 3), "OUTSIDE THE AREA")]
        for (x, y), expected in legacy:
            got = get_zone(object(), x, y)             # ``plan`` omitido
            assert got == expected, ("legacy", x, y, got, expected)
            got = get_zone(object(), x, y, None)       # explicito None
            assert got == expected, ("legacy None", x, y, got, expected)
        print("PASS  camino legacy (plan=None): %s" % ", ".join(e for _, e in legacy))

        # --- camino 2: con plan v1, delega en zone_at ---
        cases = [((1, 1), "salon"), ((6, 1), "cocina"),
                 ((9, 9), None), ((4, 2), None)]  # (4,2) esta en el borde
        for (x, y), expected in cases:
            got = get_zone(object(), x, y, PLAN)
            assert got == expected, ("plan", x, y, got, expected)
            assert got == zp.zone_at(PLAN, x, y), ("no uso zone_at", x, y)
        # Mismo punto, decisiones distintas: el plan NO altera el camino legacy.
        assert get_zone(object(), 1, 1) == "SOUTH ZONE"  # y<=1.8 manda antes que x<=2
        assert get_zone(object(), 1, 1, PLAN) == "salon"
        print("PASS  camino plan v1: ids de zona / None fuera y en borde (zone_at)")
        print("PLAYER ZONE TEST: ALL PASS")
    finally:
        if previous is None:
            sys.modules.pop("zones_plan", None)
        else:
            sys.modules["zones_plan"] = previous


if __name__ == "__main__":
    main()
