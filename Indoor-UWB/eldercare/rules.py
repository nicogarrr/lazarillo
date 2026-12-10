#!/usr/bin/env python3
"""Reglas de aviso de estancia e inmovilidad para el escenario "ancianos"
(persona mayor que vive sola) sobre posiciones UWB ya filtradas.

SIMULADO / DISENO: sin hardware y sin validacion clinica. NO detecta caidas
y NO es monitorizacion medica. Es la capa lenta de contexto (en que
estancia esta la persona y cuanto lleva inmovil) que complementa la alarma
rapida IMU/UWB-z de docs/ARQUITECTURA_FUSION.md. Los umbrales por defecto
son hipotesis de partida [supuesto] a calibrar por vivienda y persona.

Reglas duras heredadas de lo medido en el repo:
- El hint CSI "estancia vacia" NUNCA suprime un aviso: en datos reales la
  confirmacion CSI es priorizadora (~78% vacia / ~70% persona correcta,
  lote 43), asi que solo cambia la prioridad del aviso
  (POR_VERIFICAR / CONFIRMADA_PRESENCIA), nunca lo cancela.
- Sin muestras validas no hay evidencia de inmovilidad: un hueco de datos
  PAUSA el acumulado (no lo reinicia) y pasado un limite se avisa como
  problema de datos/dispositivo (NO_DATOS), nunca como aviso de persona.
- Zona UNKNOWN (marco de puerta/borde o solape) con fixes validos NO pausa
  la inmovilidad: una persona inmovil en un marco es un caso real. Se
  evalua con el perfil propio UNKNOWN.
- Un tag = una persona. Multi-persona con un solo tag no se distingue
  (limitacion documentada en README.md y docs/ELDERCARE_REGLAS.md).
- El contrato IMU (tag_worn) es un EXPERIMENTO separado, desactivado por
  defecto y NO es ruta de alarmas: con el valor por defecto
  (tag_worn_suppresses=False) jamas suprime el baseline UWB; solo anota
  TAG_NO_PUESTO_SOSPECHA. La supresion es opt-in y esta etiquetada como
  experimental en README.md y docs/ELDERCARE_REGLAS.md.

Plano: UNA sola fuente de semantica, mqtt/zones_core.py (formato v1,
metros, borde excluido, prioridad y franja z_min/z_max), importado por ruta
porque este modulo se ejecuta como script sin paquete. tools/scan-room y
mqtt/zones_plan.py delegan en el mismo nucleo; los tests de paridad lo
comprueban. Si el nucleo se mueve, este modulo falla en voz alta.

La z NUNCA se usa aqui: las reglas son 2D (las alturas del TFG no eran
fiables). Por eso un fix con ``z_clamped=true`` puede seguir alimentando
estancia/inmovilidad con x/y validos; product pasa solo x/y.
"""
from __future__ import annotations
import importlib.util
import math
from pathlib import Path

LABEL = 'SIMULADO; NO es monitorizacion medica ni deteccion de caidas'

UNKNOWN_ZONE = '_unknown'   # fixes validos fuera de toda zona (marcos, huecos)
DEFAULT_RULE = '_default'

OK, WATCH, ALERT = 'OK', 'VIGILANCIA', 'AVISO'
NO_DATOS, TAG_NO_PUESTO = 'NO_DATOS', 'TAG_NO_PUESTO'


def _load_zones():
    p = Path(__file__).resolve().parent.parent / 'mqtt' / 'zones_core.py'
    if not p.is_file():
        raise ImportError('nucleo de zonas v1 no encontrado en %s' % p)
    spec = importlib.util.spec_from_file_location('lazarillo_zones_core', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_z = _load_zones()
validate_plan = _z.validate_plan
_zone_at = _z.zone_at


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# [supuesto] hipotesis de partida, a calibrar por vivienda y persona; sin
# validacion clinica. watch_s = aviso suave; alert_s = aviso alto. La
# ventana watch->alert actua como confirmacion anti falsos positivos.
# None = no avisar por inmovilidad en esa franja (p. ej. dormir de noche).
DEFAULT_RULES = {
    'aseo':       {'watch_s': 900,  'alert_s': 1500},
    'bano':       {'watch_s': 900,  'alert_s': 1500},
    'pasillo':    {'watch_s': 600,  'alert_s': 900},
    'entrada':    {'watch_s': 600,  'alert_s': 900},
    'dormitorio': {'watch_s': 7200, 'alert_s': 10800,
                   'night_watch_s': None, 'night_alert_s': None},
    'salon':      {'watch_s': 5400, 'alert_s': 10800,
                   'night_watch_s': 2700, 'night_alert_s': 5400},
    'cocina':     {'watch_s': 3600, 'alert_s': 7200,
                   'night_watch_s': 1800, 'night_alert_s': 3600},
    UNKNOWN_ZONE: {'watch_s': 1200, 'alert_s': 2700},
    DEFAULT_RULE: {'watch_s': 5400, 'alert_s': 10800,
                   'night_watch_s': 2700, 'night_alert_s': 5400},
}


class ElderMonitor:
    """Maquina de estados de estancia/inmovilidad para UN tag.

    Entrada por muestra: t (reloj de ORDENACION, estrictamente creciente:
    monotono en vivo, received_s en replay), wall_t (epoch de pared para la
    franja dia/noche; separado del anterior), x, y (m), fix_valid, age_ms
    (como publica el firmware), y opcionales csi_room_empty (hint CSI,
    priorizador) y tag_worn (contrato IMU simulado). Los avisos se evaluan
    por estancia y franja (dia/noche). Si wall_t no se da, se usa t (modo
    legacy de tests); el servicio vivo SIEMPRE pasa wall_t epoch.

    max_age_ms: frescura maxima del fix UWB que cuenta como evidencia
    (default 500, el criterio legacy de scan-room). Product le pasa el
    max_age_ms validado del config para que este piso no tenga un 500
    cableado distinto del que acepta Consumer.
    """

    def __init__(self, plan, rules=None, night_windows=((22 * 60, 8 * 60),),
                 utc_offset_min=0, radius_m=0.25, max_gap_s=120,
                 no_data_s=900, unknown_grace_s=60, zone_confirm_s=10,
                 cooldown_watch_s=0, tag_worn_suppresses=False,
                 max_age_ms=500):
        self.plan = validate_plan(plan)
        self.rules = {k: dict(v) for k, v in DEFAULT_RULES.items()}
        if rules:
            for k, v in rules.items():
                self.rules.setdefault(k, {}).update(v)
        for name, r in self.rules.items():
            for k in ('watch_s', 'alert_s', 'night_watch_s', 'night_alert_s'):
                v = r.get(k)
                if v is not None and (not _finite(v) or v <= 0):
                    raise ValueError('umbral %s.%s debe ser positivo o None' % (name, k))
            for pre in ('', 'night_'):
                w, a = r.get(pre + 'watch_s'), r.get(pre + 'alert_s')
                if w is not None and a is not None and w > a:
                    raise ValueError('watch_s > alert_s en %s' % name)
        self.night_windows = tuple(night_windows)
        for w in self.night_windows:
            if (not isinstance(w, (tuple, list)) or len(w) != 2
                    or any(not _finite(v) or not 0 <= v < 1440 for v in w)):
                raise ValueError('night_windows: pares (inicio, fin) en minutos 0..1439')
        for v in (radius_m, max_gap_s, no_data_s, unknown_grace_s, zone_confirm_s):
            if not _finite(v) or v <= 0:
                raise ValueError('limites del monitor deben ser positivos y finitos')
        if not _finite(cooldown_watch_s) or cooldown_watch_s < 0:
            raise ValueError('cooldown_watch_s debe ser >= 0')
        if not _finite(max_age_ms) or max_age_ms <= 0:
            raise ValueError('max_age_ms debe ser positivo y finito')
        if not isinstance(utc_offset_min, int):
            raise ValueError('utc_offset_min entero (simplificacion: sin DST)')
        self.tag_worn_suppresses = bool(tag_worn_suppresses)
        self.utc_offset_min = utc_offset_min
        self.radius = radius_m
        self.max_gap = max_gap_s
        self.no_data = no_data_s
        self.unknown_grace = unknown_grace_s
        self.zone_confirm = zone_confirm_s
        self.cooldown_watch = cooldown_watch_s
        self.max_age_ms = max_age_ms
        self.reset()

    def reset(self):
        self.last_t = None
        self.wall_t = None         # epoch de pared (solo franja dia/noche)
        self.last_valid_t = None
        self.zone = None          # zona confirmada (histeresis)
        self.zone_enter = None
        self.cand = None          # zona candidata pendiente de confirmar
        self.cand_since = None
        self.origin = None        # origen de la quietud actual
        self.still_s = 0.0        # segundos de quietud CON evidencia
        self.unknown_s = 0.0      # racha de fixes validos fuera de zona
        self.worn = None          # None = desconocido (IMU opcional)
        self.csi_empty = None     # None = sin hint CSI
        self.level = OK
        self.cooldown_until = 0.0
        self.rejected = 0         # muestras con reloj no creciente / no finito
        self.events = []

    # -- internos ---------------------------------------------------------
    def _is_night(self, t):
        # Franja horaria SIEMPRE sobre epoch de pared. El reloj de ordenacion
        # (monotono en vivo) no tiene hora del dia: usarlo aqui fue el bug H7.
        wall = self.wall_t if self.wall_t is not None else t
        m = int(((wall + self.utc_offset_min * 60) % 86400) // 60)
        for start, end in self.night_windows:
            if start <= end:
                if start <= m < end:
                    return True
            elif m >= start or m < end:  # cruza medianoche (22:00-08:00)
                return True
        return False

    def _raw_zone(self, x, y):
        # Misma fuente que producto/scan-room: borde/solape sin prioridad =
        # UNKNOWN; prioridad maxima desempata zonas anidadas. Sin z: las
        # reglas son 2D y una z clamped no puede cambiar la estancia.
        return _zone_at(self.plan, x, y)

    def _track_zone(self, t, raw):
        if raw is None:
            return  # UNKNOWN no cambia la zona confirmada ni la candidata
        if self.zone is None and self.cand is None:
            # primera adquisicion: sin zona previa no hay transicion que filtrar
            self.zone, self.zone_enter = raw, t
            return
        if raw == self.zone:
            self.cand = None
        elif raw == self.cand:
            if t - self.cand_since >= self.zone_confirm:
                self.zone, self.zone_enter = raw, t
                self.cand = None
        else:
            self.cand, self.cand_since = raw, t

    def _rule_zone(self):
        if self.zone is None or self.unknown_s > self.unknown_grace:
            return UNKNOWN_ZONE
        return self.zone

    def _thresholds(self, rule_zone, night):
        prof = self.rules.get(rule_zone, self.rules[DEFAULT_RULE])
        if night:
            w = prof['night_watch_s'] if 'night_watch_s' in prof else prof['watch_s']
            a = prof['night_alert_s'] if 'night_alert_s' in prof else prof['alert_s']
        else:
            w, a = prof['watch_s'], prof['alert_s']
        return w, a

    def _emit(self, t, kind, **kw):
        ev = {'t': t, 'type': kind, 'label': LABEL}
        ev.update(kw)
        self.events.append(ev)

    # -- entrada ----------------------------------------------------------
    def update_csi_hint(self, room_empty):
        """Fija/limpia el hint CSI sin avanzar el reloj de la persona.

        None = sin observacion fresca (se limpia el hint anterior). Solo
        prioriza avisos: jamas cambia nivel, cierra ni suprime nada.
        """
        self.csi_empty = None if room_empty is None else bool(room_empty)

    def step(self, t, x=None, y=None, *, fix_valid=True, age_ms=0,
             csi_room_empty=None, tag_worn=None, wall_t=None):
        # reloj no finito o no creciente: muestra rechazada, nunca rompe el flujo
        if not _finite(t) or (self.last_t is not None and t <= self.last_t):
            self.rejected += 1
            return self._state(self.last_t if _finite(self.last_t) else 0.0)
        # wall_t es el unico reloj valido para hora del dia; None = legacy.
        self.wall_t = wall_t if _finite(wall_t) else None
        dt = t - self.last_t if self.last_t is not None else 0.0
        gap = self.last_t is not None and dt > self.max_gap
        self.last_t = t
        if tag_worn is not None:
            worn = bool(tag_worn)
            if worn is False and self.worn is not False:
                # anotacion informativa; con el default NO suprime el baseline
                self._emit(t, 'tag_no_puesto_sospecha',
                           supprime=self.tag_worn_suppresses)
            self.worn = worn
        if csi_room_empty is not None:
            self.csi_empty = bool(csi_room_empty)

        valid = (fix_valid is True and _finite(age_ms) and 0 <= age_ms <= self.max_age_ms
                 and _finite(x) and _finite(y))
        if valid:
            if self.last_valid_t is not None and t - self.last_valid_t > self.no_data:
                # el hueco supero no_data_s: durante ese tramo el sistema estaba
                # ciego. Es un aviso de dispositivo/datos, NUNCA de persona.
                self._emit(t, 'no_datos', gap_s=t - self.last_valid_t)
                self._emit(t, 'datos_ok')
            self.last_valid_t = t
            raw = self._raw_zone(x, y)
            self._track_zone(t, raw)
            if self.origin is None or math.dist((x, y), self.origin) > self.radius:
                self.origin = (x, y)
                self.still_s = 0.0
                self._set_level(t, OK)  # el movimiento resuelve cualquier aviso
            elif not gap:
                self.still_s += dt
            # hueco de datos: la quietud se pausa, no se reinicia
            if raw is None:
                self.unknown_s = self.unknown_s if gap else self.unknown_s + dt
            else:
                self.unknown_s = 0.0
        return self._state(t)

    def _set_level(self, t, level):
        prev = self.level
        if level == prev:
            return
        if level == WATCH:
            self._emit(t, 'vigilancia', zone=self._rule_zone(), still_s=self.still_s)
        elif level == ALERT:
            self._emit(t, 'aviso', zone=self._rule_zone(), still_s=self.still_s)
        elif prev in (WATCH, ALERT) and level == OK:
            self._emit(t, 'resuelto', zone=self._rule_zone(),
                       prev=prev, still_s=self.still_s)
            if prev == WATCH:
                self.cooldown_until = t + self.cooldown_watch
        self.level = level

    def _state(self, t):
        night = self._is_night(t)
        data_ok = self.last_valid_t is not None and t - self.last_valid_t <= self.no_data
        if not data_ok:
            state = NO_DATOS
        elif self.worn is False and self.tag_worn_suppresses:
            # SOLO opt-in experimental: el baseline UWB nunca se suprime por defecto
            state = TAG_NO_PUESTO
            if self.level != OK:
                self._set_level(t, OK)
        else:
            rule_zone = self._rule_zone()
            w, a = self._thresholds(rule_zone, night)
            level = OK
            if a is not None and self.still_s >= a:
                level = ALERT  # un AVISO nunca se enfria por cooldown
            elif w is not None and self.still_s >= w:
                level = WATCH
            if level == WATCH and t < self.cooldown_until:
                level = OK
            self._set_level(t, level)
            state = self.level
        priority = None
        if state in (WATCH, ALERT):
            priority = ('POR_VERIFICAR' if self.csi_empty is True
                        else 'CONFIRMADA_PRESENCIA' if self.csi_empty is False
                        else 'SIN_CSI')
        return {
            'label': LABEL,
            'state': state,
            'zone': self.zone or 'UNKNOWN',
            'rule_zone': self._rule_zone(),
            'dwell_s': t - self.zone_enter if self.zone_enter is not None else None,
            'still_s': round(self.still_s, 3),
            'night': night,
            'csi_room_empty': self.csi_empty,
            'tag_worn': self.worn,
            'tag_worn_note': ('TAG_NO_PUESTO_SOSPECHA (experimento IMU; no suprime el baseline UWB)'
                              if self.worn is False and not self.tag_worn_suppresses else None),
            'priority': priority,
            'fall': 'NOT_INFERRED',
            'ha_mqtt_preview': {
                'topic': 'lazarillo/sim/ancianos/tag1/estado',
                'payload': state,
                'retain': False,
            },
        }
