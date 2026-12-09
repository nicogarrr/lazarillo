"""Nucleo unico del plano de zonas v1 de Lazarillo (metros, simulacion).

Este modulo es la UNICA fuente de semantica de zonas. Lo usan:

- ``mqtt/zones_plan.py`` (producto/HA/instalador),
- ``tools/scan-room/zones.py`` (previsualizacion scan-room),
- ``eldercare/rules.py`` (reglas de estancia/inmovilidad).

Contrato (documentado y cubierto por tests de paridad):

- ``version`` 1 y ``units`` "m"; ``zones`` 1..100, ids unicos
  ``[A-Za-z0-9_-]{1,64}``.
- Poligonos SIMPLES (sin auto-interseccion), 3..100 vertices, coordenadas
  finitas ``|v| <= 500`` m. El BORDE se excluye: una frontera compartida
  (p. ej. un marco de puerta) no pertenece a ninguna zona -> UNKNOWN.
- Campos opcionales por zona:
  * ``name`` texto, ``kind`` room/furniture/track/other (informativo).
  * ``priority`` entero (0 por defecto). El punto puede caer en varias zonas
    anidadas (cama dentro de dormitorio); gana la de mayor prioridad. Empate
    a la prioridad maxima -> None (UNKNOWN), igual que un solape sin
    prioridades.
  * ``z_min``/``z_max``: franja vertical en metros, ambos juntos y
    ``z_min < z_max``. SOLO filtra si el llamador pasa una ``z`` finita; sin
    ``z`` (o con ``z=None``) la franja no se aplica (fallback 2D). La
    comparacion es INCLUSIVA en ambos extremos.
  * ``inhibits_fall`` bool (informativo; el modulo de caidas es otro carril).
- Sin inferencia automatica de zonas: los poligonos los define el usuario.

La ``z`` del UWB puede venir marcada como no fiable (``z_clamped``); los
llamadores deben pasar ``z=None`` en ese caso para no filtrar por altura.
"""
import math
import re

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")  # id en topicos MQTT y unique_ids HA
_KINDS = ("room", "furniture", "track", "other")


def is_finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _validate_polygon(p):
    if not isinstance(p, list) or not 3 <= len(p) <= 100:
        raise ValueError("polygon: 3..100 vertices")
    for q in p:
        if (not isinstance(q, list) or len(q) != 2
                or any(not is_finite(v) or abs(v) > 500 for v in q)):
            raise ValueError(f"polygon: punto invalido {q!r} (finito, |v|<=500 m)")
    edges = list(zip(p, p[1:] + p[:1]))
    for a, b in edges:
        if math.dist(a, b) < 1e-6:
            raise ValueError("polygon: vertices duplicados")
    for i, (a, b) in enumerate(edges):
        for j, (c, d) in enumerate(edges):
            if j <= i or (j - i) in (1, len(edges) - 1):
                continue  # la propia arista y las adyacentes
            if (_orient(a, b, c) * _orient(a, b, d) <= 0
                    and _orient(c, d, a) * _orient(c, d, b) <= 0
                    and max(min(a[0], b[0]), min(c[0], d[0])) <= min(max(a[0], b[0]), max(c[0], d[0]))
                    and max(min(a[1], b[1]), min(c[1], d[1])) <= min(max(a[1], b[1]), max(c[1], d[1]))):
                raise ValueError("polygon: auto-interseccion")
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
    if abs(area) < 1e-6:
        raise ValueError("polygon: area degenerada")


def validate_plan(plan):
    """Valida un plan y lo devuelve. ValueError con motivo si no vale."""
    if not isinstance(plan, dict):
        raise ValueError("plan: objeto JSON requerido")
    if plan.get("version") != 1 or plan.get("units") != "m":
        raise ValueError("plan: version 1 y units 'm' requeridos")
    if "label" in plan and not isinstance(plan["label"], str):
        raise ValueError("plan: label debe ser texto")
    zones = plan.get("zones")
    if not isinstance(zones, list) or not zones or len(zones) > 100:
        raise ValueError("plan: zones 1..100 requerido")
    ids = set()
    for z in zones:
        if not isinstance(z, dict):
            raise ValueError("zona: objeto requerido")
        zid = z.get("id")
        if not isinstance(zid, str) or not _ID_RE.match(zid) or zid in ids:
            raise ValueError(f"zona: id unico [A-Za-z0-9_-] requerido, recibido {zid!r}")
        ids.add(zid)
        if "name" in z and not isinstance(z["name"], str):
            raise ValueError(f"zona {zid}: name debe ser texto")
        if "kind" in z and z["kind"] not in _KINDS:
            raise ValueError(f"zona {zid}: kind debe ser uno de {_KINDS}")
        if "priority" in z and (not isinstance(z["priority"], int) or isinstance(z["priority"], bool)):
            raise ValueError(f"zona {zid}: priority entera requerida")
        if "inhibits_fall" in z and not isinstance(z["inhibits_fall"], bool):
            raise ValueError(f"zona {zid}: inhibits_fall booleano requerido")
        zmin, zmax = z.get("z_min"), z.get("z_max")
        if (zmin is None) != (zmax is None):
            raise ValueError(f"zona {zid}: z_min y z_max van juntos")
        if zmin is not None:
            if (not is_finite(zmin) or not is_finite(zmax) or not zmin < zmax
                    or abs(zmin) > 100 or abs(zmax) > 100):
                raise ValueError(f"zona {zid}: se requiere z_min<z_max finitos (|z|<=100)")
        _validate_polygon(z.get("polygon"))
    return plan


# Alias historico: tools/scan-room/zones.py y eldercare/rules.py validaban con
# ``validate``; ahora ambas rutas delegan aqui.
validate = validate_plan


def inside(p, poly):
    """Punto en poligono, borde EXCLUIDO (una frontera compartida no es zona)."""
    x, y = p
    hit = False
    for a, b in zip(poly, poly[1:] + poly[:1]):
        cross = (x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])
        if (abs(cross) < 1e-8
                and min(a[0], b[0]) - 1e-8 <= x <= max(a[0], b[0]) + 1e-8
                and min(a[1], b[1]) - 1e-8 <= y <= max(a[1], b[1]) + 1e-8):
            return False  # en el borde
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
            hit = not hit
    return hit


def zone_at(plan, x, y, z=None):
    """Id de la zona que contiene (x, y), o None (fuera, borde o empate).

    Con varias candidatas gana la de mayor ``priority``; empate a la maxima
    -> None (UNKNOWN). La franja z solo filtra cuando ``z`` es finita.
    """
    if not (is_finite(x) and is_finite(y)):
        return None
    best, best_pri = [], None
    for zn in plan["zones"]:
        if not inside((x, y), zn["polygon"]):
            continue
        if is_finite(z) and zn.get("z_min") is not None and not (zn["z_min"] <= z <= zn["z_max"]):
            continue
        pri = zn.get("priority", 0)
        if best_pri is None or pri > best_pri:
            best, best_pri = [zn["id"]], pri
        elif pri == best_pri:
            best.append(zn["id"])
    return best[0] if len(best) == 1 else None
