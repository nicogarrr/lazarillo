#!/usr/bin/env python3
"""court_frame.py - MARCO DE PISTA INDOOR por esquinas y lineas [SIMULADO].

Construye la transformacion semejanza 2D (rotacion + traslacion + escala
opcional) entre el marco UWB de las anclas y el marco de la pista, a partir
de puntos de control medidos:

  - ESQUINAS: puntos medidos cuyas coordenadas de pista son conocidas
    (esquinas, centro, puntos de penalti del modelo).
  - LINEAS: dos puntos medidos sobre una linea reglamentaria conocida
    (banda, linea de fondo, linea de medio campo). Cada par de lineas
    medidas cuyas lineas de pista se cruzan aporta una esquina extra de
    control (interseccion). Recomendado por tools/scan-room/README.md:
    en pista el registro por paredes es debil; usar esquinas/intersecciones
    de lineas replanteadas y varias bases medidas.

TODO ES SIMULADO: ninguna esquina ni linea de una pista real se ha medido
aun. Las dimensiones por defecto (futsal 40x20 m) son [leido: reglamento
futsal, rangos 38-42 x 18-22 m internacional] y NO estan verificadas contra
la pista real de Nico; son configurables.

El ajuste es cerrado (minimos cuadrados lineales en a=s*cos, b=s*sin, tx,
ty; sin scipy). Con >=3 puntos no colineales hay residuos por punto: son
diagnostico de calidad del replanteo, NO una medida de precision UWB.
"""
import math

# Dimensiones por defecto [leido reglamento futsal; NO medido en pista real]
FUTSAL_LENGTH_M = 40.0
FUTSAL_WIDTH_M = 20.0
PENALTY_MARK_M = 6.0
SECOND_PENALTY_MARK_M = 10.0


class CourtModel:
    """Modelo geometrico de pista: puntos y lineas con nombre.

    Ejes de pista: x a lo largo (0..length, fondo oeste -> fondo este),
    y a lo ancho (0..width, banda sur -> banda norte).
    """

    def __init__(self, length=FUTSAL_LENGTH_M, width=FUTSAL_WIDTH_M,
                 penalty_mark=PENALTY_MARK_M,
                 second_penalty_mark=SECOND_PENALTY_MARK_M):
        for v in (length, width, penalty_mark, second_penalty_mark):
            if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
                raise ValueError("dimensiones de pista finitas y positivas")
        if 2 * penalty_mark >= length or 2 * second_penalty_mark >= length:
            raise ValueError("marcas de penalti fuera de la pista")
        self.length = float(length)
        self.width = float(width)
        L, W = self.length, self.width
        self._points = {
            "corner_sw": (0.0, 0.0), "corner_se": (L, 0.0),
            "corner_ne": (L, W), "corner_nw": (0.0, W),
            "center": (L / 2, W / 2),
            "penalty_w": (penalty_mark, W / 2),
            "penalty_e": (L - penalty_mark, W / 2),
            "second_penalty_w": (second_penalty_mark, W / 2),
            "second_penalty_e": (L - second_penalty_mark, W / 2),
        }
        # lineas como (punto, direccion unitaria)
        self._lines = {
            "touch_south": ((0.0, 0.0), (1.0, 0.0)),
            "touch_north": ((0.0, W), (1.0, 0.0)),
            "goal_west": ((0.0, 0.0), (0.0, 1.0)),
            "goal_east": ((L, 0.0), (0.0, 1.0)),
            "halfway": ((L / 2, 0.0), (0.0, 1.0)),
        }

    def point(self, name):
        if name not in self._points:
            raise ValueError("punto de pista desconocido: %r" % name)
        return self._points[name]

    def line(self, name):
        if name not in self._lines:
            raise ValueError("linea de pista desconocida: %r" % name)
        return self._lines[name]

    def line_names(self):
        return sorted(self._lines)

    def point_names(self):
        return sorted(self._points)

    def line_intersection(self, name_a, name_b):
        """Punto de pista donde se cruzan dos lineas del modelo, o None
        si son paralelas."""
        (p1, d1), (p2, d2) = self.line(name_a), self.line(name_b)
        return _intersect(p1, d1, p2, d2)


def _intersect(p1, d1, p2, d2):
    """Interseccion de rectas p1+r*d1 y p2+s*d2; None si casi paralelas."""
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(cross) < 1e-12:
        return None
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    r = (dx * d2[1] - dy * d2[0]) / cross
    return (p1[0] + r * d1[0], p1[1] + r * d1[1])


def _angle_mod_pi(d):
    a = math.atan2(d[1], d[0]) % math.pi
    return a


class CourtFrame:
    """Transformacion semejanza 2D marco UWB -> marco pista [SIMULADO]."""

    LABEL = "SIMULADO: sin replanteo real de pista; residuos = calidad del ajuste, no precision UWB"

    def __init__(self, scale, rot, t, control, residuals, line_angle_residuals,
                 assume_scale):
        self.scale = scale          # m de pista por m UWB (1.0 si assume_scale)
        self.rot = rot              # ((c,-s),(s,c))
        self.t = t                  # traslacion (tx,ty) en marco pista
        self.control = control      # dict nombre -> (uwb_xy, court_xy)
        self.residuals = residuals  # dict nombre -> |q - T(p)| en m
        self.line_angle_residuals = line_angle_residuals  # dict par -> deg
        self.assume_scale = assume_scale

    def transform(self, pts):
        """UWB -> pista. pts: iterable de (x,y)."""
        (c, ms), (s, c2) = self.rot
        out = []
        for (x, y) in pts:
            out.append((self.scale * (c * x + ms * y) + self.t[0],
                        self.scale * (s * x + c2 * y) + self.t[1]))
        return out

    def inverse(self, pts):
        """Pista -> UWB."""
        (c, ms), (s, c2) = self.rot
        out = []
        for (qx, qy) in pts:
            dx, dy = (qx - self.t[0]) / self.scale, (qy - self.t[1]) / self.scale
            # R^T: ((c,s),(ms,c2))
            out.append((c * dx + s * dy, ms * dx + c2 * dy))
        return out

    def rms_residual(self):
        if not self.residuals:
            return float("nan")
        return math.sqrt(sum(r * r for r in self.residuals.values())
                         / len(self.residuals))


def fit_frame(model, points=None, lines=None, assume_scale=False):
    """Ajusta el marco de pista.

    points: dict nombre_punto_modelo -> (x, y) medido en marco UWB.
    lines:  dict nombre_linea_modelo -> ((x1, y1), (x2, y2)) medidos UWB.
            Cada par de lineas medidas cuyo modelo se cruza aporta un punto
            de control extra (la esquina/interseccion).
    assume_scale=False: estima tambien la escala (necesita >=3 puntos de
            control no colineales). True: escala fijada a 1.0 (el marco UWB
            ya esta en metros calibrados; >=2 puntos, ambiguedad de espejo
            resuelta a orientacion positiva).

    Devuelve CourtFrame. Lanza ValueError con control insuficiente o
    degenerado. [SIMULADO: ajuste cerrado, sin datos reales todavia]
    """
    import numpy as np

    points = dict(points or {})
    lines = dict(lines or {})
    control = {}  # nombre -> (uwb_xy, court_xy)
    for name, xy in points.items():
        _check_xy(xy, "punto %s" % name)
        control[name] = (tuple(map(float, xy)), model.point(name))
    measured_lines = {}
    for name, (p, q) in lines.items():
        mp, _ = model.line(name)
        _check_xy(p, "linea %s p1" % name)
        _check_xy(q, "linea %s p2" % name)
        if math.dist(p, q) < 1e-9:
            raise ValueError("linea %s: los dos puntos medidos coinciden" % name)
        measured_lines[name] = (tuple(map(float, p)), tuple(map(float, q)))
    names = sorted(measured_lines)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            court_pt = model.line_intersection(a, b)
            if court_pt is None:
                continue  # paralelas en pista: no forman esquina
            (p1, q1), (p2, q2) = measured_lines[a], measured_lines[b]
            d1 = (q1[0] - p1[0], q1[1] - p1[1])
            d2 = (q2[0] - p2[0], q2[1] - p2[1])
            uwb_pt = _intersect(p1, d1, p2, d2)
            if uwb_pt is None:
                raise ValueError("lineas medidas %s/%s paralelas en UWB pero "
                                 "se cruzan en pista: replanteo inconsistente"
                                 % (a, b))
            control["%s_x_%s" % (a, b)] = (uwb_pt, court_pt)

    min_pts = 2 if assume_scale else 3
    if len(control) < min_pts:
        raise ValueError("control insuficiente: %d puntos (minimo %d%s)"
                         % (len(control), min_pts,
                            "" if assume_scale else " no colineales"))

    src = np.array([c[0] for c in control.values()])
    dst = np.array([c[1] for c in control.values()])
    names_ctrl = list(control)
    centered = src - src.mean(0)
    rank = np.linalg.matrix_rank(centered, tol=1e-9)
    if rank == 0:
        raise ValueError("control degenerado: todos los puntos coinciden")
    if rank < 2 and not assume_scale:
        raise ValueError("control colineal: con escala libre hacen falta "
                         ">=3 puntos no colineales")

    # q = s*R*p + t con R=[[a,-b],[b,a]]/s: lineal en (a,b,tx,ty)
    # a = k*cos, b = k*sin con k = escala.
    A = np.zeros((2 * len(control), 4))
    B = np.zeros(2 * len(control))
    for i, (p, q) in enumerate(zip(src, dst)):
        A[2 * i] = (p[0], -p[1], 1.0, 0.0)
        B[2 * i] = q[0]
        A[2 * i + 1] = (p[1], p[0], 0.0, 1.0)
        B[2 * i + 1] = q[1]
    sol, *_ = np.linalg.lstsq(A, B, rcond=None)
    a, b = sol[0], sol[1]
    if assume_scale:
        nrm = math.hypot(a, b)
        if nrm < 1e-12:
            raise ValueError("rotacion degenerada")
        a, b = a / nrm, b / nrm
        # re-resuelve solo la traslacion con la rotacion fijada
        tx = float(np.mean(dst[:, 0] - (a * src[:, 0] - b * src[:, 1])))
        ty = float(np.mean(dst[:, 1] - (b * src[:, 0] + a * src[:, 1])))
        scale = 1.0
    else:
        tx, ty = float(sol[2]), float(sol[3])
        scale = math.hypot(a, b)
        nrm = scale
        if nrm < 1e-12:
            raise ValueError("escala degenerada")
        a, b = a / nrm, b / nrm
    rot = ((a, -b), (b, a))

    residuals = {}
    for name, (p, q) in control.items():
        fx = scale * (a * p[0] - b * p[1]) + tx
        fy = scale * (b * p[0] + a * p[1]) + ty
        residuals[name] = math.hypot(fx - q[0], fy - q[1])

    # diagnostico angular de lineas medidas [calculado]: angulo medido
    # entre cada par de lineas vs el angulo del modelo (mod pi, rectas no
    # orientadas)
    line_angle_residuals = {}
    for i, na in enumerate(names):
        for nb in names[i + 1:]:
            (pa, qa), (pb, qb) = measured_lines[na], measured_lines[nb]
            da = (qa[0] - pa[0], qa[1] - pa[1])
            db = (qb[0] - pb[0], qb[1] - pb[1])
            ang_meas = (_angle_mod_pi(da) - _angle_mod_pi(db)) % math.pi
            (_, mda), (_, mdb) = model.line(na), model.line(nb)
            ang_model = (_angle_mod_pi(mda) - _angle_mod_pi(mdb)) % math.pi
            d = abs(ang_meas - ang_model)
            d = min(d, math.pi - d)
            line_angle_residuals["%s/%s" % (na, nb)] = math.degrees(d)

    return CourtFrame(scale, rot, (tx, ty), control, residuals,
                      line_angle_residuals, assume_scale)


def _check_xy(xy, what):
    if (not isinstance(xy, (tuple, list)) or len(xy) != 2
            or any(not isinstance(v, (int, float)) or isinstance(v, bool)
                   or not math.isfinite(v) for v in xy)):
        raise ValueError("%s: coordenada (x,y) finita requerida" % what)
