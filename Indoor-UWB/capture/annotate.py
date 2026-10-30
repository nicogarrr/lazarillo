#!/usr/bin/env python3
"""annotate.py - genera truth.jsonl (verdad de terreno) SIN hardware.

Dos modos:

  waypoints PLAN_JSON -o truth.jsonl
      PLAN_JSON describe segmentos con tiempos ABSOLUTOS (ISO 8601 con zona):
        {"rate_hz": 2.0,
         "segments": [
           {"type": "dwell", "t0": "2026-11-05T10:00:00+01:00", "duration_s": 300,
            "xyz_m": [2.0, 3.0, 1.0], "source": "tape", "tolerance_m": 0.02,
            "condition": "los"},
           {"type": "move", "t0": "2026-11-05T10:05:00+01:00", "duration_s": 20,
            "from_xyz_m": [2.0, 3.0, 1.0], "to_xyz_m": [4.0, 3.0, 1.0],
            "source": "survey", "tolerance_m": 0.05, "condition": "los"}]}
      La pose de cada punto se mide con cinta/levantamiento ANTES de la sesion;
      la herramienta solo muestrea el plan, no inventa posiciones.

  events EVENTOS_JSONL -o truth.jsonl
      Convierte marcadores tomados durante la captura
      ({"t": ..., "xyz_m": [...], "source": "tape", "tolerance_m": 0.02,
        "event": "pose_A", "condition": "nlos"} por linea) en truth.jsonl.

La fuente de cada punto es OBLIGATORIA y externa (ver session.py): el
evaluador rechaza sesiones cuya verdad salga del propio solver.
"""
import argparse, json, sys
from session import FORMAT_VERSION, TRUTH_SOURCES, TRUTH_FORBIDDEN, CONDITIONS, _parse_t, _finite

DEFAULT_RATE_HZ = 2.0


def _check_pose(vals, what):
    if not (isinstance(vals, list) and len(vals) == 3 and all(_finite(v) for v in vals)):
        raise SystemExit(f"{what}: xyz debe ser [x,y,z] finitos, recibido {vals!r}")
    return [float(v) for v in vals]


def _check_source(src, what):
    if isinstance(src, str) and src.strip().lower() in TRUTH_FORBIDDEN:
        raise SystemExit(f"{what}: fuente {src!r} PROHIBIDA: la verdad no puede salir del propio sistema")
    if src not in TRUTH_SOURCES:
        raise SystemExit(f"{what}: source debe ser una de {TRUTH_SOURCES}, recibido {src!r}")


def _check_tol(tol, what):
    if not _finite(tol) or tol <= 0:
        raise SystemExit(f"{what}: tolerance_m debe ser > 0, recibido {tol!r}")


def _check_cond(cond, what):
    if cond is not None and cond not in CONDITIONS:
        raise SystemExit(f"{what}: condition debe ser una de {CONDITIONS}, recibido {cond!r}")


def _iso(ts):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def sample_plan(plan):
    rate = plan.get("rate_hz", DEFAULT_RATE_HZ)
    if not _finite(rate) or rate <= 0 or rate > 100:
        raise SystemExit(f"rate_hz debe estar en (0,100], recibido {rate!r}")
    segs = plan.get("segments")
    if not isinstance(segs, list) or not segs:
        raise SystemExit("plan.segments debe ser lista no vacia")
    out = []
    prev_end = None
    for i, seg in enumerate(segs):
        what = f"segments[{i}]"
        t0 = _parse_t(seg.get("t0"))
        if t0 is None:
            raise SystemExit(f"{what}: t0 debe ser ISO 8601 con zona")
        dur = seg.get("duration_s")
        if not _finite(dur) or dur <= 0:
            raise SystemExit(f"{what}: duration_s debe ser > 0")
        if prev_end is not None and t0 < prev_end - 1e-9:
            raise SystemExit(f"{what}: t0 solapa con el segmento anterior")
        prev_end = t0 + dur
        src = seg.get("source")
        _check_source(src, what)
        tol = seg.get("tolerance_m")
        _check_tol(tol, what)
        cond = seg.get("condition")
        _check_cond(cond, what)
        stype = seg.get("type")
        n = max(2, int(round(dur * rate)) + 1)
        if stype == "dwell":
            xyz = _check_pose(seg.get("xyz_m"), what)
            for k in range(n):
                t = t0 + dur * k / (n - 1)
                out.append(_row(t, xyz, src, tol, cond, seg.get("event")))
        elif stype == "move":
            a = _check_pose(seg.get("from_xyz_m"), what)
            b = _check_pose(seg.get("to_xyz_m"), what)
            for k in range(n):
                f = k / (n - 1)
                xyz = [a[j] + (b[j] - a[j]) * f for j in range(3)]
                out.append(_row(t0 + dur * f, xyz, src, tol, cond, seg.get("event")))
        else:
            raise SystemExit(f"{what}: type debe ser dwell o move, recibido {stype!r}")
    return out


def _row(t, xyz, src, tol, cond, event):
    r = {"t": _iso(t), "xyz_m": [round(v, 6) for v in xyz],
         "source": src, "tolerance_m": tol}
    if cond:
        r["condition"] = cond
    if event:
        r["event"] = event
    return r


def from_events(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError as ex:
                raise SystemExit(f"eventos linea {ln}: JSON invalido ({ex})")
            what = f"eventos linea {ln}"
            t = _parse_t(e.get("t"))
            if t is None:
                raise SystemExit(f"{what}: t debe ser ISO 8601 con zona")
            xyz = _check_pose(e.get("xyz_m"), what)
            _check_source(e.get("source"), what)
            _check_tol(e.get("tolerance_m"), what)
            _check_cond(e.get("condition"), what)
            out.append(_row(t, xyz, e["source"], e["tolerance_m"],
                            e.get("condition"), e.get("event")))
    if not out:
        raise SystemExit("sin eventos validos")
    out.sort(key=lambda r: _parse_t(r["t"]))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pw = sub.add_parser("waypoints", help="muestrea un plan dwell/move")
    pw.add_argument("plan")
    pw.add_argument("-o", "--out", required=True)
    pe = sub.add_parser("events", help="convierte marcadores de captura")
    pe.add_argument("events")
    pe.add_argument("-o", "--out", required=True)
    a = p.parse_args(argv)
    if a.cmd == "waypoints":
        with open(a.plan, encoding="utf-8") as f:
            try:
                plan = json.load(f)
            except ValueError as e:
                raise SystemExit(f"plan JSON invalido: {e}")
        rows = sample_plan(plan)
    else:
        rows = from_events(a.events)
    with open(a.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} puntos de verdad -> {a.out} (formato {FORMAT_VERSION})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
