#!/usr/bin/env python3
"""evaluate.py - error del sistema contra la verdad de terreno de una sesion.

Alinea cada muestra con la verdad por interpolacion lineal en el tiempo y
calcula metricas por eje y 2D/3D, separadas por condicion (los/nlos/mixed).

  python3 evaluate.py SESSION_DIR [--max-bracket-s 10] [--json OUT] [--md OUT]

Etiquetas de evidencia en el informe (nunca se sube de lo declarado):
  MEDIDO     : operator.declares_real_hardware=true Y samples_origin="hardware".
               Aun asi es MEDIDO declarado: esta herramienta no prueba hardware.
  SIMULADO   : samples_origin="simulator".
  NO PROBADO : cualquier otro origen, o sin declaracion.
SUPUESTO lo marca quien escribe la campaña (tolerancias, tasas esperadas).

La sesion se valida antes (session.py): si el FORMATO es invalido, no hay
metricas. La verdad nunca puede venir del propio solver (lo rechaza el
validador). Las muestras fuera de cobertura temporal de la verdad o con un
hueco entre puntos de verdad > --max-bracket-s se excluyen y se cuentan.
"""
import argparse, json, math, os, sys
from session import (_parse_t, _finite, validate_session_json, validate_samples,
                     validate_truth)

PCT = (50, 68, 95)


def _percentile(sorted_vals, q):
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * q / 100.0
    f = math.floor(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def _load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _interp(ta, pa, tb, pb, t):
    if tb == ta:
        return list(pa)
    f = (t - ta) / (tb - ta)
    return [pa[j] + (pb[j] - pa[j]) * f for j in range(3)]


def align(samples, truth, max_bracket_s):
    """Devuelve (alineadas [(t, xyz_sample, xyz_truth, cond)], excluidas)."""
    tt = [(_parse_t(r["t"]), r["xyz_m"], r.get("condition")) for r in truth]
    aligned, excluded = [], 0
    if not tt: return [], len(samples)
    j = 0
    for s in samples:
        t = _parse_t(s.get("t"))
        xyz = s.get("xyz_m")
        if t is None or xyz is None:
            excluded += 1
            continue
        while j + 1 < len(tt) and tt[j + 1][0] <= t:
            j += 1
        if t < tt[0][0] or t > tt[-1][0]:
            excluded += 1
            continue
        if j + 1 < len(tt):
            ta, pa, ca = tt[j]
            tb, pb, cb = tt[j + 1]
            if tb - ta > max_bracket_s:
                excluded += 1
                continue
            truth_xyz = _interp(ta, pa, tb, pb, t)
            cond = ca or cb
        else:
            truth_xyz = tt[j][1]
            cond = tt[j][2]
        aligned.append((t, xyz, truth_xyz, cond or "unknown"))
    return aligned, excluded


def metrics(aligned):
    if not aligned:
        return None
    errs = [([s[j] - g[j] for j in range(3)], cond) for _, s, g, cond in aligned]

    def block(sel):
        e = [e for e, _ in sel]
        n = len(e)
        axes = {}
        for j, name in enumerate("xyz"):
            col = [v[j] for v in e]
            axes[name] = {
                "bias_m": sum(col) / n,
                "mae_m": sum(abs(v) for v in col) / n,
                "rmse_m": math.sqrt(sum(v * v for v in col) / n),
                "std_m": math.sqrt(sum((v - sum(col) / n) ** 2 for v in col) / n),
            }
        e2 = sorted(math.hypot(v[0], v[1]) for v in e)
        e3 = sorted(math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) for v in e)
        return {
            "n": n,
            "per_axis": axes,
            "err2d_m": {f"p{q}": _percentile(e2, q) for q in PCT},
            "err3d_m": {f"p{q}": _percentile(e3, q) for q in PCT},
            "max3d_m": e3[-1],
        }

    out = {"all": block(errs)}
    by_cond = {}
    for e, cond in errs:
        by_cond.setdefault(cond, []).append((e, cond))
    if len(by_cond) > 1 or (by_cond and list(by_cond) != ["unknown"]):
        out["by_condition"] = {c: block(v) for c, v in sorted(by_cond.items())}
    return out


def evidence_label(meta):
    op = meta.get("operator") or {}
    if op.get("declares_real_hardware") and meta.get("samples_origin") == "hardware":
        return "MEDIDO (declarado por el operador; esta herramienta no prueba hardware)"
    if meta.get("samples_origin") == "simulator":
        return "SIMULADO"
    return "NO PROBADO en hardware"


def render_md(rep):
    L = []
    L.append(f"# Evaluacion contra verdad de terreno - {rep['session_id']}")
    L.append("")
    L.append(f"- Etiqueta de evidencia: **{rep['evidence']}**")
    L.append(f"- Escenario: {rep['scenario']} | condicion: {rep['condition']} | "
             f"anclas: {rep['n_anchors']}")
    L.append(f"- Muestras: {rep['n_samples']} | con fix: {rep['n_fix']} | "
             f"alineadas: {rep['n_aligned']} | excluidas: {rep['n_excluded']}")
    L.append("")
    m = rep["metrics"]
    if m is None:
        L.append("Sin muestras alineables con la verdad: no hay metricas.")
        return "\n".join(L)
    for scope in ("all", "by_condition"):
        if scope not in m:
            continue
        if scope == "all":
            L.append("## Global")
            groups = [("todas", m["all"])]
        else:
            L.append("## Por condicion")
            groups = sorted(m["by_condition"].items())
        for name, b in groups:
            L.append(f"### {name} (n={b['n']})")
            L.append("| eje | bias (m) | MAE (m) | RMSE (m) | std (m) |")
            L.append("|---|---|---|---|---|")
            for ax in "xyz":
                a = b["per_axis"][ax]
                L.append(f"| {ax} | {a['bias_m']:.4f} | {a['mae_m']:.4f} | "
                         f"{a['rmse_m']:.4f} | {a['std_m']:.4f} |")
            p2, p3 = b["err2d_m"], b["err3d_m"]
            L.append("")
            L.append(f"- Error 2D: p50={p2['p50']:.4f} m, p68={p2['p68']:.4f} m, "
                     f"p95={p2['p95']:.4f} m")
            L.append(f"- Error 3D: p50={p3['p50']:.4f} m, p68={p3['p68']:.4f} m, "
                     f"p95={p3['p95']:.4f} m, max={b['max3d_m']:.4f} m")
            L.append("")
    L.append("---")
    L.append("Limites: cifras calculadas sobre los ficheros de la sesion. La "
             "etiqueta MEDIDO depende de la declaracion del operador y de una "
             "verdad externa real; nada aqui certifica hardware, sensibilidad "
             "clinica ni fidelidad global.")
    return "\n".join(L)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dir")
    p.add_argument("--max-bracket-s", type=float, default=10.0,
                   help="hueco maximo entre puntos de verdad para interpolar (s)")
    p.add_argument("--json", dest="json_out")
    p.add_argument("--md", dest="md_out")
    a = p.parse_args(argv)
    if not _finite(a.max_bracket_s) or a.max_bracket_s <= 0:
        raise SystemExit("--max-bracket-s debe ser > 0")

    bad, warn = [], []
    with open(os.path.join(a.dir, "session.json"), encoding="utf-8") as f:
        meta = json.load(f)
    anchor_ids, tag_ids = validate_session_json(meta, bad, warn)
    spath, tpath = (os.path.join(a.dir, n) for n in ("samples.jsonl", "truth.jsonl"))
    n_fix = validate_samples(spath, anchor_ids, tag_ids, bad, warn)
    validate_truth(tpath, bad, warn)
    if bad:
        print("FORMATO: INVALIDO - no se evalua", file=sys.stderr)
        for b in bad:
            print("  -", b, file=sys.stderr)
        return 1

    samples = _load_jsonl(spath)
    truth = _load_jsonl(tpath)
    aligned, excluded = align(samples, truth, a.max_bracket_s)
    rep = {
        "session_id": meta.get("session_id"),
        "evidence": evidence_label(meta),
        "scenario": meta.get("scenario"),
        "condition": meta.get("condition"),
        "n_anchors": len(meta.get("anchors") or []),
        "n_samples": len(samples),
        "n_fix": n_fix,
        "n_aligned": len(aligned),
        "n_excluded": excluded,
        "max_bracket_s": a.max_bracket_s,
        "metrics": metrics(aligned),
        "warnings": warn,
    }
    txt = json.dumps(rep, indent=2, ensure_ascii=False)
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            f.write(txt + "\n")
    else:
        print(txt)
    if a.md_out:
        with open(a.md_out, "w", encoding="utf-8") as f:
            f.write(render_md(rep) + "\n")
    if aligned and rep["metrics"]:
        g = rep["metrics"]["all"]
        print(f"resumen: {rep['evidence']} | n={g['n']} | "
              f"err3D p50={g['err3d_m']['p50']:.4f} m p95={g['err3d_m']['p95']:.4f} m",
              file=sys.stderr)
    else:
        print("resumen: sin muestras alineables", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
