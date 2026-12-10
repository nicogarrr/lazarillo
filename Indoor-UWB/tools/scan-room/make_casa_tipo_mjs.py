#!/usr/bin/env python3
"""Genera casa_tipo.mjs desde tests/sim/houses/layouts/es_t3_88.json.

Reproducible: `python3 make_casa_tipo_mjs.py`. La geometría es la tipología
CC0-1.0 del túnel de viento (NO una vivienda real); ver
tests/sim/houses/ATTRIBUTION.md. Solo se exportan los campos que el visor
renderiza; materiales, grosores y mobiliario detallado se quedan en el JSON.
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent.parent / "tests" / "sim" / "houses" / "layouts" / "es_t3_88.json"
OUT = HERE / "casa_tipo.mjs"

d = json.loads(SRC.read_text())
casa = {
    "id": d["id"],
    "area_m2": d["area_m2"],
    "bounds": d["bounds"],
    "ceiling_m": d["ceiling_m"],
    "license": d["source"]["license"],
    "walls": [{"id": w["id"], "a": w["a"], "b": w["b"], "h": w["h"],
               "exterior": w.get("exterior", False)} for w in d["walls"]],
    "doors": [{"id": x["id"], "wall": x["wall"], "at": x["at"],
               "w": x["w"], "h": x["h"]} for x in d["doors"]],
    "zones": [{"id": z["id"], "kind": z["kind"], "polygon": z["polygon"]}
              for z in d["zones"]],
    "anchors": [{"id": a["id"], "pos": a["pos"], "mount": a["mount"]}
                for a in d["anchors"]],
    "furniture": [{"id": f["id"], "polygon": f["polygon"], "h": f["h"]}
                  for f in d["furniture"]],
}
OUT.write_text(
    "// GENERADO por make_casa_tipo_mjs.py desde tests/sim/houses/layouts/es_t3_88.json\n"
    "// Tipologia CC0-1.0 del tunel de viento: NO es una vivienda real\n"
    "// (tests/sim/houses/ATTRIBUTION.md). Edita el JSON y regenera, no este archivo.\n"
    "export const CASA = " + json.dumps(casa, separators=(",", ":")) + ";\n")
print(f"OK {OUT.name}: {len(casa['walls'])} muros, {len(casa['zones'])} zonas, "
      f"{len(casa['anchors'])} anclas, {len(casa['furniture'])} muebles")
