"""Plan de zonas de Lazarillo: ÚNICA implementación geométrica del repo.

SIMULADO. Aquí viven `validate_plan`, `_inside` y `zone_at`; los demás módulos
(tools/scan-room/zones.py, eldercare/rules.py, mqtt/bridge.py) importan de aquí
en vez de reimplementar point-in-polygon. Formato v1 (metros, polígonos
simples), ampliado con campos OPCIONALES:

- ``name``         nombre legible (HA lo muestra); por defecto el id.
- ``kind``         "room" | "furniture" | "track" | "other" (informativo).
- ``priority``     entero, 0 por defecto: desempata zonas anidadas (una cama
                   dentro de un dormitorio). Empate a prioridad máxima -> None.
- ``z_min``/``z_max``  franja vertical en m; solo filtra si el mensaje trae z
                   finita. EXPERIMENTAL [supuesto]: la z del TFG no era fiable;
                   sin z en el mensaje la franja no se aplica (fallback 2D).
- ``inhibits_fall``    bool: zona donde la regla de caída lenta NO debe saltar
                   (cama, sofá; FP medido en emulador, ver
                   Indoor-UWB/docs/RESUMEN_VALIDACION.md). Informativo: el
                   módulo de caídas es de otro agente.

Sin inferencia automática de zonas: los polígonos los define/registra el
usuario (a mano o desde un escaneo registrado, ver tools/scan-room).

POLÍTICAS DE DESEMPATE (`zone_at(..., policy=...)`)
---------------------------------------------------
- ``"priority"`` (por defecto): entre varias zonas que contienen el punto
  gana la de mayor ``priority`` (0 si falta). Empate a la máxima -> None.
  La usa el puente MQTT y Home Assistant: permite cama (priority 1) dentro
  de dormitorio (priority 0).
- ``"unique"`` (modo estricto del escáner/eldercare): exige UNA ÚNICA
  candidata e IGNORA ``priority``; dos polígonos solapados -> None aunque
  uno tenga más prioridad. Conserva la semántica histórica de
  tools/scan-room/zones.py, donde un dintel/solape es UNKNOWN.

En ambas políticas el borde está excluido y la tangencia/colinealidad NO
cuenta como cruce (frontera compartida = UNKNOWN). Un id de zona no es un
hecho: el mismo id con polígonos distintos en dos planos es una decisión
de configuración del llamador, no de esta geometría.
"""
import math
import re

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")  # el id va en tópicos MQTT y unique_ids de HA
_KINDS = ("room", "furniture", "track", "other")
POLICIES = ("priority", "unique")


def is_finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _validate_polygon(p):
    if not isinstance(p, list) or not 3 <= len(p) <= 100:
        raise ValueError("polygon: 3..100 vértices")
    for q in p:
        if (not isinstance(q, list) or len(q) != 2
                or any(not is_finite(v) or abs(v) > 500 for v in q)):
            raise ValueError(f"polygon: punto inválido {q!r} (finito, |v|<=500 m)")
    edges = list(zip(p, p[1:] + p[:1]))
    for a, b in edges:
        if math.dist(a, b) < 1e-6:
            raise ValueError("polygon: vértices duplicados")
    for i, (a, b) in enumerate(edges):
        for j, (c, d) in enumerate(edges):
            if j <= i or (j - i) in (1, len(edges) - 1):
                continue  # la propia arista y las adyacentes
            if (_orient(a, b, c) * _orient(a, b, d) <= 0
                    and _orient(c, d, a) * _orient(c, d, b) <= 0
                    and max(min(a[0], b[0]), min(c[0], d[0])) <= min(max(a[0], b[0]), max(c[0], d[0]))
                    and max(min(a[1], b[1]), min(c[1], d[1])) <= min(max(a[1], b[1]), max(c[1], d[1]))):
                raise ValueError("polygon: auto-intersección")
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
    if abs(area) < 1e-6:
        raise ValueError("polygon: área degenerada")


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
            raise ValueError(f"zona: id único [A-Za-z0-9_-] requerido, recibido {zid!r}")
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


def _inside(p, poly):
    """Punto en polígono, borde EXCLUIDO (misma convención que scan-room:
    una frontera compartida, p.ej. un dintel, no pertenece a ninguna zona)."""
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


def _candidates(plan, x, y, z=None):
    """Zonas (no solo ids) que contienen el punto, borde excluido."""
    if not (is_finite(x) and is_finite(y)):
        return []
    hits = []
    for zn in plan["zones"]:
        if not _inside((x, y), zn["polygon"]):
            continue
        if is_finite(z) and zn.get("z_min") is not None and not (zn["z_min"] <= z <= zn["z_max"]):
            continue
        hits.append(zn)
    return hits


def zone_at(plan, x, y, z=None, policy="priority"):
    """Id de la zona que contiene (x, y), o None (fuera/borde/desempate).

    ``policy='priority'`` (por defecto): gana la mayor ``priority``; empate
    a la máxima -> None. ``policy='unique'``: exige una sola candidata e
    ignora ``priority``; dos solapadas -> None aunque difieran en prioridad.
    Ver el docstring del módulo. La franja z solo filtra si ``z`` es finita.
    """
    if policy not in POLICIES:
        raise ValueError(f"policy debe ser una de {POLICIES}, recibido {policy!r}")
    hits = _candidates(plan, x, y, z)
    if policy == "unique":
        # Modo estricto del escáner/eldercare: ni mira priority.
        return hits[0]["id"] if len(hits) == 1 else None
    best, best_pri = [], None
    for zn in hits:
        pri = zn.get("priority", 0)
        if best_pri is None or pri > best_pri:
            best, best_pri = [zn["id"]], pri
        elif pri == best_pri:
            best.append(zn["id"])
    return best[0] if len(best) == 1 else None
