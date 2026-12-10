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
  4. marco casa: >=4 poses del tag registradas con ARCore en la app familia
     NO coplanares (3 puntos son siempre coplanares y no fijan la
     quiralidad) -> Kabsch rotacion propia + traslacion; ajustes ambiguos
     o de alto residual se rechazan [kabsch_frame]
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
import math

import numpy as np
from scipy.spatial import ConvexHull

from anchor_autocal import mds_init, refine_multi, procrustes_rmse

# Mismos limites que el firmware (uwb_tag.ino, PR #224): |x,y| <= 50 m,
# z en [-1, 10] m. La app los reaplicara; el pipeline valida antes de subir.
CFG_BOUNDS_XY = 50.0
CFG_BOUNDS_Z = (-1.0, 10.0)
CFG_VERSION = 1

# Perfil de anclas del firmware del tag: ID_PONG[NUM_ANCHORS] en
# uwb_tag.ino (linea `int ID_PONG[NUM_ANCHORS] = {1, 2, 3, 4, 5, 6};`).
# El POST /config/anchors guarda por posicion en este array; si cambia en
# el firmware, cambia aqui (el test end-to-end lo fija con IDs concretos).
TAG_ID_PONG = [1, 2, 3, 4, 5, 6]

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


def _es_id_valido(v):
    # Los IDs de ancla viajan en UN BYTE de la trama UWB (sender/dest en
    # anchor.ino y uwb_tag.ino): fuera de 1..255 es una fila corrupta.
    return (isinstance(v, int) and not isinstance(v, bool)
            and 1 <= v <= 255)


def _es_finito(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        # Entero JSON valido pero fuera del rango de float (p.ej. 10**400):
        # math.isfinite lanza OverflowError al convertir. Es una fila mala:
        # se descarta, nunca se propaga la excepcion (garantia fail-closed).
        return False


def parse_a2a_jsonl(text, ids=None, max_plausible=80.0, min_ranges=2):
    """Volcado JSONL del modo mantenimiento (firmware anchor.ino, PR #223) ->
    (D, M, W, stats). Formato exacto emitido por el sketch:
      {"type":"a2a_range","from":i,"to":j,"d_m":d,"rssi_dbm":r,"fp_dbm":f,"round":k}
      {"type":"a2a_fail","from":i,"to":j,"reason":"...","round":k}
      {"type":"a2a_session","event":"start|done|aborted",...}
    Validacion fila a fila, fail-closed: cualquier fila mal formada (no
    objeto, campos ausentes, IDs no enteros >=1 o repetidos, distancia no
    finita o no positiva) se DESCARTA sin abortar el parseo ni lanzar
    excepciones; stats["filas_descartadas"] las contabiliza.

    ids: lista de IDs de ancla esperados (1-based, orden = indice interno).
         Si None, se infieren de las filas validas (ordenados).
    min_ranges: pares con menos medias utiles se tratan como ausentes.
    """
    rows = []
    fails = {}
    descartadas = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            # JSONDecodeError (subclase de ValueError): linea corrupta del
            # volcado. ValueError generico: un entero decimal que supera el
            # limite de digitos de CPython (sys.get_int_max_str_digits)
            # aborta la conversion ANTES de _es_finito. Ambos: se descarta
            # la fila, nunca se propaga (garantia fail-closed por fila).
            descartadas += 1
            continue
        if not isinstance(r, dict):
            descartadas += 1
            continue
        t = r.get("type")
        if t == "a2a_range":
            a, b, d = r.get("from"), r.get("to"), r.get("d_m")
            if not (_es_id_valido(a) and _es_id_valido(b) and a != b
                    and _es_finito(d)):
                descartadas += 1
                continue
            d = float(d)
            if not (0.0 < d <= max_plausible):
                descartadas += 1
                continue  # el firmware ya descarta implausibles; doble cierre
            rssi = r.get("rssi_dbm")
            rows.append((a, b, d, float(rssi) if _es_finito(rssi) else 0.0))
        elif t == "a2a_fail":
            a, b = r.get("from"), r.get("to")
            if not (_es_id_valido(a) and _es_id_valido(b)):
                descartadas += 1
                continue
            key = tuple(sorted((a, b)))
            fails[key] = fails.get(key, 0) + 1
        # a2a_session y otros tipos: metadatos, no aportan pares
    if ids is None:
        ids = sorted({a for a, b, _, _ in rows} | {b for a, b, _, _ in rows}
                     | {a for a, b in fails} | {b for a, b in fails})
    idx = {a: k for k, a in enumerate(ids)}
    n = len(ids)
    acc = {}
    for a, b, d, _ in rows:
        if a not in idx or b not in idx:
            descartadas += 1
            continue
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
        "filas_descartadas": descartadas,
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


def geometry_gate(A_est, D, M, plano_principal=False):
    """Puerta de geometria. Devuelve (ok, informe).

    A_est: mapa de anclas (n x 3). Llamar DESPUES de fijar el marco casa
    (registro ARCore): entonces xy es el plano real del suelo y z la
    vertical, y la puerta acredita tambien las alturas (z dentro de los
    limites del firmware y con algo de extension). Con plano_principal=True
    (sin registro) xy se toma como el plano de las 2 primeras componentes
    principales del mapa: metricamente equivalente para el DOP, pero las
    alturas NO quedan acreditadas (el marco local tiene ejes arbitrarios).

    Una geometria insuficiente NO produce config: se devuelve ok=False con
    los motivos para la app, nunca una config de compromiso.
    """
    A_est = np.asarray(A_est, float)
    if plano_principal:
        C = A_est - A_est.mean(axis=0)
        _, _, Vt = np.linalg.svd(C, full_matrices=False)
        A_est = C @ Vt.T  # ejes = componentes principales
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
    if n and not plano_principal:
        # Con el marco casa fijado, z es la vertical real: acreditar alturas.
        z = A_est[:, 2]
        if (z < CFG_BOUNDS_Z[0]).any() or (z > CFG_BOUNDS_Z[1]).any():
            motivos.append("alturas fuera de los limites del firmware "
                           "(z en [%.1f, %.1f]): rango [%.2f, %.2f]"
                           % (CFG_BOUNDS_Z[0], CFG_BOUNDS_Z[1], z.min(), z.max()))
    return (not motivos), motivos


def kabsch_frame(P_local, Q_house, max_resid=0.30, min_singular_rel=0.02):
    """Alinea el mapa local 3D al marco casa con >=4 registros NO COPLANARES.

    P_local: (n,3) puntos registrados en el marco local (las posiciones del
    mapa donde la app capturo las poses del tag con ARCore).
    Q_house: (n,3) poses (x,y,z) en el marco casa que devuelve ARCore; su
    marco va ALINEADO A GRAVEDAD, asi el ajuste 3D fija tambien la vertical
    (el mapa local de MDS/refinado tiene ejes arbitrarios).

    Por que >=4 y no coplanares: 3 puntos son siempre coplanares y ambas
    quiralidades ajustan la triada con residual ~0 (la reflexion a traves
    del plano de la triada no cambia sus distancias), asi que el residual
    de 3 puntos NUNCA distingue el espejo. Con una 4a correspondencia fuera
    del plano la quiralidad si cambia el residual y queda fijada por los
    datos. La app pide 4 registros (p. ej. 3 anclas + 1 punto de suelo, o
    "registra una etiqueta mas en otra altura").

    Fail-closed: lanza ValueError si hay <4 puntos, si son coplanares (en
    cualquiera de los dos marcos; umbral relativo al tamaño) o si el mejor
    ajuste supera max_resid metros por punto (registro mal hecho: mejor
    rechazar que publicar un marco torcido).

    Devuelve (R 3x3, t 3, reflejado, rmse)."""
    P = np.asarray(P_local, float)
    Q = np.asarray(Q_house, float)
    if P.shape != Q.shape or P.ndim != 2 or P.shape[1] != 3:
        raise ValueError("registros locales y de casa con la misma forma (n,3)")
    n = len(P)
    if n < 4:
        raise ValueError("el registro exige >=4 puntos no coplanares "
                         "(3 puntos son siempre coplanares y no fijan la quiralidad)")
    for T, nombre in ((P, "local"), (Q, "casa")):
        C = T - T.mean(0)
        sv = np.linalg.svd(C, compute_uv=False)
        if sv[0] < 1e-9 or sv[-1] < min_singular_rel * sv[0]:
            raise ValueError("registros %s coplanares o degenerados: no fijan "
                             "la quiralidad (hace falta un punto fuera del plano)"
                             % nombre)

    def fit(Pc):
        pc, qc = Pc.mean(0), Q.mean(0)
        U, _, Vt = np.linalg.svd((Pc - pc).T @ (Q - qc))
        R = Vt.T @ U.T
        if np.linalg.det(R) < 0:  # rotacion propia
            U[:, -1] *= -1
            R = Vt.T @ U.T
        t = qc - pc @ R.T
        resid = Pc @ R.T + t - Q
        return R, t, float(np.sqrt(np.mean(np.sum(resid ** 2, axis=1))))

    F = np.diag([1.0, 1.0, -1.0])
    R0, t0, r0 = fit(P)
    R1, t1, r1 = fit(P @ F)
    if r1 < r0:
        R, t, rmse, reflejado = R1 @ F, t1, r1, True
    else:
        R, t, rmse, reflejado = R0, t0, r0, False
    if rmse > max_resid:
        raise ValueError("ajuste de alto residual (%.3f m > %.2f m): registro "
                         "ambiguo o mal hecho, repetir el registro" % (rmse, max_resid))
    return R, t, reflejado, rmse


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


def config_to_post_body(cfg, perfil=TAG_ID_PONG):
    """Adaptador explicito: config interna de casa -> cuerpo EXACTO del
    POST /config/anchors del firmware (PR #224):
      {"version": N>=1, "source": str, "anchors": [[x,y,z], ...]}
    El firmware guarda las ternas por POSICION: el indice i del array es la
    ancla perfil[i] (ID_PONG en uwb_tag.ino). Por eso el perfil se exige
    ANTES de convertir: los IDs de la config deben ser exactamente los del
    perfil (mismo conjunto, sin duplicados) y las ternas salen en el ORDEN
    del perfil. Un conjunto distinto con el mismo numero de anclas (p.ej.
    [1,2,3,4,6,7] contra el perfil [1,2,3,4,5,6]) asignaria las ultimas
    ternas a anclas equivocadas SIN error en el tag: ValueError aqui,
    fail-closed. Es el unico punto donde se traduce el formato: la app lo
    usa tal cual y el test end-to-end fija el contrato con IDs concretos."""
    por_id = {}
    for a in cfg["anchors"]:
        # El ID se valida en su valor ORIGINAL: int(5.9) == 5 convertiria la
        # terna de una ancla inexistente en la del 5 (caso de auditoria).
        # Solo enteros JSON reales, sin bool ni coercion.
        v = a.get("id") if isinstance(a, dict) else None
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError("id de ancla no entero: %r" % (v,))
        i = v
        if i in por_id:
            raise ValueError("id de ancla duplicado: %d" % i)
        por_id[i] = a
    if sorted(por_id) != sorted(perfil):
        raise ValueError(
            "la config no casa con el perfil del tag %s: IDs %s"
            % (list(perfil), sorted(por_id)))
    return {
        "version": int(cfg["v"]),
        "source": str(cfg["src"]),
        "anchors": [[float(por_id[i]["x"]), float(por_id[i]["y"]),
                     float(por_id[i]["z"])] for i in perfil],
    }


def validate_house_config(cfg, num_anchors=None, perfil=None):
    """Mismos limites fail-closed que el firmware. Devuelve lista de errores.
    perfil: lista de IDs del firmware (ID_PONG); si se pasa, los IDs de la
    config deben ser EXACTAMENTE ese conjunto (ver config_to_post_body)."""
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
            if not isinstance(a["id"], int) or isinstance(a["id"], bool):
                # sin coercion: 5.9 o "5" no son el ancla 5 (auditoria)
                errores.append("id de ancla no entero: %r" % (a.get("id"),))
                continue
            i, x, y, z = a["id"], float(a["x"]), float(a["y"]), float(a["z"])
        except (KeyError, TypeError, ValueError, OverflowError):
            # OverflowError: entero JSON enorme no convertible a float
            errores.append("ancla mal formada: %r" % (a,))
            continue
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            errores.append("ancla %d con coordenada no finita" % i)
            continue
        if i in seen:
            errores.append("id duplicado: %d" % i)
        seen.add(i)
        if abs(x) > CFG_BOUNDS_XY or abs(y) > CFG_BOUNDS_XY:
            errores.append("ancla %d fuera de bounds xy: (%.2f, %.2f)" % (i, x, y))
        if not (CFG_BOUNDS_Z[0] <= z <= CFG_BOUNDS_Z[1]):
            errores.append("ancla %d fuera de bounds z: %.2f" % (i, z))
    if perfil is not None and sorted(seen) != sorted(perfil):
        errores.append("IDs %s no casan con el perfil del tag %s"
                       % (sorted(seen), list(perfil)))
    for r in cfg.get("rooms", []):
        if r.get("status") == "no comprobada" and not r.get("motivo"):
            errores.append("habitacion no comprobada sin motivo: %r" % (r,))
    return errores


def autocal_from_dump(text, ids=None, seed=1, starts=6,
                      registros_local=None, registros_casa=None):
    """Volcado A2A -> mapa local refinado -> (opcional) marco casa -> puerta.

    Si se pasan registros (registros_local en el marco local, registros_casa
    las poses ARCore), el marco casa se fija con kabsch_frame (>=4 no
    coplanares) ANTES de la puerta: la puerta evalua la geometria ya en el
    marco real, con la vertical fijada, no en los ejes arbitrarios del mapa
    local. Sin registro, la puerta trabaja sobre el plano principal del mapa
    (2 primeras componentes principales: metricamente equivalente, ejes
    arbitrarios) y las alturas quedan sin acreditar (motivo informativo).

    Devuelve dict con ok, motivos (si no ok), A_local, A_casa (si hubo
    registro), frame=(R,t,reflejado,rmse), rmse_pares y stats del parseo."""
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
    A_casa = None
    frame = None
    if registros_local is not None or registros_casa is not None:
        R, t, reflejado, rmse = kabsch_frame(registros_local, registros_casa)
        A_casa = apply_frame(A_local, R, t)
        frame = (R, t, reflejado, rmse)
        ok, motivos = geometry_gate(A_casa, D, M)
    else:
        ok, motivos = geometry_gate(A_local, D, M, plano_principal=True)
        motivos = list(motivos)
        if ok:
            motivos = motivos  # sin registro: alturas no acreditadas
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n) if M[i, j]]
    resid = [abs(np.linalg.norm(A_local[i] - A_local[j]) - D[i, j]) for i, j in pairs]
    return {
        "ok": ok, "motivos": motivos, "A_local": A_local, "A_casa": A_casa,
        "frame": frame, "D": D, "M": M,
        "rmse_pares": float(np.sqrt(np.mean(np.square(resid)))) if resid else float("nan"),
        "stats": stats,
    }


def detect_moved_anchor(cfg, text, resid_thr=MOVED_ANCHOR_RESID):
    """Nuevo volcado A2A contra la config vigente: detecta ancla movida.

    Devuelve {"movidas", "sin_datos", "residuales"}: "movidas" concentra
    residuales > resid_thr en todos sus pares (la config NO se reaplica a
    ciegas: la app la marca no confirmada y pide repetir el alta);
    "sin_datos" no aparece en el volcado nuevo: NO es "no movida", es no
    comprobada."""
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
    sin_datos = []
    for k, rs in acum.items():
        if len(rs) < GATE_MIN_PAIRS_PER_ANCHOR:
            # La ancla no aparece en el volcado nuevo: no es "no movida", es
            # NO COMPROBADA. La app la trata como zona no comprobada, nunca
            # como confirmacion de que la config sigue bien.
            sin_datos.append(ids[k])
        elif np.mean(rs) > resid_thr and min(rs) > resid_thr / 2:
            sospechosas.append(ids[k])
    return {"movidas": sospechosas, "sin_datos": sin_datos,
            "residuales": resid_pairs}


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
    """Habitacion de un punto xy. Fuera de toda envolvente aprendida, o en
    el SOLAPE de dos o mas (poligonos que se pisan: el paseo no separo las
    zonas), -> NO_CONFIRMADA. Nunca se inventa una habitacion ni se elige
    la primera que coincide."""
    p = np.asarray(p, float)[:2]
    hits = [r["name"] for r in rooms if _inside_hull(r["hull"], p)]
    if len(hits) == 1:
        return hits[0]
    return NO_CONFIRMADA
