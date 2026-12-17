#!/usr/bin/env python3
"""Replay de PRESUPUESTO, no benchmark de hardware. Ver README.md.

Un tag emite status en TaskUWB y Comms solo retiene el mas nuevo en espera.
La pista IMU es una reserva periodica hipotetica que interrumpe Comms, nunca
la radio. Se pasan ventanas sinteticas al contrato Python real, no se muestrea
ningun sensor. Nada de red, dispositivos ni cambios de firmware.
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "modules"))
from imu.fusion_imu_uwb import FusionIMUUWB  # noqa: E402

US = 1_000_000


class Packet(NamedTuple):
    at: int
    seq: int
    n: int
    valid: bool
    held: bool
    age_ms: int
    xyz: tuple


def read_traces(path, start, stop):
    """Una secuencia y una cola independientes por tag, antes de Comms."""
    traces = {}
    with path.open(newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), 2):
            t = int(row["t_us"]) - start
            if not 0 <= t < stop:
                continue
            tag = int(row.get("tag_id", 1))
            if not -2**31 <= tag < 2**31:
                raise ValueError(f"{path}:{i}: tag_id fuera de rango")
            packets = traces.setdefault(tag, [])
            p = Packet(t, int(row["seq"]), int(row["n_resp"]),
                       bool(int(row["fix_valid"])), bool(int(row["z_clamped"])),
                       int(row["fix_age_ms"]), tuple(float(row[k]) for k in "xyz"))
            mask = int(row["resp_mask"])
            if (not 0 <= mask < 64 or bin(mask).count('1') != p.n
                    or not 0 <= p.seq < 2**32 or
                    row["fix_valid"] not in ("0", "1") or row["z_clamped"] not in ("0", "1")
                    or p.age_ms < 0 or not all(math.isfinite(x) for x in p.xyz)):
                raise ValueError(f"{path}:{i}: paquete incorrecto")
            if packets and (p.at <= packets[-1].at or
                            (p.seq - packets[-1].seq) % 2**32 != 1):
                raise ValueError(f"{path}:{i}: tiempo no creciente o salto de secuencia")
            packets.append(p)
    if not traces:
        raise ValueError("ventana vacia")
    return traces


def ideal(slots, stop):
    """Control ideal: 6 respuestas y 1 posicion valida por barrido SIN radio."""
    return [Packet(t, i, 6, True, False, 0, (1., 1., 1.))
            for i, t in enumerate(range(0, stop, slots * 33_000), 1)]


def consume(packets, stop, hz, sample_us, service_us):
    """Reloj virtual en us. El dato en servicio no se puede sobrescribir."""
    if service_us <= 0 or hz < 0 or sample_us < 0 or (hz and US % hz):
        raise ValueError("costes no negativos, servicio positivo y Hz divisor de 10^6")
    period = US // hz if hz else US
    cost = sample_us if hz else 0
    budget = period - cost
    if budget <= 0:
        raise ValueError("sin tiempo para Comms: coste IMU >= periodo")
    out = []
    i = free = overwritten = 0
    while i < len(packets):
        # Primer instante sin reserva IMU tras la llegada o entrega previa.
        k, phase = divmod(max(free, packets[i].at), period)
        start = k * period + max(phase, cost)
        if start >= stop:
            overwritten += len(packets) - i - 1
            break
        # Ante empate, la nueva escritura precede a la lectura.
        while i + 1 < len(packets) and packets[i + 1].at <= start:
            i += 1
            overwritten += 1
        # Calcular fin de servicio sin cobrar la siguiente reserva si se
        # termina exactamente en el borde del periodo.
        elapsed = max(phase - cost, 0)
        extra, last = divmod(elapsed + service_us - 1, budget)
        free = (k + extra) * period + cost + last + 1
        if free <= stop:
            out.append((packets[i], free))
        i += 1
    return out, overwritten


def aggregate(seq, hz, tag):
    # La ventana solo representa el contrato, no adquisicion de muestras.
    return dict(type="imu_features", v=1, tag_id=tag, seq=seq, boot_id=1,
                utc_s=0, utc_ms=0, fs_hz=hz, window_ms=1000, samples=hz,
                dropped=0, units={"acc": "m/s2", "gyro": "rad/s"},
                acc=dict(mean_m=9.81, sd_m=0.1, min_m=9.5, max_m=10.1),
                still=True, free_fall_ms=0, impact_m_s2=None, temp_c=None)


def percentile(values, percentile):
    if not values:
        return None
    return sorted(values)[math.ceil(percentile * len(values)) - 1] / 1000


def trial(packets, stop, hz, sample_us, service_us, tag=1):
    delivered, overwritten = consume(packets, stop, hz, sample_us, service_us)
    reference = FusionIMUUWB()
    active = FusionIMUUWB(enable_imu=bool(hz))
    windows = valid = full = both = 0
    times = []
    for p, t in delivered:
        while hz and windows < t // US:
            windows += 1
            ok, reason = active.monitor.ingest_payload(aggregate(windows, hz, tag), windows)
            if not ok:
                raise RuntimeError(reason)
        # Conservador: cargar el retardo de entrega a la edad de la posicion.
        age = p.age_ms + (t - p.at + 999) // 1000
        status = dict(fix_valid=p.valid, fix_age_ms=age, z_clamped=p.held,
                      position=dict(zip("xyz", p.xyz)))
        a = active.update_uwb(status, t / US)
        b = reference.update_uwb(status, t / US)
        if a["baseline"] != b["baseline"] or a["imu"]["fall"] != "NOT_INFERRED":
            raise RuntimeError("se altero el baseline con la misma entrada")
        # Limite de product/config.sim.json, mas estricto que la fusion sola.
        fresh = p.valid and not p.held and age <= 500
        valid += fresh
        full += p.n == 6
        both += fresh and p.n == 6
        if fresh:
            times.append(t)
    gaps = [y - x for x, y in zip(times, times[1:])]
    delays = [t - p.at for p, t in delivered]
    n = len(delivered)
    return dict(hz=hz, load_pct=100 * hz * sample_us / US,
                source=len(packets), delivered=n, overwritten=overwritten,
                pending=len(packets) - n - overwritten,
                six=full, fresh=valid, six_fresh=both,
                fresh_hz=round(valid * US / stop, 4), windows_at_last_status=windows,
                modeled_samples_at_last_status=windows * hz,
                p95_gap_ms=percentile(gaps, 0.95), p99_gap_ms=percentile(gaps, 0.99),
                p95_delivery_ms=percentile(delays, 0.95), p99_delivery_ms=percentile(delays, 0.99),
                max_silence_ms=max(y - x for x, y in zip([0] + times, times + [stop])) / 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--csv", type=Path)
    source.add_argument("--ideal-slots", type=int, choices=(1, 2))
    parser.add_argument("--start-us", type=int, default=6_600_000,
                        help="inicio de ventana CSV, no se aplica al control ideal")
    parser.add_argument("--seconds", type=int, default=66)
    parser.add_argument("--hz", nargs="+", type=int, default=[50, 100, 200, 400, 800])
    parser.add_argument("--sample-us", type=int, default=500)
    parser.add_argument("--service-us", nargs="+", type=int,
                        default=[1000, 25000, 32000, 50000, 65000])
    args = parser.parse_args()
    if args.seconds <= 0 or args.start_us < 0 or any(h <= 0 for h in args.hz):
        parser.error("duracion y Hz positivos, inicio no negativo")
    stop = args.seconds * US
    try:
        traces = (read_traces(args.csv, args.start_us, stop) if args.csv
                  else {1: ideal(args.ideal_slots, stop)})
        for tag, packets in sorted(traces.items()):
            for service in args.service_us:
                a = trial(packets, stop, 0, args.sample_us, service, tag)
                b = [trial(packets, stop, h, args.sample_us, service, tag) for h in args.hz]
                a2 = trial(packets, stop, 0, args.sample_us, service, tag)
                if a != a2:
                    raise RuntimeError("control de reversion distinto")
                print(json.dumps(dict(model="simulated_only", slots_ideal=args.ideal_slots,
                                      csv=args.csv.name if args.csv else None,
                                      tag_id=tag, tags_observed=len(traces),
                                      start_us=args.start_us if args.csv else 0,
                                      seconds=args.seconds, sample_us=args.sample_us,
                                      service_us=service, off=a, on=b, off_repeat=a2),
                                 allow_nan=False))
    except (ValueError, KeyError, OSError, TypeError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
