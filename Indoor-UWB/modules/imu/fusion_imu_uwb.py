#!/usr/bin/env python3
"""Fusion IMU (opcional) + posicion UWB + inmovilidad/estancia (Lazarillo).

Capa de decision del contrato IMU: combina
  1. candidatos UWB (misma regla que tests/host/emu/fall_detect.py:
     vz < -0.65 m/s en 1 s con caida en z > 0.55 m [medido emu lote 36/48e]),
  2. eventos/estado IMU (impacto, quietud) via ImuMonitor del contrato,
  3. posicion UWB (estancia: habitacion asignada para la confirmacion CSI;
     inmovilidad: quietud xy / flag still).

MODOS (degradacion limpia, el IMU es opcional):
  - uwb_only / imu_lost: decision IDENTICA al detector UWB-only de
    fall_detect.py (baseline). La ausencia de IMU nunca es un error.
  - imu_ok: impacto IMU abre candidato al instante; la quietud IMU (still
    1.5 s [sim lote 32: regla candidata de imu_fall_rules_sim.py])
    confirma; el movimiento IMU cancela (deporte, se levanto, lo manipulan).
  - imu_bias_suspect: se ignora la caida libre previa y se acepta el pico
    de impacto solo; la quietud sigue usable (la varianza no la desplaza
    un bias constante).

NADA de esto afirma precision real: los escenarios de los tests son
[SIMULADO PARAMETRICO] y los umbrales vienen del banco del repo
[medido emu] / [sim calibrado], como se cita en cada constante.

Estancia: la capa CSI (modules/csi) confirma respiracion EN la habitacion
del tag; para eso la decision lleva `room_id` (via room_resolver inyectado)
y la edad del fix usado, para que el CSI decida si la asignacion es fresca.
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

# --- Umbrales IMU [sim calibrado lote 32: regla candidata]
IMPACT_TH_MS2 = 22.0        # pico |a| minimo del evento (bias: el unico criterio)
STILL_CONFIRM_S = 1.5       # quietud IMU para confirmar
STILL_SD_TH_MS2 = 2.0       # sd(|a|) "quieto" (referencia; still ya viene del tag)
EVENT_MAX_AGE_S = 5.0       # un impacto mas viejo no abre candidato nuevo

# --- Heuristico tag suelto [medido emu lote 37b]: z_post < 0.10 m =>
# "probable tag suelto", baja prioridad. NUNCA suprime: solo prioriza.
Z_TAG_SUELTO = 0.10

# Estados de la decision
NORMAL = "normal"
CANDIDATE = "candidate"
CONFIRMED = "confirmed_down"
CANCELED = "canceled"


class FusionIMUUWB(object):
    """Una instancia por tag. Se alimenta de status UWB y de un ImuMonitor
    (que a su vez recibe los mensajes del topic IMU ya parseados).

    Uso:
        f = FusionIMUUWB(room_resolver=lambda x, y, z: "salon")
        mon = ImuMonitor()
        ... mon.ingest_payload(payload, t)  # del topic uwb/tag/1/imu
        d = f.update_uwb(status, t)         # del topic uwb/tag/1/status
        d = f.tick(t)                       # decision actual
    """

    def __init__(self, room_resolver=None):
        self.monitor = ImuMonitor()
        self.room_resolver = room_resolver
        self.z_hist = []          # (t_s, x, y, z) de fixes frescos
        self._processed_events = set()  # t de eventos IMU ya consumidos
        self.state = NORMAL
        self.candidate = None     # dict con t, sources, pos, room...
        self.last_decision = None
        self.stats = {
            "candidates_uwb": 0,
            "candidates_imu": 0,
            "confirmed": 0,
            "canceled": 0,
        }

    # -- entrada UWB ------------------------------------------------------
    def update_uwb(self, status, now_s):
        """status: dict ya validado al estilo del collector (position x/y/z,
        fix_valid, fix_age_ms). Devuelve la decision tras integrarlo."""
        pos = status.get("position") or {}
        x, y, z = pos.get("x"), pos.get("y"), pos.get("z")
        fix_valid = status.get("fix_valid", True)
        nums = [v for v in (x, y, z)
                if isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v)]
        if fix_valid and len(nums) == 3:
            self.z_hist.append((now_s, float(x), float(y), float(z)))
            # acotar historial a lo que miran las ventanas (12 s sobra)
            cutoff = now_s - 12.0
            self.z_hist = [p for p in self.z_hist if p[0] >= cutoff]
            self._maybe_uwb_candidate(now_s)
        return self.tick(now_s)

    # -- deteccion UWB (baseline del repo) ---------------------------------
    def _maybe_uwb_candidate(self, now_s):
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
            self._open_candidate(now_s, "uwb_vz")
            self.stats["candidates_uwb"] += 1

    # -- apertura/cierre de candidatos --------------------------------------
    def _open_candidate(self, now_s, source):
        pos = self.z_hist[-1] if self.z_hist else None
        room = None
        if pos is not None and self.room_resolver is not None:
            room = self.room_resolver(pos[1], pos[2], pos[3])
        if self.state == NORMAL:
            self.state = CANDIDATE
            self.candidate = {
                "t_open": now_s,
                "sources": [source],
                "pos": pos,
                "room_id": room,
                "room_fix_age_s": 0.0 if pos is not None else None,
                "tag_suspect": False,
                "still_since": None,
                "confirmed_at": None,
            }
        elif source not in self.candidate["sources"]:
            self.candidate["sources"].append(source)

    def _close(self, now_s, new_state):
        if self.state == CANDIDATE:
            if new_state == CONFIRMED:
                self.stats["confirmed"] += 1
                self.candidate["confirmed_at"] = now_s
            elif new_state == CANCELED:
                self.stats["canceled"] += 1
                self.state = NORMAL
                self.candidate = None
                return
        self.state = new_state

    # -- decision -----------------------------------------------------------
    def tick(self, now_s):
        """Avanza la maquina de estados con lo que hay ahora. Devuelve el
        dict de decision (siempre JSON-serializable)."""
        mon = self.monitor
        mode = mon.mode(now_s)
        imu_present = mode in (MODO_IMU_OK, MODO_IMU_BIAS)

        # 1) Eventos de impacto recientes abren candidato (salvo uwb_only).
        #    Cada evento se consume UNA vez: sin esto, tras cancelar por
        #    movimiento, el mismo impacto (aun "reciente") reabriria el
        #    candidato en cada tick durante EVENT_MAX_AGE_S.
        if mode != MODO_UWB_ONLY:
            for t_ev, peak, ffb in mon.recent_events(now_s, EVENT_MAX_AGE_S):
                if peak < IMPACT_TH_MS2 or t_ev in self._processed_events:
                    continue
                # En bias_suspect la caida libre previa no es fiable:
                # entra SOLO el pico (ffb se ignora como puerta).
                if self.state == NORMAL:
                    self._open_candidate(t_ev, "imu_impact")
                    self.stats["candidates_imu"] += 1
                    self._processed_events.add(t_ev)
                    break
                if self.state == CANDIDATE                         and "imu_impact" not in self.candidate["sources"]:
                    self.candidate["sources"].append("imu_impact")
                    self._processed_events.add(t_ev)
                    break

        # 2) Evolucion del candidato.
        if self.state == CANDIDATE and self.candidate is not None:
            c = self.candidate
            if imu_present:
                # Quietud IMU: still sostenido STILL_CONFIRM_S confirma.
                if mon.last_still:
                    if c["still_since"] is None:
                        c["still_since"] = now_s
                    elif now_s - c["still_since"] >= STILL_CONFIRM_S:
                        self._aplicar_heuristico_tag_suelto(now_s)
                        self._close(now_s, CONFIRMED)
                else:
                    # Movimiento tras el impacto: se levanto / deporte /
                    # manipulacion del tag. Cancela si aun no confirmo.
                    if now_s - c["t_open"] < STILL_CONFIRM_S + POST_WIN_S[1]:
                        self._close(now_s, CANCELED)
            else:
                # Sin IMU: puertas UWB del baseline (z baja + quietud xy).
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
                        self._close(now_s, CONFIRMED)
                    elif now_s > c["t_open"] + POST_WIN_S[1]:
                        self._close(now_s, CANCELED)
                elif now_s > c["t_open"] + POST_WIN_S[1] + 2.0:
                    # Ni siquiera hay fixes para juzgar: no acumular.
                    self._close(now_s, CANCELED)

        # 3) Salir de confirmed: movimiento IMU sostenido o z recuperada.
        if self.state == CONFIRMED:
            if imu_present and mon.last_still is False:
                pass  # un solo flag en movimiento no basta; ver tests
            if self.z_hist and self.z_hist[-1][3] > Z_LOW + 0.4:
                self.state = NORMAL
                self.candidate = None

        decision = {
            "state": self.state,
            "mode": mode,
            "sources": list(self.candidate["sources"])
                       if self.candidate else [],
            "room_id": self.candidate.get("room_id")
                       if self.candidate else None,
            "room_fix_age_s": self.candidate.get("room_fix_age_s")
                              if self.candidate else None,
            "tag_suspect": self.candidate.get("tag_suspect")
                           if self.candidate else False,
            "bias_suspect": mon.bias_suspect,
            "imu_lost_msgs": mon.lost_msgs,
            "imu_reboots": mon.reboots,
            "t": now_s,
        }
        self.last_decision = decision
        return decision

    def _aplicar_heuristico_tag_suelto(self, now_s):
        post = [p for p in self.z_hist
                if self.candidate["t_open"] + POST_WIN_S[0] < p[0]]
        if post:
            zp = sorted(p[3] for p in post)[len(post) // 2]
            if zp < Z_TAG_SUELTO:
                self.candidate["tag_suspect"] = True
