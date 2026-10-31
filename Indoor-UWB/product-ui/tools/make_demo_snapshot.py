#!/usr/bin/env python3
"""Genera ui/demo_snapshot.json: snapshot de DEMOSTRACIÓN [SIMULADO].

Escenario sintético (NO es la casa de Nico, ni anclas medidas, ni personas):
- tag 1: quieto en el salón 130 s -> eldercare AVISO [SIMULADO, umbrales del
  demo rebajados a propósito; los de producto son SUPUESTOS por calibrar].
- tag 2: un fix en la cocina en t=0 y silencio después -> SIN_DATOS en la
  UI (vacío de datos, distinto de quietud).
El plano y los mensajes pasan de verdad por Bridge + SimBroker + ElderMonitor;
solo el escenario es inventado.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT / "mqtt", ROOT / "eldercare", HERE.parent / "ha"):
    sys.path.insert(0, str(p))

from bridge import Bridge            # noqa: E402
from sim_broker import SimBroker     # noqa: E402
from rules import ElderMonitor       # noqa: E402
from snapshot import build_snapshot  # noqa: E402

PLAN = {"version": 1, "units": "m", "label": "SUPUESTO DEMO, no casa real",
        "zones": [
            {"id": "salon", "name": "Salón", "kind": "room",
             "polygon": [[0, 0], [5, 0], [5, 4], [0, 4]]},
            {"id": "cocina", "name": "Cocina", "kind": "room",
             "polygon": [[5, 0], [8, 0], [8, 4], [5, 4]]}]}
NOW = 130.0


def fw_msg(x, y, z=None, seq=0, fix=True):
    return json.dumps({"position": {"x": x, "y": y, "z": z},
                       "fix_valid": fix, "seq": seq})


def main():
    clock = [0.0]
    broker = SimBroker()
    bridge = Bridge(PLAN, clock=lambda: clock[0])
    bridge.attach(broker.connect("demo"))
    elders = {1: ElderMonitor(PLAN, rules={"salon": {"watch_s": 30, "alert_s": 90}}, utc_offset_min=600),
              2: ElderMonitor(PLAN, utc_offset_min=600, no_data_s=60)}
    elder_state = {}
    last_seen = {}

    # tag 2: un fix en la cocina en t=0 y silencio
    clock[0] = 0.0
    bridge.handle_message("uwb/tag/2/status", fw_msg(6.0, 2.0, seq=0))
    elder_state[2] = elders[2].step(0.0, 6.0, 2.0, fix_valid=True, age_ms=20)
    last_seen[2] = 0.0
    # tag 1: quieto (10:02 UTC+10 ficticio: franja de dia) en el salón de t=0 a t=130 (muestra cada 10 s)
    for i in range(14):
        t = i * 10.0
        clock[0] = t
        bridge.handle_message("uwb/tag/1/status", fw_msg(2.0, 2.0, seq=i))
        elder_state[1] = elders[1].step(t, 2.0, 2.0, fix_valid=True, age_ms=20)
        last_seen[1] = t
    # tag 2 sigue sin enviar: evaluacion final sin fix -> NO_DATOS (dispositivo, no persona)
    elder_state[2] = elders[2].step(NOW, fix_valid=False, age_ms=0)

    snap = build_snapshot(
        evidence="SIMULADO",
        generated_at_s=NOW,
        bridge_availability="online",
        tags=[{"id": 1, "zone": bridge.tag_zone.get("1"), "x": 2.0, "y": 2.0, "z": None,
               "fix_valid": True, "age_s": NOW - last_seen[1]},
              {"id": 2, "zone": bridge.tag_zone.get("2"), "x": 6.0, "y": 2.0, "z": None,
               "fix_valid": True, "age_s": NOW - last_seen[2]}],
        zones=[{"id": z["id"], "name": z.get("name"),
                "occupied": bool(bridge.zone_members[z["id"]]),
                "count": len(bridge.zone_members[z["id"]])} for z in PLAN["zones"]],
        eldercare=[dict(elder_state[1], tag=1), dict(elder_state[2], tag=2)],
        notes=["Demo sintética: no es la casa de Nico ni anclas medidas.",
               "Umbrales de salud de tag y de eldercare: SUPUESTOS por calibrar.",
               "Sin notificaciones externas: este snapshot solo alimenta la UI."])
    out = HERE.parent / "ui" / "demo_snapshot.json"
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n")
    print(f"escrito {out} [SIMULADO]")


if __name__ == "__main__":
    main()
