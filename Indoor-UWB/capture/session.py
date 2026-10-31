#!/usr/bin/env python3
"""session.py - formato y validador de sesiones de captura con verdad de terreno.

Una sesion es un DIRECTORIO con tres ficheros:

  session.json   metadatos: marco, anclas levantadas (survey), tag, firmware,
                 origen de las muestras y declaracion del operador.
  samples.jsonl  una muestra UWB por linea (JSON): t, tag_id, seq, boot_id,
                 xyz_m opcional (si hay fix) y distancias/telemetria por ancla.
  truth.jsonl    verdad de terreno muestreada: t, xyz_m, source, tolerance_m.
                 La fuente debe ser EXTERNA al solver (cinta, levantamiento,
                 mocap, vision externa). "solver"/"uwb" como verdad se RECHAZA:
                 seria comparar el sistema consigo mismo.

Comandos:
  validate DIR   dos veredictos separados, como scripts/capture_session.py:
      FORMATO    : ficheros bien formados (esquema, finitos, monotonia...).
      EVIDENCIA  : lo sostenible sobre el origen fisico. Este script NO prueba
                   hardware: comprueba que la declaracion existe, que la verdad
                   tiene fuente externa y que los metadatos hardware estan.
  init DIR       escribe plantillas con campos "TODO" (validate las rechaza).

Codigos de salida de validate: 0 formato valido y evidencia sostenida;
  1 formato invalido; 2 formato valido pero evidencia NO sostenida.

Sin dependencias externas (stdlib). Nada aqui ejecuta hardware ni certifica
precision: etiqueta MEDIDO/SIMULADO/SUPUESTO/NO PROBADO segun lo declarado.
"""
import argparse, json, math, os, sys
from datetime import datetime

FORMAT_VERSION = "lazarillo-capture/1"
TRUTH_SOURCES = ("tape", "survey", "mocap", "external_vision", "other_external")
TRUTH_FORBIDDEN = ("solver", "uwb", "self", "fusion", "kalman")
SAMPLES_ORIGINS = ("hardware", "simulator", "replay", "unknown")
CONDITIONS = ("los", "nlos", "mixed", "unknown")
SCENARIOS = ("static", "waypoints", "free")
MAX_RANGE_M = 100.0

SESSION_TEMPLATE = {
    "format_version": FORMAT_VERSION,
    "session_id": "TODO",
    "started_at": "TODO",
    "operator": {"declares_real_hardware": False, "name": "TODO"},
    "hardware": {"board": "TODO", "chip_revision": "TODO",
                 "firmware_sha": "TODO", "filter_version": "TODO"},
    "frame": {"id": "TODO", "units": "m", "description": "TODO"},
    "anchors": [{"id": "1", "xyz_m": ["TODO", "TODO", "TODO"],
                 "source": "tape", "tolerance_m": 0.02}],
    "tags": [{"id": "1"}],
    "scenario": "static",
    "condition": "los",
    "samples_origin": "unknown",
    "room": "TODO",
    "notes": "",
}


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _parse_t(v):
    """ISO 8601 con zona -> segundos epoch (float). None si invalido."""
    if not isinstance(v, str):
        return None
    try:
        dt = datetime.fromisoformat(v.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None  # exigimos zona horaria explicita
    return dt.timestamp()


def _load_jsonl(path, bad, what):
    rows = []
    if not os.path.isfile(path):
        bad.append(f"falta {what} ({os.path.basename(path)})")
        return rows
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError as e:
                bad.append(f"{what} linea {ln}: JSON invalido ({e})")
                continue
            if not isinstance(obj, dict):
                bad.append(f"{what} linea {ln}: no es un objeto JSON")
                continue
            rows.append((ln, obj))
    return rows


def validate_session_json(meta, bad, warn):
    if meta.get("format_version") != FORMAT_VERSION:
        bad.append(f"format_version debe ser {FORMAT_VERSION!r}")
    sid = meta.get("session_id")
    if not isinstance(sid, str) or not sid.strip() or sid == "TODO":
        bad.append("session_id vacio o TODO")
    if _parse_t(meta.get("started_at")) is None:
        bad.append("started_at debe ser ISO 8601 con zona horaria")
    op = meta.get("operator") or {}
    if not isinstance(op.get("declares_real_hardware"), bool):
        bad.append("operator.declares_real_hardware debe ser booleano")
    hw = meta.get("hardware") or {}
    for k in ("board", "chip_revision", "firmware_sha"):
        if not isinstance(hw.get(k), str) or not hw.get(k).strip() or hw.get(k) == "TODO":
            bad.append(f"hardware.{k} vacio o TODO")
    frame = meta.get("frame") or {}
    if frame.get("units") != "m":
        bad.append("frame.units debe ser 'm'")
    if not isinstance(frame.get("id"), str) or frame.get("id") in ("", "TODO"):
        bad.append("frame.id vacio o TODO")
    anchors = meta.get("anchors")
    if not isinstance(anchors, list) or not anchors:
        bad.append("anchors debe ser lista no vacia")
        anchors = []
    seen = set()
    for i, a in enumerate(anchors):
        aid = str((a or {}).get("id", ""))
        if not aid or aid == "TODO":
            bad.append(f"anchors[{i}].id vacio o TODO")
        if aid in seen:
            bad.append(f"anchors[{i}].id duplicado {aid!r}")
        seen.add(aid)
        xyz = (a or {}).get("xyz_m")
        if not (isinstance(xyz, list) and len(xyz) == 3 and all(_finite(v) for v in xyz)):
            bad.append(f"anchors[{i}].xyz_m debe ser [x,y,z] finitos")
        if (a or {}).get("source") not in TRUTH_SOURCES:
            bad.append(f"anchors[{i}].source debe ser una de {TRUTH_SOURCES}")
        if not _finite((a or {}).get("tolerance_m")) or (a or {}).get("tolerance_m") <= 0:
            bad.append(f"anchors[{i}].tolerance_m debe ser > 0")
    if meta.get("scenario") not in SCENARIOS:
        bad.append(f"scenario debe ser una de {SCENARIOS}")
    if meta.get("condition") not in CONDITIONS:
        bad.append(f"condition debe ser una de {CONDITIONS}")
    if meta.get("samples_origin") not in SAMPLES_ORIGINS:
        bad.append(f"samples_origin debe ser una de {SAMPLES_ORIGINS}")
    tags = meta.get("tags")
    if not isinstance(tags, list) or not tags:
        bad.append("tags debe ser lista no vacia")
        tags = []
    tag_ids = set()
    for i, t in enumerate(tags):
        tid = str((t or {}).get("id", ""))
        if not tid:
            bad.append(f"tags[{i}].id vacio")
        tag_ids.add(tid)
    if not hw.get("filter_version") or hw.get("filter_version") == "TODO":
        warn.append("hardware.filter_version desconocido: no se puede repetir la cadena de filtrado")
    return seen, tag_ids


def validate_samples(path, anchor_ids, tag_ids, bad, warn):
    rows = _load_jsonl(path, bad, "samples.jsonl")
    if not rows:
        bad.append("samples.jsonl vacio")
        return 0
    prev_t = None
    n_fix = 0
    for ln, s in rows:
        t = _parse_t(s.get("t"))
        if t is None:
            bad.append(f"samples linea {ln}: t debe ser ISO 8601 con zona")
        elif prev_t is not None and t < prev_t:
            bad.append(f"samples linea {ln}: t no monotonico")
        prev_t = t if t is not None else prev_t
        tid = str(s.get("tag_id", ""))
        if not tid:
            bad.append(f"samples linea {ln}: tag_id vacio")
        elif tag_ids and tid not in tag_ids:
            bad.append(f"samples linea {ln}: tag_id {tid!r} no declarado en session.json")
        for k in ("seq", "boot_id"):
            v = s.get(k)
            if not isinstance(v, int) or isinstance(v, bool):
                bad.append(f"samples linea {ln}: {k} debe ser entero")
        if "t_device_ms" in s and not _finite(s.get("t_device_ms")):
            bad.append(f"samples linea {ln}: t_device_ms no finito")
        xyz = s.get("xyz_m")
        if xyz is not None:
            if not (isinstance(xyz, list) and len(xyz) == 3 and all(_finite(v) for v in xyz)):
                bad.append(f"samples linea {ln}: xyz_m debe ser [x,y,z] finitos")
            else:
                n_fix += 1
        anchors = s.get("anchors")
        if anchors is not None:
            if not isinstance(anchors, dict):
                bad.append(f"samples linea {ln}: anchors debe ser objeto")
                continue
            for aid, m in anchors.items():
                if anchor_ids and str(aid) not in anchor_ids:
                    bad.append(f"samples linea {ln}: ancla {aid!r} no declarada en session.json")
                if not isinstance(m, dict):
                    bad.append(f"samples linea {ln}: anchors[{aid}] debe ser objeto")
                    continue
                for k in ("dist_m", "raw_m"):
                    if k in m and (not _finite(m[k]) or not (0.0 <= m[k] <= MAX_RANGE_M)):
                        bad.append(f"samples linea {ln}: anchors[{aid}].{k} fuera de [0,{MAX_RANGE_M}]")
                for k in ("rssi_dbm", "fp_dbm"):
                    if k in m and (not _finite(m[k]) or not (-130.0 <= m[k] <= 0.0)):
                        bad.append(f"samples linea {ln}: anchors[{aid}].{k} fuera de [-130,0] dBm")
                if "nlos" in m and m["nlos"] not in (0, 1, True, False):
                    bad.append(f"samples linea {ln}: anchors[{aid}].nlos debe ser 0/1")
    if not any("raw_m" in (m or {}) for _, s in rows for m in (s.get("anchors") or {}).values()):
        warn.append("sin rango crudo (raw_m): no se separa ruido crudo del efecto del filtro")
    return n_fix


def validate_truth(path, bad, warn):
    rows = _load_jsonl(path, bad, "truth.jsonl")
    if not rows:
        bad.append("truth.jsonl vacio")
        return 0
    prev_t = None
    n = 0
    for ln, s in rows:
        t = _parse_t(s.get("t"))
        if t is None:
            bad.append(f"truth linea {ln}: t debe ser ISO 8601 con zona")
        elif prev_t is not None and t < prev_t:
            bad.append(f"truth linea {ln}: t no monotonico")
        prev_t = t if t is not None else prev_t
        xyz = s.get("xyz_m")
        if not (isinstance(xyz, list) and len(xyz) == 3 and all(_finite(v) for v in xyz)):
            bad.append(f"truth linea {ln}: xyz_m debe ser [x,y,z] finitos")
        src = s.get("source")
        if isinstance(src, str) and src.strip().lower() in TRUTH_FORBIDDEN:
            bad.append(f"truth linea {ln}: fuente {src!r} PROHIBIDA (la verdad no puede salir del propio sistema)")
        elif src not in TRUTH_SOURCES:
            bad.append(f"truth linea {ln}: source debe ser una de {TRUTH_SOURCES}")
        if not _finite(s.get("tolerance_m")) or s.get("tolerance_m") <= 0:
            bad.append(f"truth linea {ln}: tolerance_m debe ser > 0")
        if "condition" in s and s["condition"] not in CONDITIONS:
            bad.append(f"truth linea {ln}: condition debe ser una de {CONDITIONS}")
        n += 1
    if n and n < 2:
        warn.append("un solo punto de verdad: sin interpolacion posible, el evaluador solo podra comparar estaticas")
    return n


def evidence_report(meta, n_fix, n_samples, warn):
    """Devuelve (sostenida: bool, lineas: list[str])."""
    lines = []
    ok = True
    op = meta.get("operator") or {}
    origin = meta.get("samples_origin")
    if not op.get("declares_real_hardware") or origin != "hardware":
        ok = False
        lines.append("EVIDENCIA: NO SOSTENIDA - el operador no declara hardware real "
                     f"(declares_real_hardware={op.get('declares_real_hardware')}, samples_origin={origin!r})")
    else:
        lines.append("EVIDENCIA: DECLARADA - el operador declara hardware real; "
                     "este script NO puede probarlo (etiqueta maxima: MEDIDO declarado)")
    lines.append(f"verdad de terreno: fuentes externas verificadas en formato "
                 f"(cinta/levantamiento/mocap/vision); la procedencia real es responsabilidad del operador")
    lines.append(f"muestras con fix: {n_fix}/{n_samples}")
    for w in warn:
        lines.append(f"AVISO: {w}")
    return ok, lines


def cmd_validate(a):
    d = a.dir
    bad, warn = [], []
    spath = os.path.join(d, "session.json")
    if not os.path.isfile(spath):
        print(f"FORMATO: INVALIDO - falta session.json en {d}")
        return 1
    try:
        with open(spath, encoding="utf-8") as f:
            meta = json.load(f)
    except ValueError as e:
        print(f"FORMATO: INVALIDO - session.json no es JSON valido ({e})")
        return 1
    if not isinstance(meta, dict):
        print("FORMATO: INVALIDO - session.json debe ser un objeto")
        return 1
    anchor_ids, tag_ids = validate_session_json(meta, bad, warn)
    n_fix = validate_samples(os.path.join(d, "samples.jsonl"), anchor_ids, tag_ids, bad, warn)
    n_truth = validate_truth(os.path.join(d, "truth.jsonl"), bad, warn)
    n_samples = n_fix  # n_fix cuenta filas con fix; total = filas leidas
    total = n_fix
    # recuentar lineas totales para disponibilidad
    sp = os.path.join(d, "samples.jsonl")
    if os.path.isfile(sp):
        total = sum(1 for line in open(sp, encoding="utf-8") if line.strip())
    if bad:
        print("FORMATO: INVALIDO")
        for b in bad:
            print("  -", b)
        return 1
    print("FORMATO: VALIDO")
    print(f"  session_id={meta.get('session_id')} scenario={meta.get('scenario')} "
          f"condition={meta.get('condition')} anclas={len(meta.get('anchors') or [])} "
          f"puntos_verdad={n_truth}")
    ok, lines = evidence_report(meta, n_fix, total, warn)
    for l in lines:
        print(l)
    return 0 if ok else 2


def cmd_init(a):
    d = a.dir
    os.makedirs(d, exist_ok=True)
    spath = os.path.join(d, "session.json")
    if os.path.exists(spath) and not a.force:
        raise SystemExit(f"{spath} ya existe (usa --force)")
    with open(spath, "w", encoding="utf-8") as f:
        json.dump(SESSION_TEMPLATE, f, indent=2, ensure_ascii=False)
        f.write("\n")
    for name in ("samples.jsonl", "truth.jsonl"):
        p = os.path.join(d, name)
        if not os.path.exists(p) or a.force:
            open(p, "w", encoding="utf-8").close()
    print("escrita plantilla en", d, "- rellena los TODO antes de validate")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pv = sub.add_parser("validate", help="valida una sesion (FORMATO y EVIDENCIA)")
    pv.add_argument("dir")
    pv.set_defaults(f=cmd_validate)
    pi = sub.add_parser("init", help="escribe plantillas de sesion con TODOs")
    pi.add_argument("dir")
    pi.add_argument("--force", action="store_true")
    pi.set_defaults(f=cmd_init)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
