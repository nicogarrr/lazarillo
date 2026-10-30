#!/usr/bin/env python3
"""capture_session.py - protocolo y verificador de capturas estaticas para fidelidad.

  meta   crea <csv>.meta.json (pose con cinta, condicion, firmware, sha256 del CSV,
         declaracion del operador de que es hardware real, anclas opcionales).
  check  valida el CSV + meta y da DOS veredictos separados:
    FORMATO    : el CSV y el meta son bien formados (finitos, tipos, monotonia...).
    EVIDENCIA  : lo que se puede sostener sobre su origen fisico. El script NO puede
                 probar que viene de hardware: solo comprueba que la declaracion del
                 operador existe, que el sha256 del CSV coincide con el del meta y
                 que la pose x,y del solver es coherente con la pose de cinta.
Codigos de salida: 0 formato valido y evidencia declarada y coherente;
                   1 formato invalido; 2 formato valido pero evidencia no sostenida.

Protocolo: tag en tripode, 1 pose por captura, >= 300 s quieto, 2-3 poses en 2 dias,
condiciones clear/body/furniture en capturas separadas.
HUECO CONOCIDO: el firmware publica solo distancia FILTRADA; sin columna de rango
crudo (anchor_N_raw). check lo avisa; cerrarlo exige cambio de firmware (otro carril).
"""
import argparse, csv, hashlib, json, math, os, sys
from datetime import datetime

N = 6
A = range(1, N + 1)
BASE_NUM = ["x", "y", "z"] + [f"anchor_{i}_dist" for i in A]
TEL_NUM = (["seq", "boot_id"] + [f"anchor_{i}_rssi" for i in A]
           + [f"anchor_{i}_fp" for i in A] + [f"anchor_{i}_nlos" for i in A])
REQ = ["timestamp", "tag_id"] + BASE_NUM + TEL_NUM
RAW_COLS = [f"anchor_{i}_raw" for i in A]
CONDITIONS = ("clear", "body", "furniture", "door", "other")
MIN_SECONDS, MIN_ROWS = 300.0, 100
MAX_XY_STD_M, MAX_GAP_S = 0.05, 1.0
MAX_POSE_ERR_M = 0.5
RANGE_M = (0.0, 100.0)
RSSI_RANGE, FP_RANGE = (-130.0, 0.0), (-130.0, 0.0)
MAX_BAD_DIST_FRAC = 0.2   # filas con distancia <=0 (ancla sin respuesta) por enlace


def meta_path(p): return p + ".meta.json"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def parse_pose(vals, what):
    out = []
    for v in vals:
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise SystemExit(f"{what}: valor no numerico {v!r}")
        if not math.isfinite(f):
            raise SystemExit(f"{what}: valor no finito {v!r}")
        out.append(f)
    if len(out) != 3 or not (0 <= out[2] <= 4):
        raise SystemExit(f"{what}: hacen falta 3 valores y z en 0..4 m")
    return out


def cmd_meta(a):
    if not os.path.isfile(a.csv):
        raise SystemExit(f"no existe {a.csv}")
    pose = parse_pose(a.pose, "--pose")
    if a.condition not in CONDITIONS:
        raise SystemExit(f"condition debe ser una de {CONDITIONS}")
    if not a.firmware.strip():
        raise SystemExit("--firmware obligatorio")
    anchors = None
    if a.anchors:
        try:
            anchors = json.load(open(a.anchors))
        except (OSError, ValueError) as e:
            raise SystemExit(f"--anchors ilegible: {e}")
        if not (isinstance(anchors, list) and len(anchors) == N):
            raise SystemExit(f"--anchors debe ser lista de {N} [x,y,z]")
        anchors = [parse_pose(p, "ancla") for p in anchors]
    meta = dict(csv=os.path.basename(a.csv), csv_sha256=sha256(a.csv), pose_xyz_m=pose,
                pose_source="cinta", condition=a.condition, firmware=a.firmware.strip(),
                filter_version=(a.filter_version or "desconocido"),
                operator_declares_real_hardware=bool(a.real_hardware),
                anchors_xyz_m=anchors, notes=a.notes or "")
    with open(meta_path(a.csv), "w") as f:
        json.dump(meta, f, indent=2)
    print("escrito", meta_path(a.csv))


def load_csv(path, bad):
    try:
        with open(path, newline="") as f:
            rd = csv.DictReader(f)
            cols = rd.fieldnames or []
            rows = list(rd)
    except OSError as e:
        raise SystemExit(f"no se pudo leer {path}: {e}")
    return cols, rows


def check_format(cols, rows, bad, warn, info):
    miss = [c for c in REQ if c not in cols]
    if miss:
        bad.append(f"faltan columnas {miss}")
        return None
    if not any(c in cols for c in RAW_COLS):
        warn.append("sin rango crudo (anchor_N_raw): no se calibra ruido crudo ni se separa el efecto del filtro")
    if len(rows) < MIN_ROWS:
        bad.append(f"pocas filas ({len(rows)} < {MIN_ROWS})")
        return None
    data = {c: [] for c in REQ if c not in ("timestamp", "tag_id")}
    ts, tags = [], set()
    nbad = 0
    for ln, r in enumerate(rows, start=2):
        if None in r or any(v is None for v in r.values()):
            bad.append(f"linea {ln}: numero de campos incorrecto"); return None
        try:
            ts.append(datetime.fromisoformat(r["timestamp"].strip()).timestamp())
        except ValueError:
            bad.append(f"linea {ln}: timestamp invalido {r['timestamp']!r}"); return None
        if not r["tag_id"].strip():
            bad.append(f"linea {ln}: tag_id vacio"); return None
        tags.add(r["tag_id"].strip())
        for c in data:
            s = r[c].strip()
            if s == "":
                bad.append(f"linea {ln}: columna {c} vacia"); return None
            try:
                v = float(s)
            except ValueError:
                bad.append(f"linea {ln}: {c} no numerico {s!r}"); return None
            if not math.isfinite(v):
                bad.append(f"linea {ln}: {c} no finito ({s})"); return None
            data[c].append(v)
    if len(tags) != 1:
        bad.append(f"mas de un tag_id: {sorted(tags)}")
    # rangos
    for i in A:
        d = data[f"anchor_{i}_dist"]
        nz = sum(1 for v in d if v <= 0)
        if any(v > RANGE_M[1] for v in d):
            bad.append(f"anchor_{i}_dist fuera de rango (> {RANGE_M[1]} m)")
        if nz / len(d) > MAX_BAD_DIST_FRAC:
            bad.append(f"anchor_{i}_dist <= 0 en {nz}/{len(d)} filas")
        elif nz:
            warn.append(f"anchor_{i}_dist <= 0 en {nz} filas (sin respuesta)")
        for c, (lo, hi) in ((f"anchor_{i}_rssi", RSSI_RANGE), (f"anchor_{i}_fp", FP_RANGE)):
            if any(not (lo <= v <= hi) for v in data[c]):
                bad.append(f"{c} fuera de [{lo},{hi}] dBm")
        if any(v not in (0.0, 1.0) for v in data[f"anchor_{i}_nlos"]):
            bad.append(f"anchor_{i}_nlos no es 0/1")
    # monotonia
    if any(b < a_ for a_, b in zip(ts, ts[1:])):
        bad.append("timestamps no monotonos")
    dur = ts[-1] - ts[0]
    info["filas"] = len(rows); info["duracion_s"] = round(dur, 1)
    info["huecos_>1s"] = sum(1 for a_, b in zip(ts, ts[1:]) if b - a_ > MAX_GAP_S)
    if dur < MIN_SECONDS:
        bad.append(f"duracion {dur:.0f} s < {MIN_SECONDS:.0f} s")
    seq, boot = data["seq"], data["boot_id"]
    for c in ("seq", "boot_id"):
        if any(v != int(v) or not 0 <= v <= 0xFFFFFFFF for v in data[c]):
            bad.append(f"{c} debe ser uint32")

    for k in range(1, len(seq)):
        if boot[k] == boot[k - 1]:
            if seq[k] <= seq[k - 1]:
                bad.append(f"seq no monotono creciente en fila {k + 2} ({seq[k - 1]:.0f} -> {seq[k]:.0f}) con mismo boot_id"); break
        else:
            warn.append(f"cambio de boot_id en fila {k + 2} (reinicio del tag)")
    n = len(rows)
    mx = sum(data["x"]) / n; my = sum(data["y"]) / n
    sx = (sum((v - mx) ** 2 for v in data["x"]) / n) ** .5
    sy = (sum((v - my) ** 2 for v in data["y"]) / n) ** .5
    info["media_xy_m"] = [round(mx, 3), round(my, 3)]; info["std_xy_m"] = [round(sx, 3), round(sy, 3)]
    if max(sx, sy) > MAX_XY_STD_M:
        bad.append(f"no es estatica: std x,y = {sx:.3f},{sy:.3f} m > {MAX_XY_STD_M}")
    info["_mean"] = (mx, my)
    info["_dist_mean"] = [sum(data[f"anchor_{i}_dist"]) / n for i in A]
    return data


def check_meta(path, csvp, bad, evid, info):
    """bad: problemas de formato del meta. evid: razones por las que la evidencia no se sostiene."""
    mp = meta_path(csvp)
    if not os.path.isfile(mp):
        bad.append("falta .meta.json (subcomando meta)"); return
    try:
        m = json.load(open(mp))
    except (OSError, ValueError) as e:
        bad.append(f".meta.json ilegible: {e}"); return
    if not isinstance(m, dict):
        bad.append(".meta.json no es un objeto"); return
    pose = m.get("pose_xyz_m")
    if not (isinstance(pose, list) and len(pose) == 3 and all(finite(v) for v in pose)):
        bad.append("meta: pose_xyz_m ausente o no es [x,y,z] finito"); pose = None
    elif not (0 <= pose[2] <= 4):
        bad.append("meta: z de pose fuera de 0..4 m"); pose = None
    if m.get("pose_source") != "cinta":
        bad.append("meta: pose_source debe ser 'cinta'")
    if m.get("condition") not in CONDITIONS:
        bad.append(f"meta: condition invalida {m.get('condition')!r}")
    fw = m.get("firmware")
    if not (isinstance(fw, str) and fw.strip()):
        bad.append("meta: firmware ausente o vacio")
    if m.get("filter_version") in (None, "", "desconocido"):
        info.setdefault("avisos_meta", []).append("filter_version desconocida")
    h = m.get("csv_sha256")
    if not (isinstance(h, str) and len(h) == 64):
        bad.append("meta: csv_sha256 ausente")
    elif h != sha256(csvp):
        bad.append("meta: csv_sha256 NO coincide con el CSV (CSV modificado o meta de otra captura)")
    if m.get("csv") != os.path.basename(csvp):
        bad.append("meta: campo csv no coincide con el nombre del fichero")
    anchors = m.get("anchors_xyz_m")
    if anchors is not None and not (isinstance(anchors, list) and len(anchors) == N
                                    and all(isinstance(p, list) and len(p) == 3 and all(finite(v) for v in p) for p in anchors)):
        bad.append("meta: anchors_xyz_m mal formado"); anchors = None
    if m.get("operator_declares_real_hardware") is not True:
        evid.append("el operador no declara hardware real (--real-hardware): captura NO etiquetable como real")
    mean = info.get("_mean")
    if pose and mean:
        err = math.hypot(mean[0] - pose[0], mean[1] - pose[1])
        info["error_pose_solver_vs_cinta_m"] = round(err, 3)
        if err > MAX_POSE_ERR_M:
            evid.append(f"x,y medio del solver a {err:.2f} m de la pose de cinta (> {MAX_POSE_ERR_M} m)")
    if pose and anchors and info.get("_dist_mean"):
        for i, (ap, dm) in enumerate(zip(anchors, info["_dist_mean"]), start=1):
            if dm <= 0:
                continue
            true = math.dist(ap, pose)
            if abs(dm - true) > 1.0:
                evid.append(f"ancla {i}: distancia media {dm:.2f} m vs geometrica {true:.2f} m (dif > 1 m)")
    elif pose:
        info.setdefault("avisos_meta", []).append("sin anclas en meta: no se contrasta rango vs geometria")


def cmd_check(a):
    bad_fmt, warn, evid, info = [], [], [], {}
    cols, rows = load_csv(a.csv, bad_fmt)
    check_format(cols, rows, bad_fmt, warn, info)
    check_meta(None, a.csv, bad_fmt, evid, info)
    info.pop("_dist_mean", None) if bad_fmt else None
    show = {k: v for k, v in info.items() if not k.startswith("_")}
    print("info:", show)
    for w in sorted(set(warn)) [:20]:
        print("AVISO:", w)
    for p in bad_fmt:
        print("PROBLEMA FORMATO:", p)
    print("FORMATO:", "VALIDO" if not bad_fmt else "INVALIDO")
    if bad_fmt:
        print("EVIDENCIA FISICA: no evaluable (formato invalido)"); sys.exit(1)
    for e in evid:
        print("EVIDENCIA:", e)
    if evid:
        print("EVIDENCIA FISICA: NO SOSTENIDA"); sys.exit(2)
    print("EVIDENCIA FISICA: DECLARADA por el operador y coherente con pose/hash; el script no puede probar que sea hardware")
    sys.exit(0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("meta"); m.add_argument("csv"); m.add_argument("--pose", nargs=3, required=True, metavar=("X", "Y", "Z"))
    m.add_argument("--condition", required=True); m.add_argument("--firmware", required=True)
    m.add_argument("--filter-version"); m.add_argument("--notes"); m.add_argument("--anchors", help="JSON con 6 [x,y,z]")
    m.add_argument("--real-hardware", action="store_true", help="el operador declara que la captura es de hardware real")
    c = sp.add_parser("check"); c.add_argument("csv")
    a = ap.parse_args(argv)
    {"meta": cmd_meta, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
