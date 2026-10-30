#!/usr/bin/env python3
"""court_sessions.py - SESIONES de pista y MAPA DE CALOR [SIMULADO].

Una Session es una secuencia de muestras (t, x, y, z, fix_valid) con
metadatos (id, pista, fecha, referencia de firmware, fuente). Hoy todas
las sesiones vienen de court_trajectories.py (SIMULADO); el formato JSON
queda listo para cargar capturas reales del tag (uwb_data/) cuando haya
hardware en la pista.

El mapa de calor es un histograma 2D de tiempo de permanencia por celda
sobre el marco de la pista (o sobre el marco UWB si no hay frame). La suma
de celdas * dt conserva el tiempo total muestreado: es un invariante de
los tests.

NADA de esto es dato real: etiqueta global [SIMULADO]. Los tercios de
pista y velocidades son [calculado] sobre muestras simuladas.
"""
import json
import math

SCHEMA_VERSION = 1
MAX_GAP_S = 0.5  # hueco entre muestras validas que corta distancia/permanencia


def _check_sample(s):
    if (not isinstance(s, (tuple, list)) or len(s) != 5):
        raise ValueError("muestra = (t, x, y, z, fix_valid)")
    t, x, y, z, fv = s
    for v in (t, x, y, z):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            raise ValueError("muestra con valor no finito: %r" % (s,))
    if not isinstance(fv, bool):
        raise ValueError("fix_valid booleano requerido: %r" % (s,))


class Session:
    """Sesion de muestras de un tag en pista [SIMULADO salvo que se diga]."""

    def __init__(self, session_id, samples, court="futsal_40x20",
                 created="sin-fecha", firmware_ref="sim",
                 source="SIMULADO"):
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id requerido")
        if source not in ("SIMULADO", "REAL"):
            raise ValueError("source debe ser SIMULADO o REAL")
        self.session_id = session_id
        self.court = court
        self.created = created
        self.firmware_ref = firmware_ref
        self.source = source
        self.samples = [_coerce(s) for s in samples]
        for s in self.samples:
            _check_sample(s)
        ts = [s[0] for s in self.samples]
        if any(t2 <= t1 for t1, t2 in zip(ts, ts[1:])):
            raise ValueError("muestras con t estrictamente creciente")

    def to_json_dict(self):
        return {
            "version": SCHEMA_VERSION,
            "label": self.source,
            "session_id": self.session_id,
            "court": self.court,
            "created": self.created,
            "firmware_ref": self.firmware_ref,
            "n_samples": len(self.samples),
            "samples": [list(s) for s in self.samples],
        }

    @classmethod
    def from_json_dict(cls, d):
        if d.get("version") != SCHEMA_VERSION:
            raise ValueError("version de esquema no soportada: %r"
                             % (d.get("version"),))
        return cls(d["session_id"], d["samples"], court=d.get("court", "?"),
                   created=d.get("created", "sin-fecha"),
                   firmware_ref=d.get("firmware_ref", "?"),
                   source=d.get("label", "SIMULADO"))

    def save_json(self, path):
        with open(path, "w") as f:
            json.dump(self.to_json_dict(), f, indent=1)

    @classmethod
    def load_json(cls, path):
        with open(path) as f:
            return cls.from_json_dict(json.load(f))

    def stats(self, frame=None, court_length=None):
        """Metricas de sesion [calculado sobre muestras].

        frame: CourtFrame opcional; si se da, las posiciones se pasan a
        marco pista antes de medir. court_length: longitud para los
        tercios (defensivo/medio/ofensivo a lo largo de x de pista).
        """
        pts = [(s[0], s[1], s[2], s[4]) for s in self.samples]
        if frame is not None:
            xy = frame.transform([(p[1], p[2]) for p in pts])
            pts = [(p[0], q[0], q[1], p[3]) for p, q in zip(pts, xy)]
        valid = [p for p in pts if p[3]]
        dist = 0.0
        speeds = []
        dwell = 0.0
        thirds = [0.0, 0.0, 0.0]
        for (t1, x1, y1, v1), (t2, x2, y2, v2) in zip(valid, valid[1:]):
            dt = t2 - t1
            if dt <= 0 or dt > MAX_GAP_S:
                continue
            step = math.hypot(x2 - x1, y2 - y1)
            dist += step
            speeds.append(step / dt)
            dwell += dt
            if court_length:
                third = min(2, int(3 * x1 / court_length)) if 0 <= x1 <= court_length else None
                if third is not None:
                    thirds[third] += dt
        dur = (self.samples[-1][0] - self.samples[0][0]) if len(self.samples) > 1 else 0.0
        return {
            "label": "calculado sobre muestras %s" % self.source,
            "session_id": self.session_id,
            "n_samples": len(self.samples),
            "n_valid": len(valid),
            "duration_s": dur,
            "tracked_s": dwell,
            "distance_m": dist,
            "v_mean_mps": (sum(speeds) / len(speeds)) if speeds else float("nan"),
            "v_max_mps": max(speeds) if speeds else float("nan"),
            "thirds_s": thirds if court_length else None,
        }


def _coerce(s):
    t, x, y, z, fv = s
    return (float(t), float(x), float(y), float(z), fv)


def heatmap(sessions, frame=None, cell=1.0, extent=None):
    """Histograma 2D de permanencia (segundos por celda) [SIMULADO].

    sessions: lista de Session. frame: CourtFrame para pasar a marco pista
    (entonces extent por defecto = rectangulo de pista). extent:
    (x0, y0, x1, y1) explicito. Cada intervalo entre muestras validas
    consecutivas (dt <= MAX_GAP_S) suma dt a la celda de su muestra inicial.
    Muestras fuera del extent se descartan del grid (contadas en fuera_s).
    """
    if not (isinstance(cell, (int, float)) and math.isfinite(cell) and cell > 0):
        raise ValueError("celda finita positiva")
    sessions = list(sessions)
    if not sessions:
        raise ValueError("hace falta al menos una sesion")
    if extent is None:
        if frame is not None:
            raise ValueError("con frame hay que pasar extent=(0,0,L,W) del modelo")
        xs, ys = [], []
        for s in sessions:
            xs += [q[1] for q in s.samples if q[4]]
            ys += [q[2] for q in s.samples if q[4]]
        if not xs:
            raise ValueError("sin muestras validas")
        extent = (min(xs), min(ys), max(xs), max(ys))
    x0, y0, x1, y1 = map(float, extent)
    if not (x1 > x0 and y1 > y0):
        raise ValueError("extent (x0,y0,x1,y1) con area positiva")
    nx = max(1, math.ceil((x1 - x0) / cell))
    ny = max(1, math.ceil((y1 - y0) / cell))
    grid = [[0.0] * nx for _ in range(ny)]
    fuera = 0.0
    total = 0.0
    for s in sessions:
        pts = [(q[0], q[1], q[2], q[4]) for q in s.samples if q[4]]
        if frame is not None:
            xy = frame.transform([(p[1], p[2]) for p in pts])
            pts = [(p[0], q2[0], q2[1], p[3]) for p, q2 in zip(pts, xy)]
        for (t1, xa, ya, _), (t2, xb, yb, _) in zip(pts, pts[1:]):
            dt = t2 - t1
            if dt <= 0 or dt > MAX_GAP_S:
                continue
            total += dt
            if x0 <= xa < x0 + nx * cell and y0 <= ya < y0 + ny * cell:
                ix = min(nx - 1, int((xa - x0) / cell))
                iy = min(ny - 1, int((ya - y0) / cell))
                grid[iy][ix] += dt
            else:
                fuera += dt
    return {
        "version": SCHEMA_VERSION,
        "label": "SIMULADO: permanencia sobre trayectorias simuladas, "
                 "no ocupacion real de pista",
        "cell_m": float(cell),
        "origin": [x0, y0],
        "nx": nx, "ny": ny,
        "grid": grid,
        "total_tracked_s": total,
        "fuera_extent_s": fuera,
        "sessions": [s.session_id for s in sessions],
    }


def save_heatmap_json(hm, path):
    with open(path, "w") as f:
        json.dump(hm, f, indent=1)


def render_heatmap_png(hm, model, path):
    """Render opcional (matplotlib, Agg). Dibuja la rejilla y las lineas del
    modelo de pista. No lo usan los tests: requiere matplotlib."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    grid = np.array(hm["grid"])
    x0, y0 = hm["origin"]
    cell = hm["cell_m"]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.imshow(grid, origin="lower",
              extent=(x0, x0 + hm["nx"] * cell, y0, y0 + hm["ny"] * cell),
              aspect="equal", cmap="hot")
    if model is not None:
        for name in model.line_names():
            (p, d) = model.line(name)
            if d[0] == 1.0:
                ax.plot([0, model.length], [p[1], p[1]], "w-", lw=0.8)
            else:
                ax.plot([p[0], p[0]], [0, model.width], "w-", lw=0.8)
        ax.set_xlim(0, model.length)
        ax.set_ylim(0, model.width)
    ax.set_title("Mapa de calor [SIMULADO] " + ",".join(hm["sessions"]))
    fig.savefig(path, dpi=110)
    matplotlib.pyplot.close(fig)
