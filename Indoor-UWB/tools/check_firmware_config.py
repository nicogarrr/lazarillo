#!/usr/bin/env python3
"""Verifica que la geometria/calibracion del sketch UWB y un JSON coinciden.

Sin Arduino ni hardware: parsea el texto del sketch (``anchorsPos``,
``ANCHOR_BIAS_M``, ``NUM_ANCHORS``, ``ID_PONG``) y un JSON de producto /
instalador / layout. Falla si:

- el numero de anclas no coincide,
- ``ID_PONG`` no es unico o no coincide con los IDs del JSON,
- la fila i de ``anchorsPos`` no coincide con el ancla ``ID_PONG[i]``,
- ``ANCHOR_BIAS_M`` no tiene exactamente ``NUM_ANCHORS`` entradas,
- el JSON trae ``anchor_bias_m`` con longitudes/orden/valores distintos,
- el JSON trae un orden explicito (``id_pong``/``anchor_ids``) distinto.

INDICE INTERNO documentado: ``ANCHOR_BIAS_M`` se indexa por posicion
0-based del array (``ii``), la misma fila que ``anchorsPos[ii]`` y
``ID_PONG[ii]``; no por el ID fisico. Con IDs 1..6, el ancla 3 usa [2].

No inventa calibracion: solo compara lo que ya esta escrito. Uso:

    python3 tools/check_firmware_config.py \
        --sketch firmware/tag/uwb_tag/uwb_tag.ino \
        --config /ruta/config.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

TOL_M = 1e-3


def _strip_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _number(token, label):
    token = token.strip()
    if token.endswith(("f", "F")):
        token = token[:-1]
    try:
        value = float(token)
    except ValueError:
        raise ValueError("%s: no es un numero: %r" % (label, token))
    if not math.isfinite(value):
        raise ValueError("%s: no finito: %r" % (label, token))
    return value


def _integer(token, label):
    value = _number(token, label)
    if not value.is_integer():
        raise ValueError("%s: se requiere entero, recibido %r" % (label, token))
    return int(value)


def _braced(text, start):
    """Devuelve (contenido, fin) del bloque {...} que empieza en text[start]."""
    if start >= len(text) or text[start] != "{":
        raise ValueError("se esperaba '{'")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
    raise ValueError("bloque sin cerrar")


def _array(text, name):
    """Localiza NAME[dim]... = {...}; devuelve (dims, contenido)."""
    match = re.search(r"\b%s\s*((?:\[[^\]]*\]\s*)+)=\s*\{" % re.escape(name), text)
    if not match:
        raise ValueError("no se encontro el array %s[...] = {...}" % name)
    dims = [d.strip() for d in re.findall(r"\[([^\]]*)\]", match.group(1))]
    body, _ = _braced(text, match.end() - 1)
    return dims, body


def _dim_value(expr, num_anchors):
    expr = expr.strip()
    if expr == "NUM_ANCHORS":
        return num_anchors
    return _integer(expr, "dimension")


def parse_sketch(path):
    text = _strip_comments(Path(path).read_text(encoding="utf-8"))
    match = re.search(r"#\s*define\s+NUM_ANCHORS\s+(\d+)", text)
    if not match:
        raise ValueError("falta #define NUM_ANCHORS")
    num_anchors = int(match.group(1))
    if num_anchors <= 0:
        raise ValueError("NUM_ANCHORS debe ser > 0")

    dims, ids_body = _array(text, "ID_PONG")
    if [d for d in dims] != ["NUM_ANCHORS"]:
        raise ValueError("ID_PONG debe declararse [NUM_ANCHORS]")
    ids = [_integer(t, "ID_PONG") for t in ids_body.split(",") if t.strip()]
    if len(ids) != num_anchors:
        raise ValueError("ID_PONG tiene %d valores, NUM_ANCHORS=%d"
                         % (len(ids), num_anchors))
    if len(set(ids)) != len(ids):
        raise ValueError("ID_PONG contiene IDs duplicados: %r" % (ids,))

    # El default de fabrica vive en anchorsPosDefault (sketch con config de
    # casa en runtime); sketches antiguos lo tienen como anchorsPos const.
    try:
        pos_dims, pos_body = _array(text, "anchorsPosDefault")
    except ValueError:
        pos_dims, pos_body = _array(text, "anchorsPos")
    if [d for d in pos_dims] != ["NUM_ANCHORS", "3"]:
        raise ValueError("anchorsPos debe declararse [NUM_ANCHORS][3], recibido %r"
                         % (pos_dims,))
    rows = re.findall(r"\{([^{}]*)\}", pos_body)
    if len(rows) != num_anchors:
        raise ValueError("anchorsPos tiene %d filas, NUM_ANCHORS=%d"
                         % (len(rows), num_anchors))
    anchors = []
    for i, row in enumerate(rows):
        values = [_number(t, "anchorsPos[%d]" % i) for t in row.split(",") if t.strip()]
        if len(values) != 3:
            raise ValueError("anchorsPos[%d] tiene %d valores (3 requeridos)"
                             % (i, len(values)))
        anchors.append(values)

    bias_dims, bias_body = _array(text, "ANCHOR_BIAS_M")
    if len(bias_dims) != 1:
        raise ValueError("ANCHOR_BIAS_M debe ser un array 1-D")
    declared = _dim_value(bias_dims[0], num_anchors)
    if declared != num_anchors:
        raise ValueError("ANCHOR_BIAS_M se declara [%s]=%d, NUM_ANCHORS=%d"
                         % (bias_dims[0], declared, num_anchors))
    bias = [_number(t, "ANCHOR_BIAS_M") for t in bias_body.split(",") if t.strip()]
    if len(bias) != num_anchors:
        raise ValueError("ANCHOR_BIAS_M tiene %d entradas, NUM_ANCHORS=%d"
                         % (len(bias), num_anchors))

    return {"num_anchors": num_anchors, "ids": ids, "anchors": anchors,
            "anchor_bias_m": bias}


def _anchor_from_dict(value, key):
    if isinstance(value, dict):
        if "pos" in value:
            pos = value["pos"]
        elif all(k in value for k in ("x", "y", "z")):
            pos = [value["x"], value["y"], value["z"]]
        else:
            raise ValueError("ancla %r: falta pos o x/y/z" % (key,))
    else:
        pos = value
    if not isinstance(pos, (list, tuple)) or len(pos) != 3:
        raise ValueError("ancla %r: posicion [x,y,z] requerida" % (key,))
    return [_number(str(v), "ancla %r" % (key,)) for v in pos]


def parse_config(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    explicit_ids = None
    bias = None
    anchors = {}

    def take_ids(source):
        for key in ("id_pong", "anchor_ids", "ids"):
            if key in source:
                value = source[key]
                if not isinstance(value, list):
                    raise ValueError("%s debe ser una lista" % key)
                return [_integer(str(v), key) for v in value]
        return None

    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict) and "anchors_m" in data:
        explicit_ids = take_ids(data)
        raw = data["anchors_m"]
        if not isinstance(raw, dict):
            raise ValueError("anchors_m debe ser un objeto id->[x,y,z]")
        for key, value in raw.items():
            anchors[str(key)] = _anchor_from_dict(value, key)
        bias = data.get("anchor_bias_m")
        rows = None
    elif isinstance(data, dict) and "anchors" in data:
        explicit_ids = take_ids(data)
        raw = data["anchors"]
        if isinstance(raw, dict):
            rows = None
            for key, value in raw.items():
                anchors[str(key)] = _anchor_from_dict(value, key)
        elif isinstance(raw, list):
            rows = raw
        else:
            raise ValueError("anchors debe ser lista u objeto")
        bias = data.get("anchor_bias_m")
    else:
        raise ValueError("JSON no contiene anchors_m/anchors")

    if rows is not None:
        list_ids = []
        for i, row in enumerate(rows):
            if not isinstance(row, dict) or "id" not in row:
                raise ValueError("ancla[%d]: objeto con id requerido" % i)
            list_ids.append(_integer(str(row["id"]), "ancla[%d].id" % i))
            anchors[str(row["id"])] = _anchor_from_dict(row, row["id"])
        if explicit_ids is None:
            explicit_ids = list_ids  # a list has meaningful order: enforce it
        if bias is None and isinstance(data, dict):
            bias = data.get("anchor_bias_m")

    if not anchors:
        raise ValueError("JSON sin anclas")
    return {"explicit_ids": explicit_ids, "anchors": anchors, "bias": bias}


def check(sketch_path, config_path, tol_m=TOL_M):
    errors = []
    try:
        sketch = parse_sketch(sketch_path)
    except (OSError, ValueError) as exc:
        return ["sketch: %s" % exc]
    try:
        config = parse_config(config_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return ["config: %s" % exc]

    ids = sketch["ids"]
    if config["explicit_ids"] is not None and config["explicit_ids"] != ids:
        errors.append("orden/IDs explicitos del JSON %r != ID_PONG %r"
                      % (config["explicit_ids"], ids))
    expected = {str(i) for i in ids}
    actual = set(config["anchors"])
    if actual != expected:
        errors.append("IDs del JSON %r != ID_PONG %r"
                      % (sorted(actual), sorted(expected)))
    for i, anchor_id in enumerate(ids):
        pos = config["anchors"].get(str(anchor_id))
        if pos is None:
            continue
        sketch_pos = sketch["anchors"][i]
        for axis, (a, b) in enumerate(zip(sketch_pos, pos)):
            if abs(a - b) > tol_m:
                errors.append(
                    "geometria ancla ID %d fila %d eje %s: sketch=%.6f config=%.6f (>%.3g m)"
                    % (anchor_id, i, "xyz"[axis], a, b, tol_m))

    bias = config["bias"]
    if bias is not None:
        if isinstance(bias, dict):
            if set(str(k) for k in bias) != expected:
                errors.append("anchor_bias_m: IDs %r != ID_PONG %r"
                              % (sorted(str(k) for k in bias), sorted(expected)))
            values = [bias.get(str(i), bias.get(i)) for i in ids]
            values = [None if v is None else _number(str(v), "anchor_bias_m")
                      for v in values]
        elif isinstance(bias, list):
            if len(bias) != sketch["num_anchors"]:
                errors.append("anchor_bias_m: %d entradas != NUM_ANCHORS=%d"
                              % (len(bias), sketch["num_anchors"]))
            values = [_number(str(v), "anchor_bias_m") for v in bias]
        else:
            errors.append("anchor_bias_m debe ser lista u objeto ID->valor")
            values = None
        if values is not None:
            for i, value in enumerate(values[:sketch["num_anchors"]]):
                if value is None:
                    continue
                if abs(value - sketch["anchor_bias_m"][i]) > tol_m:
                    errors.append(
                        "anchor_bias_m[%d] (ID %d): sketch=%.6f config=%.6f"
                        % (i, ids[i], sketch["anchor_bias_m"][i], value))
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Comprueba sketch UWB vs JSON de configuracion (sin hardware)")
    parser.add_argument("--sketch", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--tolerance-m", type=float, default=TOL_M)
    parser.add_argument("--json", action="store_true", help="salida JSON")
    args = parser.parse_args(argv)
    errors = check(args.sketch, args.config, tol_m=args.tolerance_m)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    elif errors:
        print("FAIL: sketch y config NO coinciden", file=sys.stderr)
        for error in errors:
            print("  - " + error, file=sys.stderr)
    else:
        print("OK: sketch y config coinciden (geometria, orden y longitudes)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
