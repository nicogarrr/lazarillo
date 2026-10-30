#!/usr/bin/env python3
"""replay_csv.py - replay de los CSV reales de uwb_data/ por el pipeline host.

Cada fila del CSV (distancias reales medidas por el tag en la sala) se mete
por el codigo extraido del sketch. Se comprueba:
  1. Invariantes: salida siempre finita y acotada (nada de NaN ni saltos).
  2. Determinismo: dos pasadas -> salida bit a bit identica.
  3. Regresion golden: sha256 de la salida contra replay/golden/<csv>.sha256
     (si difiere o NO EXISTE, FALLO: el comportamiento cambio o se perdio
     la referencia; solo --update-golden crea/actualiza goldens, de forma
     explicita y visible en el log).
  4. Plausibilidad: |x,y replay - x,y grabados| (mediana, tras warmup).
     Los CSV se grabaron con el firmware antiguo y sin z; diferencias
     moderadas son esperadas: es una metrica, no una asercion.

Limitacion: los CSV no graban RSSI; se usa el modelo determinista rssi(d),
que solo afecta a los pesos del WLSQ.

Uso: replay_csv.py <pipeline> <dir_csv|csv...> [--golden DIR] [--update-golden]

Sin CSVs encontrados => FALLO (replaying nada no es un OK).
"""
import argparse
import csv
import hashlib
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sim"))
from dw3000_sim import rssi_model

DT_DEFAULT_MS = 33
WARMUP = 30


def rows_to_cycles(path):
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        cols = rd.fieldnames or []
        n_anchors = sum(1 for c in cols if c.startswith("anchor_") and c.endswith("_dist"))
        lines = ["RESET"]
        recorded = []
        prev_ts = None
        for row in rd:
            d, s, r = [], [], []
            for i in range(1, 7):
                key = f"anchor_{i}_dist"
                if i <= n_anchors and key in row and row[key]:
                    try:
                        v = float(row[key])
                    except ValueError:
                        v = 0.0
                else:
                    v = 0.0
                ok = v > 0 and math.isfinite(v)
                d.append(v if ok else 0.0)
                s.append(rssi_model(v) if ok else -120.0)
                r.append(1 if ok else 0)
            ts = row.get("timestamp", "")
            dt = DT_DEFAULT_MS
            if ts and prev_ts:
                try:
                    from datetime import datetime
                    t1 = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S.%f")
                    t0 = datetime.strptime(prev_ts, "%Y-%m-%d %H:%M:%S.%f")
                    dt = max(1, min(5000, int((t1 - t0).total_seconds() * 1000)))
                except ValueError:
                    pass
            prev_ts = ts or prev_ts
            fields = [str(dt)] + [f"{v:.5f}" for v in d] + [f"{v:.2f}" for v in s] + [str(v) for v in r]
            lines.append(",".join(fields))
            try:
                recorded.append((float(row.get("x", "nan")), float(row.get("y", "nan"))))
            except ValueError:
                recorded.append((float("nan"), float("nan")))
    return lines, recorded


def run_pipeline(binary, lines):
    p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n",
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"pipeline fallo: {p.stderr[:500]}")
    return p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pipeline")
    ap.add_argument("csvs", nargs="+")
    ap.add_argument("--golden", default=os.path.join(os.path.dirname(__file__), "golden"))
    ap.add_argument("--update-golden", action="store_true",
                    help="crea/actualiza los goldens (explicito; por defecto un golden ausente es FALLO)")
    args = ap.parse_args()

    paths = []
    for c in args.csvs:
        if os.path.isdir(c):
            paths += sorted(os.path.join(c, f) for f in os.listdir(c)
                            if f.startswith("uwb_positions") and f.endswith(".csv"))
        else:
            paths.append(c)
    if not paths:
        sys.exit("FALLO: no se encontro ningun CSV uwb_positions*.csv en "
                 + ", ".join(args.csvs) + " (replay de cero CSVs no es un OK)")
    if args.update_golden:
        os.makedirs(args.golden, exist_ok=True)

    n_fail = 0
    for path in paths:
        name = os.path.basename(path)
        lines, recorded = rows_to_cycles(path)
        out1 = run_pipeline(args.pipeline, lines)
        out2 = run_pipeline(args.pipeline, lines)
        det = (out1 == out2)
        digest = hashlib.sha256(out1.encode()).hexdigest()[:16]
        golden_path = os.path.join(args.golden, name + ".sha256")
        if os.path.exists(golden_path):
            prev = open(golden_path).read().strip()
            golden_ok = prev == digest
            golden_msg = "golden OK" if golden_ok else f"GOLDEN CAMBIO ({prev} -> {digest})"
            if not golden_ok and args.update_golden:
                open(golden_path, "w").write(digest + "\n")
                golden_ok = True
                golden_msg = f"golden actualizado ({prev} -> {digest})"
        elif args.update_golden:
            open(golden_path, "w").write(digest + "\n")
            golden_ok = True
            golden_msg = f"golden creado ({digest})"
        else:
            golden_ok = False
            golden_msg = (f"GOLDEN AUSENTE ({golden_path}); "
                          "regenera con --update-golden si el cambio es intencional")

        rows = [l for l in out1.strip().split("\n") if l != "RESET_OK"]
        finite = all(all(math.isfinite(float(v)) for v in r.split(",")[:3]) for r in rows)
        bounded = all(all(abs(float(v)) < 15 for v in r.split(",")[:3]) for r in rows)
        # plausibilidad contra lo grabado (tras warmup; en CSVs cortos se
        # reduce el warmup para que queden >=10 pares comparables si se puede)
        warmup = min(WARMUP, max(0, len(rows) - 10))
        diffs = []
        for r, rec in zip(rows[warmup:], recorded[warmup:]):
            f = r.split(",")
            if math.isfinite(rec[0]) and math.isfinite(rec[1]):
                diffs.append(math.hypot(float(f[0]) - rec[0], float(f[1]) - rec[1]))
        diffs.sort()
        med = diffs[len(diffs)//2] if diffs else float("nan")
        aviso = ""
        if len(rows) == 0:
            aviso = " VACIA: 0 filas de datos (golden solo fija 'salida vacia'; borrar o regrabar)"
        elif not diffs:
            aviso = f" SIN PARES xy comparables (filas={len(rows)} <= warmup={warmup})"
        fixes = sum(1 for r in rows if r.split(",")[3] == "1") / max(len(rows), 1)

        ok = det and golden_ok and finite and bounded
        if not ok:
            n_fail += 1
        print(f"{name}: filas={len(rows)} finito={finite} acotado={bounded} "
              f"determinista={det} {golden_msg} fix_rate={fixes:.2f} "
              f"med|xy-replay - xy-csv|={med:.3f} m pares={len(diffs)}{aviso} -> {'OK' if ok else 'FALLO'}")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
