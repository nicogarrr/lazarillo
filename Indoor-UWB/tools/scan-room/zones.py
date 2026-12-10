"""SIMULATED shared plan -> HA/elder care/sport payloads. Never sends MQTT.
Not medical monitoring. No fall inference. Horizontal positions only.

The zone semantics are NOT reimplemented here: they come from the single
source ``Indoor-UWB/mqtt/zones_core.py`` (v1 plan, metres, simple polygons,
boundary excluded, optional priority and z_min/z_max). ``Monitor.step`` takes
an optional finite ``z``; callers must pass None when the UWB z is clamped or
otherwise untrusted.
"""
import importlib.util
import math
from pathlib import Path

_CORE = Path(__file__).resolve().parents[2] / 'mqtt' / 'zones_core.py'
if not _CORE.is_file():
    raise ImportError('shared zones_core.py not found at %s' % _CORE)
_spec = importlib.util.spec_from_file_location('lazarillo_zones_core', _CORE)
_core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_core)

finite = _core.is_finite
validate = _core.validate_plan
inside = _core.inside
zone_at = _core.zone_at


class Monitor:
    def __init__(self,plan,immobile_s=60,radius_m=.25,max_gap_s=2):
        if any(not finite(v) or v<=0 for v in (immobile_s,radius_m,max_gap_s)):raise ValueError('positive finite monitor limits required')
        self.plan=validate(plan);self.threshold=immobile_s;self.radius=radius_m;self.gap=max_gap_s
        self.last=None;self.zone=None;self.enter=None;self.origin=None;self.still=None
    def reset(self):self.zone=self.enter=self.origin=self.still=None
    def step(self,t,x,y,fix_valid=True,age_ms=0,z=None):
        if not finite(t) or (self.last is not None and t<=self.last):raise ValueError('strictly increasing finite timestamps')
        gap=self.last is not None and t-self.last>self.gap;self.last=t
        valid=fix_valid is True and finite(age_ms) and 0<=age_ms<=500 and finite(x) and finite(y)
        # UNKNOWN with a valid fix iff outside, on a boundary, tied on max
        # priority, or (finite z only) outside its z band.
        zone=zone_at(self.plan,x,y,z) if valid else None
        if not valid or zone is None or gap:self.reset()
        if valid and zone is not None:
            if zone!=self.zone:self.zone=zone;self.enter=t;self.origin=(x,y);self.still=t
            if math.dist((x,y),self.origin)>self.radius:self.origin=(x,y);self.still=t
        return {'label':'SIMULATED; NOT medical or RF validation','zone':self.zone or 'UNKNOWN',
                'position_m':[x,y] if valid else None,'dwell_s':t-self.enter if self.enter is not None else None,
                'immobility_indicator':(t-self.still>=self.threshold) if self.still is not None else None,
                'fall':'NOT_INFERRED','ha_mqtt_preview':{'topic':'lazarillo/sim/tag/demo/zone','payload':self.zone or 'UNKNOWN','retain':False},
                'sport_position_valid':bool(valid and self.zone is not None)}
