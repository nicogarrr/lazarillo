# -*- coding: utf-8 -*-
"""house_setup.py - pipeline de alta de casa SIN medir anclas a mano.

Cadena (todo el modulo es SIMULADO: valida la logica, no el hardware):

  1. volcado A2A del modo mantenimiento de las anclas (PR #223, JSONL por
     Serial: a2a_session/a2a_range/a2a_fail) -> matriz de pares (D, M, W)
     [parse_a2a_jsonl]
  2. mapa local de anclas: MDS + refinado LM robusto (anchor_autocal)
  3. puerta de geometria: conectividad de pares + degeneracion (pasillo,
     anclas colineales/casi coplanares). Geometria insuficiente -> NO se
     publica config; se informa "geometria insuficiente" [geometry_gate]
  4. marco casa: 3 poses del tag registradas con ARCore en la app familia
     (origen, direccion, LADO) -> Kabsch rotacion propia + traslacion con
     quiralidad fijada por la triada registrada [kabsch_frame]
  5. config de casa versionada (cfg.v) validada contra los mismos limites
     que el firmware (POST /config/anchors, PR #224) [build_house_config /
     validate_house_config]
  6. paseo de ensenanza: la familia recorre cada habitacion con el tag y la
     nombra en la app; el mapa aprende la envolvente convexa de las
     posiciones reales del tag por habitacion [learn_rooms]. Una zona con
     pocas muestras o envolvente degenerada queda "zona no comprobada"; un
     punto fuera de toda envolvente es "ubicacion no confirmada", NUNCA se
     inventa una habitacion [classify_room].
  7. ancla movida: nuevo volcado A2A vs config vigente -> residual por par;
     un pico concentrado en una ancla la marca sospechosa y la config queda
     no confirmada en vez de aplicarse a ciegas [detect_moved_anchor].

Nada aqui sustituye la validacion en placa: etiqueta SIMULADO.
"""
import json
import numpy as np
from scipy.spatial import ConvexHull

from anchor_autocal import mds_init, refine_multi, procrustes_rmse

# Mismos limites que el firmware (uwb_tag.ino, PR #224): |x,y| <= 50 m,
# z en [-1, 10] m. La app los reaplicara; el pipeline valida antes de subir.
CFG_BOUNDS_XY = 50.0
CFG_BOUNDS_Z = (-1.0, 10.0)
CFG_VERSION = 1

# Puerta de geometria (empirica, SIMULADO):
#   - cada ancla necesita >=3 pares medidos (trilaterable dentro del grafo)
#   - fraccion de pares ausentes <= 40%
#   - extension minima en ambos ejes del plano >= 1.0 m (un pasillo de 0.9 m
#     de ancho NO fija la coordenada transversal: geometria insuficiente)
#   - razon de valores singulares del plano >= 0.05 (colinealidad)
GATE_MIN_PAIRS_PER_ANCHOR = 3
GATE_MAX_MISSING_FRAC = 0.40
GATE_MIN_SPAN_XY = 1.0
GATE_MIN_SV_RATIO = 0.05
# Puerta PDOP (SIMULADO, calibrada en la bateria): peor direccion del DOP 2D
# (1/sqrt(min autovalor de G)) mediana sobre la malla de la zona. Una
# habitacion normal queda ~0.65; un pasillo de 0.8 m ~1.65 (max 3.7).
GATE_MAX_DOP_MED = 1.0
GATE_MAX_DOP_P95 = 2.0

MIN_WALK_PTS = 30          # paseo de ensenanza: muestras minimas por habitacion
MIN_HULL_AREA = 1.0        # m^2: envolvente degenerada -> zona no comprobada
MOVED_ANCHOR_RESID = 0.5   # m: residual medio de un par para sospechar movida

NO_CONFIRMADA = "ubicacion no confirmada"


def parse_a2a_jsonl(text, ids=None, max_plausible=80.0, min_ranges=2):
    """Volcado JSONL del modo mantenimiento -> (D, M, W, stats).

    ids: lista de IDs de ancla esperados (1-based, orden = indice interno).
         Si None, se infieren de las lineas a2a_range (ordenados).
    min_ranges: pares con menos medias utiles se tratan como ausentes.
    """
    rows = []
    fails = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue  # lineas corruptas del volcado no abortan el parseo
        t = r.get("t")
        if t == "a2a_range":
            d = float(r["dist_m"])
            if not (0.0 < d <= max_plausible):
                continue  # el firmware ya descarta implausibles; doble cierre
            rows.append((int(r["from"]), int(r["to"]), d, float(r.get("rssi", 0.0))))
        elif t == "a2a_fail":
            key = tuple(sorted((int(r["from"]), int(r["to"]))))
            fails[key] = fails.get(key, 0) + 1
    if ids is None:
        ids = sorted({a for a, b, _, _ in rows} | {b for a, b, _, _ in rows}
                     | {a for a, b in fails} | {b for a, b in fails})
    idx = {a: k for k, a in enumerate(ids)}
    n = len(ids)
    acc = {}
    for a, b, d, _ in rows:
        key = tuple(sorted((a, b)))
        acc.setdefault(key, []).append(d)
    D = np.zeros((n, n))
    M = np.zeros((n, n), bool)
    W = np.ones((n, n))
    for (a, b), ds in acc.items():
        if len(ds) < min_ranges:
            continue
        i, j = idx[a], idx[b]
        D[i, j] = D[j, i] = float(np.mean(ds))
        M[i, j] = M[j, i] = True
        W[i, j] = W[j, i] = 1.0 / np.std(ds) if len(ds) > 1 and np.std(ds) > 1e-6 else 10.0
    stats = {
        "ids": ids,
        "pairs_measured": int(M.sum() // 2),
        "pairs_total": n * (n - 1) // 2,
        "fails": fails,
        "ranges_parsed": len(rows),
    }
    return D, M, W, stats


def _dop_peor_direccion(A2, margin=0.2, n=13):
    """DOP 2D en la peor direccion (invariante a rotacion del marco local).

    Para cada punto de una malla sobre el bbox de las anclas: G = U^T U con
    U = vectores unitarios ancla->punto (se omiten anclas a <0.3 m). El DOP
    en la peor direccion es 1/sqrt(min autovalor de G). Devuelve (mediana,
    p95). Si algun punto tiene <3 anclas visibles cuenta como infinito."""
    A2 = np.asarray(A2, float)
    lo, hi = A2.min(0), A2.max(0)
    xs = np.linspace(lo[0] + margin, hi[0] - margin, n)
    ys = np.linspace(lo[1] + margin, hi[1] - margin, n)
    vals = []
    for x in xs:
        for y in ys:
            U = A2 - np.array([x, y])
            d = np.linalg.norm(U, axis=1)
            k = d > 0.3
            if k.sum() < 3:
                vals.append(np.inf)
                continue
            U = U[k] / d[k, None]
            ev = np.linalg.eigvalsh(U.T @ U)
            vals.append(np.inf if ev[0] <= 1e-12 else 1.0 / np.sqrt(ev[0]))
    vals = np.array(vals)
    return float(np.median(vals)), float(np.percentile(vals, 95))


def geometry_gate(A_est, D, M):
    """Puerta de geometria. Devuelve (ok, informe).

    A_est: mapa local refinado (n x 3). Una geometria insuficiente NO produce
    config: se devuelve ok=False con los motivos para la app ("geometria
    insuficiente: ..."), nunca una config de compromiso.
    """
    A_est = np.asarray(A_est, float)
    n = len(A_est)
    motivos = []
    if n < 4:
        motivos.append("anclas insuficientes: %d (<4)" % n)
    pairs_per = M.sum(axis=1)
    if n and (pairs_per < GATE_MIN_PAIRS_PER_ANCHOR).any():
        malas = [i for i in range(n) if pairs_per[i] < GATE_MIN_PAIRS_PER_ANCHOR]
        motivos.append("anclas sin pares suficientes (<%d): %s"
                       % (GATE_MIN_PAIRS_PER_ANCHOR, malas))
    total = n * (n - 1) // 2
    if total:
        missing = 1.0 - (M.sum() // 2) / total
        if missing > GATE_MAX_MISSING_FRAC:
            motivos.append("demasiados pares ausentes: %.0f%% (>%.0f%%)"
                           % (100 * missing, 100 * GATE_MAX_MISSING_FRAC))
    if n >= 2:
        P = A_est - A_est.mean(axis=0)
        span = P[:, :2].max(axis=0) - P[:, :2].min(axis=0)
        if (span < GATE_MIN_SPAN_XY).any():
            motivos.append("extension en planta insuficiente: %.2f x %.2f m (<%0.1f m)"
                           % (span[0], span[1], GATE_MIN_SPAN_XY))
        sv = np.linalg.svd(P[:, :2], compute_uv=False)
        if sv[0] > 1e-9 and sv[-1] / sv[0] < GATE_MIN_SV_RATIO:
            motivos.append("anclas casi colineales (razon singular %.4f <%.2f)"
                           % (sv[-1] / sv[0], GATE_MIN_SV_RATIO))
    if n >= 3:
        med, p95 = _dop_peor_direccion(A_est[:, :2])
        if med > GATE_MAX_DOP_MED or p95 > GATE_MAX_DOP_P95:
            motivos.append("geometria insuficiente (DOP peor direccion: mediana %.2f, "
                           "p95 %.2f; limites %.1f/%.1f): tipico de pasillo estrecho "
                           "o anclas en linea"
                           % (med, p95, GATE_MAX_DOP_MED, GATE_MAX_DOP_P95))
    return (not motivos), motivos


def kabsch_frame(P_local, Q_house):
    """Alinea el mapa local 3D al marco casa con 3 registros (ARCore).

    P_local: (3,3) puntos de la triada registrada en el marco local (las
    mismas posiciones donde la app capturo las poses del tag).
    Q_house: (3,3) poses (x,y,z) en el marco casa que devuelve ARCore: su
    marco va ALINEADO A GRAVEDAD, asi el ajuste 3D fija tambien la vertical
    (el mapa local de MDS/refinado tiene ejes arbitrarios; con un ajuste 2D
    la z quedaria sin referencia).

    La quiralidad la fijan los propios registros: se ajusta el mapa tal cual
    y reflejado en z local, y gana el de menor residual en la triada (un
    mapa en espejo no encaja con rotacion propia). Nunca se mira la verdad.

    Devuelve (R 3x3, t 3, reflejado)."""
    P = np.asarray(P_local, float)
    Q = np.asarray(Q_house, float)
    if P.shape != (3, 3) or Q.shape != (3, 3):
        raise ValueError("la triada registrada exige 3 puntos 3D locales y 3 de casa")
    for T, nombre in ((P, "local"), (Q, "casa")):
        area = np.linalg.norm(np.cross(T[1] - T[0], T[2] - T[0]))
        if area < 1e-9:
            raise ValueError("triada %s colineal: no fija el marco" % nombre)

    def fit(Pc):
        pc, qc = Pc.mean(0), Q.mean(0)
        U, _, Vt = np.linalg.svd((Pc - pc).T @ (Q - qc))
        R = Vt.T @ U.T
        if np.linalg.det(R) < 0:  # rotacion propia
            U[:, -1] *= -1
            R = Vt.T @ U.T
        t = qc - pc @ R.T
        resid = float(np.linalg.norm(Pc @ R.T + t - Q))
        return R, t, resid

    F = np.diag([1.0, 1.0, -1.0])
    R0, t0, r0 = fit(P)
    R1, t1, r1 = fit(P @ F)
    if r1 < r0:
        return R1 @ F, t1, True
    return R0, t0, False


def apply_frame(A_local, R, t):
    """Aplica el marco casa 3D al mapa local (n x 3)."""
    A = np.asarray(A_local, float)
    return A @ R.T + t


def build_house_config(A_house, ids, src="house-setup", version=CFG_VERSION,
                       rooms=None, unconfirmed=None):
    """Config versionada por casa. Compatible con POST /config/anchors."""
    A = np.asarray(A_house, float)
    return {
        "v": int(version),
        "src": str(src),
        "anchors": [
            {"id": int(a), "x": round(float(x), 3), "y": round(float(y), 3),
             "z": round(float(z), 3)}
            for a, (x, y, z) in zip(ids, A)
        ],
        "rooms": rooms or [],
        "unconfirmed": unconfirmed or [],
    }


def validate_house_config(cfg, num_anchors=None):
    """Mismos limites fail-closed que el firmware. Devuelve lista de errores."""
    errores = []
    if not isinstance(cfg, dict):
        return ["la config no es un objeto"]
    if cfg.get("v") != CFG_VERSION:
        errores.append("version no soportada: %r (esperada %d)"
                       % (cfg.get("v"), CFG_VERSION))
    anchors = cfg.get("anchors")
    if not isinstance(anchors, list) or not anchors:
        errores.append("sin anclas")
        return errores
    if num_anchors is not None and len(anchors) != num_anchors:
        errores.append("anclas %d != NUM_ANCHORS %d" % (len(anchors), num_anchors))
    seen = set()
    for a in anchors:
        try:
            i, x, y, z = int(a["id"]), float(a["x"]), float(a["y"]), float(a["z"])
        except (KeyError, TypeError, ValueError):
            errores.append("ancla mal formada: %r" % (a,))
            continue
        if i in seen:
            errores.append("id duplicado: %d" % i)
        seen.add(i)
        if abs(x) > CFG_BOUNDS_XY or abs(y) > CFG_BOUNDS_XY:
            errores.append("ancla %d fuera de bounds xy: (%.2f, %.2f)" % (i, x, y))
        if not (CFG_BOUNDS_Z[0] <= z <= CFG_BOUNDS_Z[1]):
            errores.append("ancla %d fuera de bounds z: %.2f" % (i, z))
    for r in cfg.get("rooms", []):
        if r.get("status") == "no comprobada" and not r.get("motivo"):
            errores.append("habitacion no comprobada sin motivo: %r" % (r,))
    return errores


def autocal_from_dump(text, ids=None, seed=1, starts=6):
    """Volcado A2A -> mapa local refinado + puerta de geometria.

    Devuelve dict con ok, motivos (si no ok), A_local, rmse_pares (residual
    medio del ajuste a las distancias medidas) y stats del parseo."""
    D, M, W, stats = parse_a2a_jsonl(text, ids=ids)
    n = len(stats["ids"])
    if n == 0 or stats["pairs_measured"] == 0:
        return {"ok": False, "motivos": ["volcado sin pares utiles"], "stats": stats}
    # Cierre previo: una ancla sorda o casi sorda NO entra en el ajuste (MDS
    # no puede situarla) y la config no se publica sin ella: se informa.
    sordas = [stats["ids"][i] for i in range(n)
              if M.sum(axis=1)[i] < GATE_MIN_PAIRS_PER_ANCHOR]
    if sordas:
        return {"ok": False,
                "motivos": ["anclas sin pares suficientes (<%d): %s"
                            % (GATE_MIN_PAIRS_PER_ANCHOR, sordas)],
                "stats": stats}
    P0 = mds_init(D, M, dim=3)
    A_local, _ = refine_multi(P0, D, M, W, estimate_bias=False, seed=seed, starts=starts)
    ok, motivos = geometry_gate(A_local, D, M)
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n) if M[i, j]]
    resid = [abs(np.linalg.norm(A_local[i] - A_local[j]) - D[i, j]) for i, j in pairs]
    return {
        "ok": ok, "motivos": motivos, "A_local": A_local, "D": D, "M": M,
        "rmse_pares": float(np.sqrt(np.mean(np.square(resid)))) if resid else float("nan"),
        "stats": stats,
    }


def detect_moved_anchor(cfg, text, resid_thr=MOVED_ANCHOR_RESID):
    """Nuevo volcado A2A contra la config vigente: detecta ancla movida.

    Devuelve (sospechosas, residuales_por_par). Si una ancla concentra
    residuales > resid_thr en todos sus pares, la config NO se reaplica a
    ciegas: la app la marca no confirmada y pide repetir el alta."""
    ids = [a["id"] for a in cfg["anchors"]]
    A = np.array([[a["x"], a["y"], a["z"]] for a in cfg["anchors"]], float)
    D, M, _, stats = parse_a2a_jsonl(text, ids=ids)
    idx = {a: k for k, a in enumerate(ids)}
    resid_pairs = {}
    acum = {k: [] for k in range(len(ids))}
    n = len(ids)
    for i in range(n):
        for j in range(i + 1, n):
            if not M[i, j]:
                continue
            r = abs(np.linalg.norm(A[i] - A[j]) - D[i, j])
            resid_pairs[(ids[i], ids[j])] = r
            acum[i].append(r)
            acum[j].append(r)
    sospechosas = []
    for k, rs in acum.items():
        if rs and np.mean(rs) > resid_thr and min(rs) > resid_thr / 2:
            sospechosas.append(ids[k])
    return sospechosas, resid_pairs


# ---------- paseo de ensenanza (aprendizaje de habitaciones) ----------

def learn_rooms(walks, min_pts=MIN_WALK_PTS, min_area=MIN_HULL_AREA):
    """Aprende el mapa de habitaciones desde el paseo de ensenanza.

    walks: dict nombre -> (m,2) posiciones xy REALES del tag durante el
    paseo por esa habitacion. Una habitacion con <min_pts muestras o
    envolvente degenerada queda "zona no comprobada" (con motivo): el
    sistema nunca inventa limites.

    Devuelve (habitaciones, no_comprobadas): listas de dicts para la config.
    """
    rooms, unconfirmed = [], []
    for nombre, pts in walks.items():
        P = np.asarray(pts, float)[:, :2]
        if len(P) < min_pts:
            unconfirmed.append({
                "name": nombre, "status": "zona no comprobada",
                "motivo": "paseo con %d muestras (<%d)" % (len(P), min_pts),
            })
            continue
        try:
            hull = ConvexHull(P)
        except Exception:
            unconfirmed.append({
                "name": nombre, "status": "zona no comprobada",
                "motivo": "envolvente degenerada (paseo sin area)",
            })
            continue
        if hull.volume < min_area:  # en 2D volume == area
            unconfirmed.append({
                "name": nombre, "status": "zona no comprobada",
                "motivo": "area aprendida %.2f m2 (<%.1f)" % (hull.volume, min_area),
            })
            continue
        rooms.append({
            "name": nombre,
            "hull": P[hull.vertices].round(3).tolist(),
            "area": round(float(hull.volume), 2),
            "muestras": len(P),
        })
    return rooms, unconfirmed


def _inside_hull(hull_pts, p):
    """Punto en poligono convexo (hull en orden de vertices, CCW o CW)."""
    H = np.asarray(hull_pts, float)
    sign = 0
    for i in range(len(H)):
        a, b = H[i], H[(i + 1) % len(H)]
        cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        if abs(cross) < 1e-12:
            continue
        s = 1 if cross > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def classify_room(rooms, p):
    """Habitacion de un punto xy. Fuera de toda envolvente aprendida ->
    NO_CONFIRMADA. Nunca se inventa una habitacion."""
    p = np.asarray(p, float)[:2]
    for r in rooms:
        if _inside_hull(r["hull"], p):
            return r["name"]
    return NO_CONFIRMADA
