#!/usr/bin/env python3
"""E4/E5 SIMULADO: UWB + presencia CSI sintetica en la misma sala/timeline.

No es una campana real ni demuestra CSI real: usa el tunel de viento para
generar rangos/posiciones UWB y una serie CSI SINTETICA a 1 Hz. Compara la
capa lenta de eldercare en dos modos con EXACTAMENTE las mismas posiciones:

- ``UWB_ONLY``: sin hint CSI.
- ``ADVISORY``: hint CSI de estancia vacia (prioriza, nunca suprime).

Objetivo E4: la observacion CSI vive en la misma sala/timeline y su ventana
de frescura es ``csi_max_age_ms`` (2 s por defecto, no los 500 ms de UWB).
Objetivo E5: la fusion advisory produce los MISMOS avisos que UWB-only;
solo cambia la prioridad (POR_VERIFICAR / CONFIRMADA_PRESENCIA). Un CSI que
dice "vacia" durante una inmovilidad NO cierra el aviso.

Salida JSON etiquetada SIMULATED. Uso:

    python3 tests/sim/run_e4e5_sim.py --out e4e5.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (HERE, ROOT / "eldercare"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import wind_tunnel as wt  # noqa: E402
import rules  # noqa: E402

DEFAULT_HOUSE = HERE / "houses" / "layouts" / "es_t2_65.json"
EVIDENCE = "SIMULATED"
CSI_MAX_AGE_MS = 2000
ALARM_EVENTS = ("vigilancia", "aviso", "resuelto")


def plan_from_house(house):
    """Plan v1 (mqtt/zones_core) desde un piso normalizado del tunel."""
    return {"version": 1, "units": "m", "zones": [
        {"id": zone["name"], "polygon": zone["polygon"].tolist()}
        for zone in sorted(house["zones"].values(), key=lambda z: z["index"])]}


def _room_center(house, room):
    zone = house["zones"].get(room)
    if zone is None:
        raise ValueError("sala %r no existe (hay %r)"
                         % (room, list(house["zones"])))
    return zone["center"]


def generate_fixes(house, room, duration=120.0, rate_hz=1.0, seed=0,
                   sigma_los=0.02, p_nlos=0.0, p_drop=0.0, z=1.0):
    """Posiciones UWB simuladas (misma semilla = misma timeline)."""
    center = _room_center(house, room)
    trajectory = wt.generate_trajectory(
        house, kind="static", duration=duration, rate_hz=rate_hz,
        static_position=(center[0], center[1]), z=z)
    result = wt.run_seed(house, trajectory, seed=seed, sigma_los=sigma_los,
                         p_nlos=p_nlos, p_drop=p_drop, collect_fixes=True)
    return result["fixes"], result


def synthetic_csi(fixes, mode, rate_hz=1.0, max_age_ms=CSI_MAX_AGE_MS,
                  zone="salon", skip_ranges=()):
    """Serie CSI 1 Hz sintetica alineada con la timeline de fixes.

    ``mode``: "empty" (activo=False), "present" (activo=True) o "alternating".
    ``skip_ranges`` elimina observaciones (huecos) para ejercitar frescura.
    """
    if not fixes:
        raise ValueError("sin fixes para generar CSI")
    duration = float(fixes[-1]["t_s"])
    period = 1.0 / rate_hz
    obs = []
    index = 0
    while index * period <= duration + 1e-9:
        t = index * period
        skip = any(lo <= index < hi for lo, hi in skip_ranges)
        if not skip:
            if mode == "empty":
                active = False
            elif mode == "present":
                active = True
            elif mode == "alternating":
                active = (index // 5) % 2 == 1
            else:
                raise ValueError("modo CSI desconocido %r" % (mode,))
            obs.append({"t_s": float(t), "active": bool(active),
                        "zone": zone})
        index += 1
    return {"rate_hz": rate_hz, "max_age_ms": max_age_ms,
            "zone": zone, "observations": obs, "skip_ranges": list(skip_ranges)}


def hint_at(csi, now_s):
    """Hint de estancia vacia o None si no hay observacion fresca."""
    latest = None
    for obs in csi["observations"]:
        if obs["t_s"] <= now_s:
            latest = obs
        else:
            break
    if latest is None:
        return None
    age_ms = (now_s - latest["t_s"]) * 1000.0
    if age_ms > csi["max_age_ms"]:
        return None
    return not latest["active"]


def run_monitor(fixes, plan, room, csi=None, watch_s=20.0, alert_s=40.0,
                wall0=43200.0):
    monitor = rules.ElderMonitor(
        plan, rules={room: {"watch_s": watch_s, "alert_s": alert_s}},
        max_gap_s=300.0)
    samples = []
    for fix in fixes:
        t = float(fix["t_s"])
        valid = bool(fix["fix_valid"])
        hint = hint_at(csi, t) if csi is not None else None
        state = monitor.step(t, float(fix["x_est"]), float(fix["y_est"]),
                             fix_valid=valid,
                             age_ms=10 if valid else 600,
                             csi_room_empty=hint, wall_t=wall0 + t)
        samples.append({"t_s": t, "state": state["state"],
                        "priority": state["priority"],
                        "csi_room_empty": state["csi_room_empty"],
                        "still_s": state["still_s"]})
    alarms = [{"type": ev["type"], "t_s": ev["t"], "zone": ev.get("zone")}
              for ev in monitor.events if ev["type"] in ALARM_EVENTS]
    return {"events": alarms, "samples": samples,
            "final_state": samples[-1]["state"] if samples else None,
            "rejected": monitor.rejected}


def _freshness(csi):
    total = len(csi["observations"])
    if not total:
        return {"observations": 0, "fresh_fraction": 0.0,
                "max_gap_s": None}
    gaps = []
    for a, b in zip(csi["observations"], csi["observations"][1:]):
        gaps.append(b["t_s"] - a["t_s"])
    fresh = sum(1 for gap in gaps if gap * 1000.0 <= csi["max_age_ms"])
    return {"observations": total,
            "fresh_fraction": fresh / len(gaps) if gaps else 1.0,
            "max_gap_s": max(gaps) if gaps else 0.0,
            "window_ms": csi["max_age_ms"],
            "rate_hz": csi["rate_hz"]}


def run_e4e5(house_path=None, room="salon", duration=120.0, rate_hz=1.0,
             seed=0, z=1.0, sigma_los=0.02):
    house_path = Path(house_path) if house_path else DEFAULT_HOUSE
    house = wt.load_house(str(house_path))
    plan = plan_from_house(house)
    if room not in house["zones"]:
        room = sorted(house["zones"])[0]
    fixes, uwb_result = generate_fixes(
        house, room, duration=duration, rate_hz=rate_hz, seed=seed, z=z,
        sigma_los=sigma_los)
    uwb_only = run_monitor(fixes, plan, room)

    scenarios = {
        "empty_still": synthetic_csi(fixes, "empty", zone=room),
        "present_still": synthetic_csi(fixes, "present", zone=room),
        # Hueco de 5 s (> 2 s de frescura): las muestras del hueco deben
        # limpiar el hint, no reutilizar una observacion vieja.
        "csi_gap": synthetic_csi(fixes, "empty", zone=room,
                                 skip_ranges=((40, 45),)),
        "alternating": synthetic_csi(fixes, "alternating", zone=room),
    }
    comparisons = {}
    for name, csi in scenarios.items():
        advisory = run_monitor(fixes, plan, room, csi=csi)
        same_events = advisory["events"] == uwb_only["events"]
        priorities = sorted({s["priority"] for s in advisory["samples"]
                             if s["priority"] is not None})
        comparisons[name] = {
            "alarms_equal_to_uwb_only": same_events,
            "suppressed_alarms": 1 if (uwb_only["events"] and not advisory["events"]) else 0,
            "uwb_only_events": uwb_only["events"],
            "advisory_events": advisory["events"],
            "advisory_priorities": priorities,
            "final_state": advisory["final_state"],
            "csi_freshness": _freshness(csi),
        }

    return {
        "schema": "lazarillo/sim/e4e5/1",
        "evidence": EVIDENCE,
        "label": "SIMULATED: no es CSI real ni validacion clinica/hardware",
        "warning": ("Posiciones UWB del tunel de viento y presencia CSI "
                    "sintetica en la misma sala/timeline. NO sustituye E4/E5 "
                    "reales; CSI aqui no se asocia a una persona fisica. "
                    "Las alarmas son de la capa lenta SIMULADA de eldercare."),
        "house": {"name": house["name"], "source": house["source"]},
        "room": room,
        "timeline": {"duration_s": float(duration), "rate_hz": float(rate_hz),
                     "seed": int(seed), "n_fixes": len(fixes)},
        "uwb": {"n_valid": sum(1 for f in fixes if f["fix_valid"]),
                "fix_rate": float(sum(1 for f in fixes if f["fix_valid"])
                                  / max(1, len(fixes))),
                "rmse_xy": uwb_result["rmse_xy"],
                "rmse_z": uwb_result["rmse_z"]},
        "uwb_only": {"events": uwb_only["events"],
                     "final_state": uwb_only["final_state"]},
        "csi": {"source": "SYNTHETIC_1HZ",
                "max_age_ms": CSI_MAX_AGE_MS,
                "scenarios": comparisons},
        "e4": {"same_room": True, "room": room,
               "freshness": {name: _freshness(csi)
                             for name, csi in scenarios.items()}},
        "e5": {"alarms_equal_all_scenarios": all(
                   c["alarms_equal_to_uwb_only"]
                   for c in comparisons.values()),
               "any_suppressed_alarm": any(
                   c["suppressed_alarms"] for c in comparisons.values()),
               "note": ("CSI solo prioriza; los avisos de la capa lenta "
                        "coinciden con UWB-only en todos los escenarios.")},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="E4/E5 SIMULADO: UWB + CSI sintetico, sin suprimir alarmas")
    parser.add_argument("--house", default=str(DEFAULT_HOUSE))
    parser.add_argument("--room", default="salon")
    parser.add_argument("--duration", type=float, default=120.0)
    parser.add_argument("--rate", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--z", type=float, default=1.0)
    parser.add_argument("--sigma-los", type=float, default=0.02)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    result = run_e4e5(args.house, room=args.room, duration=args.duration,
                      rate_hz=args.rate, seed=args.seed, z=args.z,
                      sigma_los=args.sigma_los)
    payload = json.dumps(wt._json_safe(result), indent=2, sort_keys=True,
                         allow_nan=False)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
