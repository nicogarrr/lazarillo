"""SIMULATED adaptador delgado: plan v1 -> HA/eldercare/sport payloads.

Toda la geometría (validación, point-in-polygon y desempate) vive en
Indoor-UWB/mqtt/zones_plan.py, que es la ÚNICA implementación del repo.
Aquí solo se re-exportan sus funciones y se mantiene la clase `Monitor` con
su semántica histórica: exige UNA candidata e ignora `priority`
(`zone_at(..., policy='unique')`). Nunca envía MQTT. Sin detección de caídas.
"""
import math
import sys
from pathlib import Path

# El directorio tiene guion y no es importable: añadimos mqtt como hacen los
# demás módulos del repo (tests/mqtt/_path.py, eldercare/rules.py, ...).
_MQTT = str(Path(__file__).resolve().parents[2] / "mqtt")
if _MQTT not in sys.path:
    sys.path.insert(0, _MQTT)

from zones_plan import (  # noqa: E402  (path calculado arriba)
    POLICIES,
    is_finite as finite,
    validate_plan as validate,
    _inside as inside,
    zone_at,
)


class Monitor:
    def __init__(self, plan, immobile_s=60, radius_m=.25, max_gap_s=2):
        if any(not finite(v) or v <= 0 for v in (immobile_s, radius_m, max_gap_s)):
            raise ValueError('positive finite monitor limits required')
        self.plan = validate(plan)
        self.threshold = immobile_s
        self.radius = radius_m
        self.gap = max_gap_s
        self.last = None
        self.zone = None
        self.enter = None
        self.origin = None
        self.still = None

    def reset(self):
        self.zone = self.enter = self.origin = self.still = None

    def step(self, t, x, y, fix_valid=True, age_ms=0):
        if not finite(t) or (self.last is not None and t <= self.last):
            raise ValueError('strictly increasing finite timestamps')
        gap = self.last is not None and t - self.last > self.gap
        self.last = t
        valid = (fix_valid is True and finite(age_ms) and 0 <= age_ms <= 500
                 and finite(x) and finite(y))
        # Un dintel/solape es UNKNOWN: política 'unique', sin prioridades.
        zone = zone_at(self.plan, x, y, policy='unique') if valid else None
        if not valid or zone is None or gap:
            self.reset()
        if valid and zone is not None:
            if zone != self.zone:
                self.zone = zone
                self.enter = t
                self.origin = (x, y)
                self.still = t
            if math.dist((x, y), self.origin) > self.radius:
                self.origin = (x, y)
                self.still = t
        return {
            'label': 'SIMULATED; NOT medical or RF validation',
            'zone': self.zone or 'UNKNOWN',
            'position_m': [x, y] if valid else None,
            'dwell_s': t - self.enter if self.enter is not None else None,
            'immobility_indicator': (t - self.still >= self.threshold) if self.still is not None else None,
            'fall': 'NOT_INFERRED',
            'ha_mqtt_preview': {'topic': 'lazarillo/sim/tag/demo/zone',
                                'payload': self.zone or 'UNKNOWN', 'retain': False},
            'sport_position_valid': bool(valid and self.zone is not None),
        }
