"""Snapshot de operación: contrato JSON entre el backend y la UI móvil-first.

La UI (ui/index.html) NO habla MQTT: consume este snapshot, que hoy genera
tools/make_demo_snapshot.py [SIMULADO] y que el carril del servicio vivo
servirá con datos reales cuando exista (brecha 2). Un snapshot declara su
procedencia (evidence) y la UI la muestra SIEMPRE (regla dura del producto:
el marcador de simulación nunca se oculta).

Semántica de salud de tag (umbrales por defecto SUPUESTOS, a calibrar con
el protocolo de captura de la brecha 4):
- FRESCO:    el último estado del tag tiene age_s <= fresh_s
- VIEJO:     fresh_s < age_s <= stale_s
- SIN_DATOS: age_s > stale_s o el tag nunca ha enviado (age_s None)
SIN_DATOS es un problema de datos/dispositivo, NUNCA evidencia sobre la
persona: vacío de datos no es quietud (regla heredada de eldercare).
Por eso la ocupación de zona expira con la frescura del tag: un tag ciego
no confirma ocupación (occupied=None = UNKNOWN) y el resumen de la UI
solo cuenta zonas con ocupación confirmada.
"""
import json
import math

SCHEMA = "lazarillo/operator-snapshot/1"
EVIDENCE = ("SIMULADO", "MEDIDO", "MIXTO")
HEALTH = ("FRESCO", "VIEJO", "SIN_DATOS")
FRESH_S, STALE_S = 2.0, 10.0  # [SUPUESTO] a calibrar; ver docstring


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def health_of(age_s, fresh_s=FRESH_S, stale_s=STALE_S):
    if age_s is None:
        return "SIN_DATOS"
    if not _finite(age_s) or age_s < 0:
        raise ValueError("age_s finito >= 0 o None requerido")
    if age_s <= fresh_s:
        return "FRESCO"
    if age_s <= stale_s:
        return "VIEJO"
    return "SIN_DATOS"


def build_snapshot(*, evidence, generated_at_s, bridge_availability,
                   tags=(), zones=(), eldercare=(), notes=(),
                   fresh_s=FRESH_S, stale_s=STALE_S):
    """Monta y valida un snapshot. Lanza ValueError ante cualquier dato malo:
    la UI nunca recibe un snapshot a medias ni con procedencia ambigua."""
    if evidence not in EVIDENCE:
        raise ValueError(f"evidence debe ser una de {EVIDENCE}")
    if not _finite(generated_at_s) or generated_at_s < 0:
        raise ValueError("generated_at_s finito >= 0 requerido")
    if bridge_availability not in ("online", "offline", "unknown"):
        raise ValueError("bridge_availability: online|offline|unknown")
    if not _finite(fresh_s) or not _finite(stale_s) or fresh_s < 0 or stale_s < fresh_s:
        raise ValueError("ordered finite health thresholds required")
    out_tags = []
    seen = set()
    for t in tags:
        tid = t.get("id")
        if not isinstance(tid, int) or isinstance(tid, bool) or tid in seen:
            raise ValueError(f"tag id entero único requerido: {tid!r}")
        seen.add(tid)
        for k in ("x", "y", "z"):
            v = t.get(k)
            if v is not None and not _finite(v):
                raise ValueError(f"tag {tid}: {k} finito o null requerido")
        age = t.get("age_s")
        out_tags.append({
            "id": tid,
            "zone": t.get("zone") if isinstance(t.get("zone"), str) else "UNKNOWN",
            "x": t.get("x"), "y": t.get("y"), "z": t.get("z"),
            "fix_valid": t.get("fix_valid") is True,
            "age_s": age,
            "health": health_of(age, fresh_s, stale_s),
        })
    # La ocupación se DERIVA de los tags y su frescura, nunca se confía en
    # un occupied/count del llamador: un tag ciego (SIN_DATOS) no confirma
    # ocupación. occupied: True (confirmada), False (sin tags), None
    # (UNKNOWN: la última ocupación conocida quedó stale; no hay dato
    # fresco que la confirme ni la desmienta).
    out_zones = []
    seen_z = set()
    for z in zones:
        if not isinstance(z.get("id"), str) or not z["id"] or z["id"] in seen_z:
            raise ValueError(f"zona: id único requerido: {z.get('id')!r}")
        seen_z.add(z["id"])
        fresh = sum(1 for t in out_tags if t["zone"] == z["id"] and t["health"] != "SIN_DATOS" and t["fix_valid"])
        stale = sum(1 for t in out_tags if t["zone"] == z["id"] and (t["health"] == "SIN_DATOS" or not t["fix_valid"]))
        occupied = True if fresh > 0 else (None if stale > 0 else False)
        out_zones.append({
            "id": z["id"],
            "name": z.get("name") if isinstance(z.get("name"), str) else z["id"],
            "occupied": occupied,
            "count": fresh,
            "stale_count": stale,
        })
    out_elder = []
    for e in eldercare:
        if not isinstance(e.get("tag"), int) or not isinstance(e.get("state"), str):
            raise ValueError("eldercare: tag (int) y state (str) requeridos")
        out_elder.append(dict(e))
    snap = {
        "schema": SCHEMA,
        "evidence": evidence,
        "generated_at_s": generated_at_s,
        "bridge": {"availability": bridge_availability},
        "health_thresholds_s": {"fresh": fresh_s, "stale": stale_s,
                                "label": "SUPUESTO: a calibrar con captura real"},
        "tags": out_tags,
        "zones": out_zones,
        "eldercare": out_elder,
        "notes": list(notes),
    }
    json.dumps(snap, allow_nan=False)  # serializable estricto
    return snap


def validate_snapshot(snap):
    """Valida un snapshot ya montado (p. ej. el fixture de la UI)."""
    if not isinstance(snap, dict) or snap.get("schema") != SCHEMA:
        raise ValueError(f"schema debe ser {SCHEMA!r}")
    rebuild = build_snapshot(
        evidence=snap.get("evidence"),
        generated_at_s=snap.get("generated_at_s"),
        bridge_availability=(snap.get("bridge") or {}).get("availability"),
        tags=[{k: t.get(k) for k in ("id", "zone", "x", "y", "z", "fix_valid", "age_s")}
              for t in snap.get("tags", [])],
        zones=snap.get("zones", []),
        eldercare=snap.get("eldercare", []),
        notes=snap.get("notes", []),
        fresh_s=(snap.get("health_thresholds_s") or {}).get("fresh", FRESH_S),
        stale_s=(snap.get("health_thresholds_s") or {}).get("stale", STALE_S),
    )
    # La ocupación guardada debe coincidir con la derivada de los tags:
    # un snapshot que afirma ocupación con tags ciegos se rechaza.
    der = {z["id"]: z for z in rebuild["zones"]}
    for z in snap.get("zones", []):
        d = der.get(z.get("id"))
        if d is None:
            continue
        for k in ("occupied", "count", "stale_count"):
            if z.get(k) != d[k]:
                raise ValueError(f"zona {z['id']}: {k} declarado {z.get(k)!r} != derivado {d[k]!r}")
    return rebuild
