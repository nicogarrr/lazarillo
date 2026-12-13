"""Observabilidad de la altura (z) de un fix UWB por rangos, en el host.

Un solver de rangos siempre devuelve *un* numero z si la geometria no es
singular en coma flotante, pero eso no significa que la z este medida:

1. Amplificacion de ruido: si todas las anclas estan a alturas parecidas
   vistas desde el tag, la componente vertical del jacobiano casi no varia
   entre anclas y el ruido de rango se amplifica en z (CRLB sigma_z grande).
   La z devuelta puede estar a metros de la real con residuos pequenos.
2. Ambiguedad especular: si las anclas son (casi) coplanares, el punto
   espejo respecto al plano de anclas produce (casi) los mismos rangos.
   El CRLB local puede ser pequeno y aun asi el solver puede converger al
   espejo. Solo es inocuo si el espejo cae fuera de la banda de alturas
   plausible del tag (p. ej. anclas en el techo: espejo sobre el techo)
   o si su z casi coincide con la estimada (plano casi vertical).

Este modulo es la puerta que decide si la z refinada puede usarse aguas
abajo (reglas de altura/caida) o debe anularse conservando x/y, igual que
ya se hace con ``z_clamped`` del firmware. Es stdlib pura, sin red, y
falla cerrado: entrada invalida -> no observable, nunca excepcion.

Umbrales por defecto, de Indoor-UWB/docs/PROTOCOLO_Z.md (propuesta
revisable, pendiente de captura real): RMSE de z <= 0,25 m. La sigma que
manda es la declarada por rango (``uncertainty_m``), no una inventada.
"""
import math

SIGMA_Z_MAX_M = 0.25
# Banda de alturas plausible del tag sobre el suelo del frame (m). Un
# espejo dentro de esta banda es una posicion alternativa creible.
Z_BAND_M = (-0.05, 2.75)
# RMS de distancia de las anclas a su plano de mejor ajuste por debajo del
# cual la geometria se trata como coplanar a efectos del espejo.
COPLANAR_RMS_MAX_M = 0.05
# Si la z espejo dista menos que esto de la estimada, la ambiguedad no
# puede mover la decision de altura: no se rechaza por espejo.
MIRROR_Z_SEPARATION_MIN_M = 0.30


def _finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def _inv3(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    A = e * i - f * h
    B = -(d * i - f * g)
    C = d * h - e * g
    det = a * A + b * B + c * C
    scale = max(abs(a), abs(e), abs(i), 1e-300)
    if not math.isfinite(det) or abs(det) <= 1e-12 * scale ** 3:
        return None
    return [
        [A / det, -(b * i - c * h) / det, (b * f - c * e) / det],
        [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
        [C / det, -(a * h - b * g) / det, (a * e - b * d) / det],
    ]


def _jacobi_eigen_symmetric(m):
    """Autovalores/vectores de una matriz simetrica 3x3 (Jacobi clasico).

    Devuelve (valores, vectores) con vectores[k] el autovector unidad de
    valores[k]. Determinista, sin dependencias.
    """
    a = [row[:] for row in m]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]

    def mm(x, y):
        return [[sum(x[i][k] * y[k][j] for k in range(3))
                 for j in range(3)] for i in range(3)]

    for _ in range(100):
        # mayor elemento fuera de la diagonal
        p, q, mx = 0, 1, abs(a[0][1])
        if abs(a[0][2]) > mx:
            p, q, mx = 0, 2, abs(a[0][2])
        if abs(a[1][2]) > mx:
            p, q, mx = 1, 2, abs(a[1][2])
        if mx < 1e-15:
            break
        # Rotacion R (plano p,q) con A' = R^T A R y a'[p][q] = 0:
        # phi = atan2(2*a_pq, a_qq - a_pp) / 2 para esta convencion de R.
        phi = 0.5 * math.atan2(2.0 * a[p][q], a[q][q] - a[p][p])
        c, s = math.cos(phi), math.sin(phi)
        r = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
        r[p][p] = c
        r[q][q] = c
        r[p][q] = s
        r[q][p] = -s
        rt = [[r[j][i] for j in range(3)] for i in range(3)]
        a = mm(rt, mm(a, r))
        v = mm(v, r)
    values = [a[i][i] for i in range(3)]
    vectors = []
    for i in range(3):
        vec = [v[0][i], v[1][i], v[2][i]]
        n = math.sqrt(sum(x * x for x in vec)) or 1.0
        vectors.append([x / n for x in vec])
    return values, vectors


def assess_z(anchors, position, sigmas=None, sigma_z_max_m=SIGMA_Z_MAX_M,
             z_band_m=Z_BAND_M, coplanar_rms_max_m=COPLANAR_RMS_MAX_M):
    """Decide si la z de ``position`` esta medida por estos rangos.

    anchors: secuencia de [x, y, z] (m) de las anclas *usadas* (sin las
    rechazadas por el solver). sigmas: incertidumbre declarada por rango
    (m), misma longitud; si es None se usa 0,05 m solo como referencia de
    GDOP y la puerta sigma no puede aprobar (sin sigma declarada no hay
    afirmacion de exactitud: status UNKNOWN_SIGMA, no observable).
    """
    out = {'status': 'NOT_OBSERVABLE', 'observable': False,
           'reason': 'invalid_input', 'sigma_z_m': None, 'gdop_z': None,
           'mirror_z_m': None, 'mirror_plausible': False,
           'anchor_plane_rms_m': None, 'n_anchors': 0,
           'sigma_z_max_m': sigma_z_max_m}
    try:
        pts = [[float(v) for v in a] for a in anchors]
        pos = [float(v) for v in position]
        if len(pos) != 3 or any(len(a) != 3 for a in pts):
            return out
        if not all(_finite(v) for a in pts for v in a) or \
                not all(_finite(v) for v in pos):
            return out
        if not (_finite(sigma_z_max_m) and sigma_z_max_m > 0):
            return out
        lo, hi = float(z_band_m[0]), float(z_band_m[1])
        if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            return out
        out['n_anchors'] = len(pts)
        if len(pts) < 4:
            out['reason'] = 'insufficient_anchors'
            return out
        if sigmas is None:
            sig = [0.05] * len(pts)
            declared = False
        else:
            sig = [float(s) for s in sigmas]
            declared = True
            if len(sig) != len(pts) or not all(
                    _finite(s) and s > 0 for s in sig):
                return out
        # Jacobiano de rangos y matriz de informacion ponderada.
        info = [[0.0] * 3 for _ in range(3)]
        for a, s in zip(pts, sig):
            d = [pos[k] - a[k] for k in range(3)]
            r = math.sqrt(sum(x * x for x in d))
            if r < 1e-6:
                out['reason'] = 'tag_on_anchor'
                return out
            u = [x / r for x in d]
            w = 1.0 / (s * s)
            for i in range(3):
                for j in range(3):
                    info[i][j] += w * u[i] * u[j]
        cov = _inv3(info)
        if cov is None or cov[2][2] < 0 or not math.isfinite(cov[2][2]):
            out['reason'] = 'singular_geometry'
            return out
        sigma_z = math.sqrt(cov[2][2])
        sig_ref = sorted(sig)[len(sig) // 2]
        out['sigma_z_m'] = sigma_z
        out['gdop_z'] = sigma_z / sig_ref if sig_ref > 0 else None
        # Plano de mejor ajuste de las anclas y punto espejo.
        cen = [sum(a[k] for a in pts) / len(pts) for k in range(3)]
        scatter = [[sum((a[i] - cen[i]) * (a[j] - cen[j]) for a in pts)
                    / len(pts) for j in range(3)] for i in range(3)]
        values, vectors = _jacobi_eigen_symmetric(scatter)
        kmin = min(range(3), key=lambda k: values[k])
        plane_rms = math.sqrt(max(values[kmin], 0.0))
        out['anchor_plane_rms_m'] = plane_rms
        normal = vectors[kmin]
        dist = sum((pos[k] - cen[k]) * normal[k] for k in range(3))
        mirror = [pos[k] - 2.0 * dist * normal[k] for k in range(3)]
        out['mirror_z_m'] = mirror[2]
        mirror_plausible = (
            plane_rms <= coplanar_rms_max_m
            and lo <= mirror[2] <= hi
            and abs(mirror[2] - pos[2]) > MIRROR_Z_SEPARATION_MIN_M)
        out['mirror_plausible'] = bool(mirror_plausible)
        if mirror_plausible:
            out['reason'] = 'mirror_ambiguity'
            return out
        if not declared:
            out['status'] = 'UNKNOWN_SIGMA'
            out['reason'] = 'sigma_not_declared'
            return out
        if sigma_z > sigma_z_max_m:
            out['reason'] = 'sigma_z'
            return out
        out['status'] = 'OBSERVABLE'
        out['observable'] = True
        out['reason'] = 'ok'
        return out
    except (TypeError, ValueError, IndexError, KeyError):
        return out
