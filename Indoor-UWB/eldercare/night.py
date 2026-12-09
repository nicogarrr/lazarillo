#!/usr/bin/env python3
"""Reglas puras de bienestar nocturno para el Kit Casa (modo noche).

SIMULADO / DISENO: sin hardware, sin validacion clinica y sin deteccion de
caidas. Este modulo NO calcula inmovilidad ni caidas por su cuenta: reutiliza
los eventos que ya produce ``eldercare/rules.py`` (VIGILANCIA / AVISO) o que
declare una fuente externa (IMU, boton, etc.). Aqui solo se anaden reglas que
la capa de estancia/inmovilidad no puede ver porque necesitan sensores de cama
y de puertas:

- ``cama_sin_retorno``: salida de cama de noche sin volver en
  ``bed_return_watch_s`` (20 min por defecto).
- ``no_vuelve_cama``: la salida se prolonga ``bed_return_alert_s`` (45 min)
  o llega el amanecer sin volver a la cama.
- ``bano_prolongado``: visita al bano de mas de ``bathroom_s`` (20 min por
  defecto), medida con puerta/reed o presencia fusionada, no con inmovilidad.
- ``inmovilidad`` / ``caida_candidata``: reenvio clasificado de eventos
  externos; ``fall: NOT_INFERRED`` si el modulo no los infiere.

Reglas duras:
- Sin camara ni microfono: la entrada es presencia/estado de cama, puertas,
  zona UWB y eventos. Nada de audio ni imagen.
- Sin datos no hay aviso: un hueco mayor que ``max_gap_s`` pausa los
  acumulados (no los reinicia) y baja la confianza del resumen.
- Amanecer con gracia: una salida de cama en los ultimos
  ``morning_grace_s`` de la ventana nocturna no dispara "no vuelve"
  (levantarse por la manana es normal).
- El bano prolongado se prioriza sobre "no vuelve a la cama": si ya se aviso
  del bano, no se duplica el mismo episodio con la regla de cama.
- Una sola persona y un solo sensor de cama; no distingue visitas ni
  multi-persona. La confianza del resumen es de CALIDAD DE DATOS, no clinica.
"""
from __future__ import annotations

import math

LABEL = ('SIMULADO; bienestar nocturno; NO es monitorizacion medica; '
         'NO detecta caidas')

DEFAULT_NIGHT_WINDOWS = ((22 * 60, 8 * 60),)
DEFAULT_BATHROOM_ZONES = ('bano', 'baño', 'aseo', 'bathroom', 'wc')
DEFAULT_BEDROOM_ZONES = ('dormitorio', 'bedroom', 'cama')

# Tipos de evento propios (claves estables para la UI/BD posterior).
SALIDA_CAMA = 'salida_cama'
VUELTA_CAMA = 'vuelta_cama'
CAMA_SIN_RETORNO = 'cama_sin_retorno'
NO_VUELVE_CAMA = 'no_vuelve_cama'
BANO_PROLONGADO = 'bano_prolongado'
INMOVILIDAD = 'inmovilidad'
CAIDA_CANDIDATA = 'caida_candidata'

_FALL_WORDS = ('caida', 'fall')


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _normalize_zone(zone):
    if zone is None:
        return None
    return str(zone).strip().lower().replace('ñ', 'n')


class NightMonitor:
    """Maquina de estados pura para UNA noche y UNA persona.

    Entrada por muestra (``step``): ``t`` (reloj de ordenacion, estrictamente
    creciente), ``wall_t`` (epoch de pared; si falta se usa ``t`` en modo
    legacy de tests), ``bed_occupied`` (sensor de cama: presion/FSR/piezo),
    ``in_bathroom`` (presencia fusionada) o ``bathroom_door_open`` (reed) o
    ``zone`` (UWB), y opcionalmente ``elder_event`` (un evento ya emitido por
    ``ElderMonitor``). Devuelve un estado compacto por muestra.

    No publica MQTT, no escribe ficheros y no llama a nadie: es una capa de
    reglas determinista. ``night_summary()`` resume la noche.
    """

    def __init__(self, night_windows=DEFAULT_NIGHT_WINDOWS, utc_offset_min=0,
                 bed_return_watch_s=20 * 60, bed_return_alert_s=45 * 60,
                 bathroom_s=20 * 60, morning_grace_s=60 * 60,
                 max_gap_s=180, bathroom_zones=DEFAULT_BATHROOM_ZONES,
                 bedroom_zones=DEFAULT_BEDROOM_ZONES):
        if not isinstance(utc_offset_min, int):
            raise ValueError('utc_offset_min entero (simplificacion: sin DST)')
        for name, value in (('bed_return_watch_s', bed_return_watch_s),
                            ('bed_return_alert_s', bed_return_alert_s),
                            ('bathroom_s', bathroom_s),
                            ('max_gap_s', max_gap_s)):
            if not _finite(value) or value <= 0:
                raise ValueError('%s debe ser positivo y finito' % name)
        if bed_return_watch_s > bed_return_alert_s:
            raise ValueError('bed_return_watch_s > bed_return_alert_s')
        if not _finite(morning_grace_s) or morning_grace_s < 0:
            raise ValueError('morning_grace_s debe ser >= 0')
        self.night_windows = tuple(night_windows)
        for w in self.night_windows:
            if (not isinstance(w, (tuple, list)) or len(w) != 2
                    or any(not _finite(v) or not 0 <= v < 1440 for v in w)):
                raise ValueError('night_windows: pares (inicio, fin) en minutos 0..1439')
        self.utc_offset_min = utc_offset_min
        self.bed_return_watch = float(bed_return_watch_s)
        self.bed_return_alert = float(bed_return_alert_s)
        self.bathroom_s = float(bathroom_s)
        self.morning_grace = float(morning_grace_s)
        self.max_gap = float(max_gap_s)
        self.bathroom_zones = frozenset(_normalize_zone(z) for z in bathroom_zones)
        self.bedroom_zones = frozenset(_normalize_zone(z) for z in bedroom_zones)
        self.reset()

    # -- estado -----------------------------------------------------------
    def reset(self):
        self.last_t = None
        self.wall_t = None
        self.rejected = 0
        self._prev_night = None
        self._last_night = None
        self._begin_night()

    def _begin_night(self):
        self.events = []
        self.exits = 0
        self.bathroom_visits = 0
        self.night_away_s = 0.0
        self.bed_down = None
        self.bed_up = None
        self.bed = None
        self.out_since = None
        self.out_s = 0.0
        self.bed_watch = False
        self.bed_alert = False
        self.bed_grace = False
        self.bath_here = None       # True/False/None = desconocido
        self.visit_open = False
        self.visit_s = 0.0
        self.visit_warned = False
        self.bath_alert_out = False
        self._door_open = None
        self._door_latch = False
        self.night_samples = 0
        self.bed_samples = 0
        self.bath_observed = False
        self.night_s = 0.0
        self.gap_s = 0.0
        self._seen_elder = set()

    # -- reloj y ventana --------------------------------------------------
    def _local_minute(self, wall):
        return int(((wall + self.utc_offset_min * 60) % 86400) // 60)

    def _is_night(self, wall):
        m = self._local_minute(wall)
        for start, end in self.night_windows:
            if start <= end:
                if start <= m < end:
                    return True
            elif m >= start or m < end:  # cruza medianoche
                return True
        return False

    def _minutes_to_night_end(self, wall):
        m = self._local_minute(wall)
        best = None
        for start, end in self.night_windows:
            if start <= end:
                if start <= m < end:
                    left = end - m
                else:
                    continue
            elif m >= start:
                left = (1440 - m) + end
            elif m < end:
                left = end - m
            else:
                continue
            best = left if best is None else min(best, left)
        return best

    def _in_morning_grace(self, wall):
        left = self._minutes_to_night_end(wall)
        return left is not None and left * 60 <= self.morning_grace

    # -- eventos ----------------------------------------------------------
    def _emit(self, t, wall, kind, **kw):
        event = {
            't': t,
            'wall_t': wall,
            'type': kind,
            'label': LABEL,
            'simulated': True,
            'fall': 'NOT_INFERRED',
        }
        event.update(kw)
        self.events.append(event)
        return event

    def _state(self):
        return {
            'label': LABEL,
            'night': self._last_night,
            'simulated': True,
            'bed': self.bed,
            'out_s': round(self.out_s if self.out_since is not None else 0.0, 1),
            'in_bathroom': self.visit_open,
            'bath_s': round(self.visit_s if self.visit_open else 0.0, 1),
            'events': len(self.events),
            'fall': 'NOT_INFERRED',
        }

    # -- reglas -----------------------------------------------------------
    def _check_bed(self, t, wall):
        if self.out_since is None or self.bed_grace:
            return
        if self.visit_open or self.bath_alert_out:
            return  # el bano prolongado ya cubre este episodio
        if not self.bed_watch and self.out_s >= self.bed_return_watch:
            self._emit(t, wall, CAMA_SIN_RETORNO,
                       out_s=round(self.out_s, 1),
                       threshold_s=self.bed_return_watch,
                       message_key='night_bed_no_return_20m')
            self.bed_watch = True
        if not self.bed_alert and self.out_s >= self.bed_return_alert:
            self._emit(t, wall, NO_VUELVE_CAMA,
                       out_s=round(self.out_s, 1),
                       threshold_s=self.bed_return_alert,
                       reason='tiempo',
                       message_key='night_no_return_to_bed')
            self.bed_alert = True

    def _check_bath(self, t, wall):
        if not self.visit_open or self.visit_warned:
            return
        if self.visit_s < self.bathroom_s:
            return
        self._emit(t, wall, BANO_PROLONGADO,
                   bath_s=round(self.visit_s, 1),
                   threshold_s=self.bathroom_s,
                   message_key='night_bathroom_long')
        self.visit_warned = True
        self.bath_alert_out = True

    def _update_bed(self, t, wall, bed_occupied, night):
        if bed_occupied is None:
            return
        bed = bool(bed_occupied)
        prev = self.bed
        self.bed = bed
        if not night:
            if bed and self.out_since is not None:
                self.out_since = None
                self.out_s = 0.0
                self.bed_watch = self.bed_alert = False
                self.bed_grace = False
                self.bath_alert_out = False
            return
        self.bed_samples += 1
        if bed and self.out_since is not None:
            self._emit(t, wall, VUELTA_CAMA,
                       out_s=round(self.out_s, 1),
                       message_key='night_bed_return')
            self.night_away_s += self.out_s
            self.out_since = None
            self.out_s = 0.0
            self.bed_watch = self.bed_alert = False
            self.bed_grace = False
            self.bath_alert_out = False
        elif not bed and prev is True:
            self.exits += 1
            self.out_since = t
            self.out_s = 0.0
            self.bed_watch = self.bed_alert = False
            self.bed_grace = self._in_morning_grace(wall)
            self.bath_alert_out = False
            self.bed_up = wall
            self._emit(t, wall, SALIDA_CAMA, out_s=0.0,
                       gracia_amanecer=self.bed_grace,
                       message_key='night_bed_exit')
        elif bed and self.bed_down is None:
            self.bed_down = wall

    def _bathroom_state(self, in_bathroom, zone, door_open):
        if in_bathroom is not None:
            present = bool(in_bathroom)
        elif zone is not None:
            present = _normalize_zone(zone) in self.bathroom_zones
        elif door_open is not None:
            open_ = bool(door_open)
            if self._door_open is True and not open_:
                self._door_latch = True   # puerta cerrada: se asume dentro
            elif self._door_open is False and open_:
                self._door_latch = False  # puerta abierta: visita terminada
            self._door_open = open_
            present = self._door_latch
        else:
            return None
        self.bath_observed = True
        return present

    def _update_bathroom(self, present, night):
        if not night or present is None:
            self.bath_here = present
            return
        if present and not self.visit_open:
            self.bathroom_visits += 1
            self.visit_open = True
            self.visit_s = 0.0
            self.visit_warned = False
        elif not present and self.visit_open:
            self.visit_open = False
            self.visit_s = 0.0
        self.bath_here = present

    def _consume_elder_event(self, t, wall, event, night):
        if not night or not isinstance(event, dict):
            return
        etype = str(event.get('type', ''))
        zone = _normalize_zone(event.get('rule_zone', event.get('zone')))
        if zone in self.bathroom_zones:
            zone_class = 'bano'
        elif zone in self.bedroom_zones:
            zone_class = 'dormitorio'
        else:
            return
        key = (etype, zone_class, event.get('t'), event.get('still_s'))
        if key in self._seen_elder:
            return
        self._seen_elder.add(key)
        lower = etype.lower()
        if any(word in lower for word in _FALL_WORDS):
            self._emit(t, wall, CAIDA_CANDIDATA,
                       zone=zone_class, confirmed=False, source='evento_externo',
                       fall='CANDIDATO',
                       message_key='night_fall_candidate_%s' % zone_class)
        elif etype in ('vigilancia', 'aviso', 'inmovilidad'):
            self._emit(t, wall, INMOVILIDAD,
                       zone=zone_class, level=etype, reused=True,
                       source='eldercare.rules',
                       message_key='night_immobility_%s' % zone_class)

    # -- entrada ----------------------------------------------------------
    def step(self, t, *, wall_t=None, bed_occupied=None, in_bathroom=None,
             bathroom_door_open=None, zone=None, elder_event=None):
        if not _finite(t) or (self.last_t is not None and t <= self.last_t):
            self.rejected += 1
            return self._state()
        wall = wall_t if _finite(wall_t) else t
        dt = t - self.last_t if self.last_t is not None else 0.0
        gap = self.last_t is not None and dt > self.max_gap
        self.last_t = t
        self.wall_t = wall
        night = self._is_night(wall)
        if night and self._prev_night is not True:
            self._begin_night()
        elif not night and self._prev_night is True:
            self._finish_night()
        self._prev_night = night
        self._last_night = night
        if not night:
            return self._state()

        self.night_samples += 1
        self.night_s += dt
        if gap:
            self.gap_s += dt
        # El intervalo que termina en t pertenece al estado anterior.
        if self.out_since is not None and not gap:
            self.out_s += dt
            self._check_bed(t, wall)
        if self.bath_here is True and not gap:
            self.visit_s += dt
            self._check_bath(t, wall)
        self._update_bed(t, wall, bed_occupied, night)
        present = self._bathroom_state(in_bathroom, zone, bathroom_door_open)
        self._update_bathroom(present, night)
        self._consume_elder_event(t, wall, elder_event, night)
        return self._state()

    def _finish_night(self):
        if (self.out_since is not None and not self.bed_grace
                and not self.bath_alert_out
                and self.out_s >= self.bed_return_watch
                and not self.bed_alert):
            self._emit(self.last_t, self.wall_t, NO_VUELVE_CAMA,
                       out_s=round(self.out_s, 1),
                       threshold_s=self.bed_return_watch,
                       reason='amanecer',
                       message_key='night_no_return_to_bed')
            self.bed_alert = True

    # -- resumen ----------------------------------------------------------
    def _confidence(self):
        if self.night_samples == 0:
            return 0.0
        conf = self.bed_samples / float(self.night_samples)
        if not self.bath_observed:
            conf *= 0.75  # sin puerta/presencia de bano no se ven las visitas
        if self.night_s > 0:
            conf *= max(0.5, 1.0 - min(0.5, self.gap_s / self.night_s))
        return max(0.0, min(1.0, conf))

    def night_summary(self):
        """Resumen deterministico de la noche (calidad de datos, no clinica)."""
        away = self.night_away_s
        if self.out_since is not None:
            away += self.out_s
        conf = self._confidence()
        return {
            'label': LABEL,
            'mode': 'noche',
            'simulated': True,
            'night': self._last_night,
            'bed_down': self.bed_down,
            'bed_up': self.bed_up,
            'exits': self.exits,
            'bathroom_visits': self.bathroom_visits,
            'minutes_out': round(away / 60.0, 1),
            'events': [dict(e) for e in self.events],
            'confidence': round(conf, 2),
            'confidence_label': ('alta' if conf >= 0.8
                                 else 'media' if conf >= 0.5 else 'baja'),
            'confidence_note': 'calidad de datos simulados; no es confianza clinica',
            'fall': 'NOT_INFERRED',
        }
