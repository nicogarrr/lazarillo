"""Ocupación por zona con tri-estado, derivada SOLO de tags y su edad.

SIMULADO. Función pura: ni MQTT, ni red, ni reloj, ni efectos. La usan
`mqtt/bridge.py` (ON/OFF por expiración de edad) y
`product-ui/ha/snapshot.py` (zonas del snapshot), para que ambas respuestas
sean idénticas ante el mismo conjunto de tags.

Semántica [SUPUESTO: umbrales a calibrar con captura real]:
- FRESCO:     age_s <= fresh_s
- VIEJO:      fresh_s < age_s <= stale_s
- SIN_DATOS:  age_s > stale_s, age_s None o fix_valid != True

`occupied` es:
- True  -> al menos un tag con fix válido y NO SIN_DATOS (confirma presencia);
- None  -> no hay confirmación, pero hay algún tag ciego (SIN_DATOS / sin
           fix): UNKNOWN, NO es "persona ausente" ni evidencia de quietud;
- False -> no hay ningún tag en la zona (libre).

La confirmación se mantiene hasta `stale_s` (incluye VIEJO, como en el
snapshot): un tag que deja de enviar deja de marcar ocupado al superar ese
limite. `fresh_s` separa FRESCO de VIEJO y ordena los umbrales; no endurece
la confirmación porque un VIEJO sigue siendo dato recibido, no un hueco.
La zona `UNKNOWN` (o cualquier id no declarado en `zones`) no cuenta como
ocupación de ninguna zona: UNKNOWN nunca es ausencia.
"""
from __future__ import annotations

import math

FRESH_S, STALE_S = 2.0, 10.0  # [SUPUESTO] a calibrar con captura real
HEALTH = ("FRESCO", "VIEJO", "SIN_DATOS")


def is_finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def health_of(age_s, fresh_s=FRESH_S, stale_s=STALE_S):
    """FRESCO / VIEJO / SIN_DATOS. None = nunca envió; dato malo -> ValueError."""
    _check_thresholds(fresh_s, stale_s)
    if age_s is None:
        return "SIN_DATOS"
    if not is_finite(age_s) or age_s < 0:
        raise ValueError("age_s finito >= 0 o None requerido")
    if age_s <= fresh_s:
        return "FRESCO"
    if age_s <= stale_s:
        return "VIEJO"
    return "SIN_DATOS"


def _check_thresholds(fresh_s, stale_s):
    if (not is_finite(fresh_s) or not is_finite(stale_s)
            or fresh_s < 0 or stale_s < fresh_s):
        raise ValueError("se requieren 0 <= fresh_s <= stale_s finitos")


def tag_health(tag, fresh_s=FRESH_S, stale_s=STALE_S):
    """(health, zone_id) de un tag crudo o normalizado. Valida fail-closed."""
    if not isinstance(tag, dict):
        raise ValueError("tag debe ser objeto")
    zone = tag.get("zone")
    if zone is not None and not isinstance(zone, str):
        raise ValueError("tag.zone debe ser texto o None")
    return health_of(tag.get("age_s"), fresh_s, stale_s), zone


def occupancy_from_tags(tags, zones, fresh_s=FRESH_S, stale_s=STALE_S):
    """Devuelve {zone_id: {occupied, count, stale_count}} para cada zona.

    `tags`: iterable de dicts con `zone`, `fix_valid` y `age_s` (segundos
    desde la última recepción; None = nunca recibido).
    `zones`: iterable de ids (str) o de dicts con clave `id`.
    Lanza ValueError ante umbrales, zonas o edades malas: fail-closed.
    """
    _check_thresholds(fresh_s, stale_s)
    out = {}
    for z in zones:
        zid = z.get("id") if isinstance(z, dict) else z
        if not isinstance(zid, str) or not zid:
            raise ValueError(f"zona: id único requerido: {zid!r}")
        if zid in out:
            raise ValueError(f"zona duplicada: {zid!r}")
        out[zid] = {"occupied": False, "count": 0, "stale_count": 0}
    for tag in tags:
        health, zone = tag_health(tag, fresh_s, stale_s)
        if zone not in out:
            continue  # UNKNOWN / zona no declarada: no es ausencia de nadie
        if health == "SIN_DATOS" or tag.get("fix_valid") is not True:
            out[zone]["stale_count"] += 1
        else:
            out[zone]["count"] += 1
    for v in out.values():
        v["occupied"] = True if v["count"] else (None if v["stale_count"] else False)
    return out
