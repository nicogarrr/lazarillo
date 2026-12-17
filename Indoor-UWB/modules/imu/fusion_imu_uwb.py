#!/usr/bin/env python3
"""Fusion IMU (opcional, experimental) + baseline UWB independiente.

AUDIT INVARIANT (PR #171): el baseline UWB es INDEPENDIENTE y NO SUPRIMIBLE
por el IMU. Dos carriles con escritura unidireccional:

  CARRIL BASELINE (siempre activo, autoridad de la decision):
    Porta la regla vigente del repo (tests/host/emu/fall_detect.py):
    vz < -0.65 m/s en 1 s con caida en z > 0.55 m [medido emu lotes 36/48e],
    confirmacion por z posterior < 0.35 m y quietud xy < 0.30 m [medido emu].
    NINGUNA entrada IMU (impacto, movimiento, perdida, basura, bias) toca
    el estado de este carril. Sin IMU el sistema es EXACTAMENTE este carril.

  CARRIL IMU (experimental, DESACTIVADO por defecto: enable_imu=False):
    Solo aporta pistas de prioridad (advisory): un impacto temprano o
    quietud/movimiento tras el. NUNCA emite veredicto de caida:
    `imu.fall` es siempre "NOT_INFERRED" (el diseño experimental de este módulo reserva
    la alarma al baseline UWB + priorizacion CSI; ver docs/ARQUITECTURA_FUSION.md).
    El movimiento IMU cancela SOLO su propio advisory; jamas un candidato
    del baseline. Con enable_imu=False el carril es inerte aunque lleguen
    mensajes IMU.

CSI: la presencia/priorizacion CSI es ADVISORY (prioriza, nunca suprime
[medido real lotes 37/43]). Este modulo NO implementa ni afirma
"respiracion confirmada por habitacion": `room_id` es solo una pista
(hint) con la edad del fix, para que quien consuma decida.

Nada aqui afirma precision real: [CONTRATO] + [SIMULADO PARAMETRICO];
umbrales citados del banco del repo. Stdlib only (stack 0 EUR).
"""
import math

from .imu_contract import (ImuMonitor, MODO_UWB_ONLY, MODO_IMU_OK,
                           MODO_IMU_PERDIDO, MODO_IMU_BIAS, MODO_DESCONOCIDO)

# --- Umbrales UWB (identicos a fall_detect.py; no los muevas sin mover los
# dos): [medido emu full-fidelity, lotes 36/48e]
VZ_TH = -0.65        # m/s, ventana 1 s
DROP_TH = 0.55       # m, caida en z dentro de la ventana
Z_LOW = 0.35         # m, z posterior mediana
STILL_XY_M = 0.30    # m, excursion xy en la ventana posterior
POST_WIN_S = (1.5, 5.0)
WARMUP_S = 15.0      # igual que el baseline: ignorar el arranque

# --- Umbrales del advisory IMU [sim calibrado lote 32]
IMPACT_TH_MS2 = 22.0        # pico |a| minimo del evento
EVENT_MAX_AGE_S = 5.0       # un impacto mas viejo no abre advisory nuevo

# --- Heuristico tag suelto [medido emu lote 37b]: z_post < 0.10 m =>
# baja prioridad. NUNCA suprime.
Z_TAG_SUELTO = 0.10

# Estados del baseline (autoridad)
NORMAL = "normal"
CANDIDATE = "candidate"
CONFIRMED = "confirmed_down"

# Valores del advisory IMU (NUNCA un veredicto de caida)
ADV_NONE = "none"
ADV_CANDIDATE = "candidate_advisory"
ADV_CANCELED = "canceled"
FALL_NOT_INFERRED = "NOT_INFERRED"


class _UwbBaseline(object):
    """Carril baseline UWB-only. Autonomo: ninguna entrada IMU puede
    escribir aqui (invariante auditado por test_imu_fusion.py)."""

    def __init__(self, room_resolver=None):
        self.room_resolver = room_resolver
        self.z_hist = []          # (t_s, x, y, z) de fixes frescos
        self.state = NORMAL
        self.candidate = None     # dict t_open, pos, room, tag_suspect
        self.stats = {"candidates": 0, "confirmed": 0, "canceled": 0}

    def update(self, x, y, z, now_s):
        self.z_hist.append((now_s, x, y, z))
        cutoff = now_s - 12.0
        self.z_hist = [p for p in self.z_hist if p[0] >= cutoff]
        self._maybe_candidate(now_s)
        self._evolve(now_s)

    def _maybe_candidate(self, now_s):
        if self.state != NORMAL:
            return
        f = [p for p in self.z_hist if p[0] > WARMUP_S]
        if len(f) < 3:
            return
        i = len(f) - 1
        j = i
        while j > 0 and f[i][0] - f[j - 1][0] < 1.0:
            j -= 1
        if f[i][0] - f[j][0] < 0.7:
            return
        vz = (f[i][3] - f[j][3]) / (f[i][0] - f[j][0])
        drop = f[j][3] - f[i][3]
        if vz < VZ_TH and drop > DROP_TH:
            pos = f[i]
            room = None
            if self.room_resolver is not None:
                room = self.room_resolver(pos[1], pos[2], pos[3])
            self.state = CANDIDATE
            self.candidate = {"t_open": now_s, "pos": pos, "room_id": room,
                              "tag_suspect": False}
            self.stats["candidates"] += 1

    def _evolve(self, now_s):
        if self.state == CANDIDATE and self.candidate is not None:
            c = self.candidate
            post = [p for p in self.z_hist
                    if c["t_open"] + POST_WIN_S[0] < p[0]
                    < c["t_open"] + POST_WIN_S[1]]
            if len(post) >= 3:
                zp = sorted(p[3] for p in post)[len(post) // 2]
                dx = max(p[1] for p in post) - min(p[1] for p in post)
                dy = max(p[2] for p in post) - min(p[2] for p in post)
                if zp < Z_LOW and dx < STILL_XY_M and dy < STILL_XY_M:
                    if zp < Z_TAG_SUELTO:
                        c["tag_suspect"] = True
                    self.state = CONFIRMED
                    self.stats["confirmed"] += 1
                elif now_s > c["t_open"] + POST_WIN_S[1]:
                    self.state = NORMAL
                    self.candidate = None
                    self.stats["canceled"] += 1
            elif now_s > c["t_open"] + POST_WIN_S[1] + 2.0:
                # Ni siquiera hay fixes para juzgar: no acumular.
                self.state = NORMAL
                self.candidate = None
                self.stats["canceled"] += 1
        elif self.state == CONFIRMED:
            # z recuperada: la persona se levanto.
            if self.z_hist and self.z_hist[-1][3] > Z_LOW + 0.4:
                self.state = NORMAL
                self.candidate = None


class FusionIMUUWB(object):
    """Una instancia por tag. Entradas: status UWB y mensajes del topic IMU
    (via self.monitor). Salida: decision JSON-serializable en `tick`.

    La autoridad de la decision es SIEMPRE el baseline UWB. El carril IMU
    (experimental, desactivado por defecto) solo anade `imu.advisory` de
    prioridad; `imu.fall` es NOT_INFERRED en toda decision.

        f = FusionIMUUWB(room_resolver=..., enable_imu=False)  # default
        f.monitor.ingest_payload(payload, t)   # topic uwb/tag/1/imu
        d = f.update_uwb(status, t)            # topic uwb/tag/1/status
    """

    def __init__(self, room_resolver=None, enable_imu=False):
        self.baseline = _UwbBaseline(room_resolver)
        self.monitor = ImuMonitor()
        self.enable_imu = bool(enable_imu)
        self._advisory = ADV_NONE
        self._advisory_t = None
        self._processed_events = set()  # cada evento se consume UNA vez

    # -- entrada UWB: SOLO alimenta el baseline -----------------------------
    def update_uwb(self, status, now_s):
        pos = status.get("position") or {}
        x, y, z = pos.get("x"), pos.get("y"), pos.get("z")
        fix_valid = status.get("fix_valid") is True
        age = status.get("fix_age_ms")
        fix_valid = fix_valid and type(age) is int and 0 <= age <= 1000 and status.get("z_clamped", False) is False
        nums = [v for v in (x, y, z)
                if isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v)]
        if fix_valid and len(nums) == 3:
            self.baseline.update(float(x), float(y), float(z), now_s)
        return self.tick(now_s)

    # -- carril advisory IMU (experimental) ----------------------------------
    def _tick_advisory(self, now_s):
        """Lee el monitor y actualiza SOLO el advisory. Escribe nada en el
        baseline. Con enable_imu=False es inerte aunque lleguen mensajes."""
        if not self.enable_imu:
            return
        mode = self.monitor.mode(now_s)
        if mode == MODO_UWB_ONLY:
            return
        # Un evento que ya no existe en el monitor nunca puede volver a
        # elegirse: no acumular un ID por impacto durante toda la sesion.
        recent = self.monitor.recent_events(now_s, EVENT_MAX_AGE_S)
        if self._processed_events:
            self._processed_events.intersection_update(t for t, _, _ in recent)
        # Un impacto reciente abre advisory (en bias solo cuenta el pico).
        for t_ev, peak, ffb in recent:
            if peak < IMPACT_TH_MS2 or t_ev in self._processed_events:
                continue
            self._processed_events.add(t_ev)
            self._advisory = ADV_CANDIDATE
            self._advisory_t = t_ev
            break
        # Movimiento tras el advisory: cancela el ADVISORY (nunca el
        # baseline; este sigue su propio curso con sus puertas UWB).
        if self._advisory == ADV_CANDIDATE \
                and self.monitor.last_still is False:
            self._advisory = ADV_CANCELED

    # -- decision -------------------------------------------------------------
    def tick(self, now_s):
        self._tick_advisory(now_s)
        b = self.baseline
        c = b.candidate
        mode = self.monitor.mode(now_s) if self.enable_imu else MODO_UWB_ONLY
        return {
            # Autoridad: el baseline UWB, inafectable por el IMU.
            "state": b.state,
            "baseline": {
                "state": b.state,
                "t_open": c["t_open"] if c else None,
                "tag_suspect": c["tag_suspect"] if c else False,
            },
            # Pista de estancia (hint con edad del fix; NO es una
            # confirmacion CSI de nada: la presencia CSI es advisory).
            "room_id": c.get("room_id") if c else None,
            "room_fix_age_s": None,  # unknown, do not fabricate zero
            "tag_suspect": c["tag_suspect"] if c else False,
            # Carril IMU experimental: advisory de prioridad, nunca veredicto.
            "imu": {
                "enabled": self.enable_imu,
                "fall": FALL_NOT_INFERRED,
                "mode": mode,
                "advisory": self._advisory,
                "advisory_t": self._advisory_t,
                "bias_suspect": self.monitor.bias_suspect,
                "lost_msgs": self.monitor.lost_msgs,
                "reboots": self.monitor.reboots,
                "invalid_payloads": self.monitor.invalid_payloads,
            },
            "t": now_s,
        }
