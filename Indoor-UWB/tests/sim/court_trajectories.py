#!/usr/bin/env python3
"""court_trajectories.py - RECORRIDOS SIMULADOS de jugador en pista [SIMULADO].

Genera sesiones de muestras (formato court_sessions.Session) dentro del
modelo de pista de court_frame.CourtModel. Sigue el patron de waypoints de
anchor_house.py. Todo es sintetico: NO hay capturas reales de deportistas.

Velocidades [supuesto]: jugador indoor 1.5-6.5 m/s (andar ~1.5, sprint
corto ~6.5); portero 0.5-2.5 m/s. NO medido en la pista de Nico.
dt por defecto 1/36 s [medido TFG README: ~36 Hz del tag].
z por defecto 1.4 m [supuesto: chaleco espalda alta, ver tag_comfort.py].
"""
import math
import random

from court_sessions import Session

DT_S = 1.0 / 36.0     # [medido TFG README ~36 Hz]
Z_VEST_M = 1.4        # [supuesto chaleco espalda alta]
V_PLAYER_MAX = 6.5    # [supuesto]
V_PLAYER_MIN = 1.5    # [supuesto]


def _samples_from_waypoints(waypoints, speeds, dt, z):
    """Camina la polilinea waypoints a velocidad por tramo; muestras cada dt.
    speeds: lista de m/s por tramo (len = len(waypoints)-1)."""
    if len(waypoints) < 2 or len(speeds) != len(waypoints) - 1:
        raise ValueError("waypoints/speeds inconsistentes")
    if any(v <= 0 or not math.isfinite(v) for v in speeds):
        raise ValueError("velocidades finitas positivas")
    out = []
    t = 0.0
    for (x1, y1), (x2, y2), v in zip(waypoints, waypoints[1:], speeds):
        L = math.hypot(x2 - x1, y2 - y1)
        dur = L / v
        n = max(1, math.ceil(dur / dt))  # ceil: la velocidad efectiva nunca supera la nominal
        for k in range(n):
            f = k / n
            out.append((t + k * dt, x1 + (x2 - x1) * f, y1 + (y2 - y1) * f,
                        z, True))
        t += n * dt
    out.append((t, waypoints[-1][0], waypoints[-1][1], z, True))
    return out


def sprint_wing(model, dt=DT_S, z=Z_VEST_M, session_id="sprint_banda",
                v_sprint=V_PLAYER_MAX, v_return=3.0, laps=2):
    """Sprint por la banda sur y vuelta andando [SIMULADO]."""
    wp = [(2.0, 1.0)]
    sp = []
    for _ in range(laps):
        wp.append((model.length - 2.0, 1.0))
        sp.append(v_sprint)
        wp.append((2.0, 1.0))
        sp.append(v_return)
    samples = _samples_from_waypoints(wp, sp, dt, z)
    return Session(session_id, samples, court=_model_name(model),
                   firmware_ref="sim", source="SIMULADO")


def figure_eight(model, dt=DT_S, z=Z_VEST_M, session_id="ocho_central",
                 seconds=120.0, period_s=25.0):
    """Ocho alrededor del circulo central (Lissajous 1:2) [SIMULADO].
    Con period_s=25 la velocidad maxima queda ~2.9 m/s [calculado]."""
    cx, cy = model.length / 2, model.width / 2
    ax, ay = 8.0, 4.0
    samples = []
    t = 0.0
    while t <= seconds:
        w = 2 * math.pi * t / period_s
        samples.append((t, cx + ax * math.sin(w), cy + ay * math.sin(2 * w),
                        z, True))
        t += dt
    return Session(session_id, samples, court=_model_name(model),
                   firmware_ref="sim", source="SIMULADO")


def random_cuts(model, seed=1, seconds=180.0, dt=DT_S, z=Z_VEST_M,
                session_id="cortes_aleatorios", margin=0.5,
                vmin=V_PLAYER_MIN, vmax=V_PLAYER_MAX):
    """Caminata aleatoria con cambios de direccion bruscos (cortes) cada
    1-3 s, rebote en lineas [SIMULADO]. Determinista por seed."""
    rng = random.Random(seed)
    x, y = model.length / 2, model.width / 2
    heading = rng.uniform(0, 2 * math.pi)
    speed = rng.uniform(vmin, vmax)
    next_change = 0.0
    samples = []
    t = 0.0
    while t <= seconds:
        if t >= next_change:
            heading += rng.choice((-1, 1)) * rng.uniform(math.radians(60),
                                                         math.radians(120))
            speed = rng.uniform(vmin, vmax)
            next_change = t + rng.uniform(1.0, 3.0)
        nx = x + speed * math.cos(heading) * dt
        ny = y + speed * math.sin(heading) * dt
        if nx < margin or nx > model.length - margin:
            heading = math.pi - heading
            nx = min(max(nx, margin), model.length - margin)
        if ny < margin or ny > model.width - margin:
            heading = -heading
            ny = min(max(ny, margin), model.width - margin)
        x, y = nx, ny
        samples.append((t, x, y, z, True))
        t += dt
    return Session(session_id, samples, court=_model_name(model),
                   firmware_ref="sim", source="SIMULADO")


def keeper(model, dt=DT_S, z=Z_VEST_M, session_id="portero",
           seconds=180.0):
    """Portero: vaivenes cortos frente a la porteria oeste [SIMULADO]."""
    cy = model.width / 2
    wp = [(1.5, cy - 2.0), (1.5, cy + 2.0), (3.0, cy), (1.5, cy - 2.0)]
    sp = [2.0, 1.5, 2.5]
    base = _samples_from_waypoints(wp, sp, dt, z)
    lap_t = base[-1][0] + dt
    samples = []
    t = 0.0
    while t <= seconds:
        k = int(t // lap_t)
        tau = t - k * lap_t
        idx = min(int(tau // dt), len(base) - 1)
        _, x, y, zz, fv = base[idx]
        samples.append((t, x, y, zz, fv))
        t += dt
    return Session(session_id, samples, court=_model_name(model),
                   firmware_ref="sim", source="SIMULADO")


def _model_name(model):
    return "futsal_%gx%g" % (model.length, model.width)
