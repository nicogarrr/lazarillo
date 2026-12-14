#!/usr/bin/env python3
"""Replay a synthetic two-room walk. NOT radio/IMU, ESP32 timing or field data."""
import argparse
from itertools import combinations, permutations
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

SIM = Path(__file__).resolve().parents[2] / "sim"
sys.path.insert(0, str(SIM))
import wind_tunnel as wt  # noqa: E402

HOUSE = wt.load_house(SIM / "houses/layouts/es_t2_65.json")
ANCHORS = np.asarray(HOUSE["anchors"], dtype=float)
MS = 66
# IDs 1,2,4,6 vs 2,3,4,5. Both quartets span 3D. A2, A4 bridge.
LEFT, RIGHT = 0b101011, 0b011110
BRIDGE = LEFT & RIGHT
ALL = LEFT | RIGHT
BANDS = {"control": None, "overlap": 32, "short_overlap": 8, "hard": 0,
         "gap": -8, "blackout": -8, "lost": -1000}


def trial(case, phase, reverse):
    # Sweep-wise ground truth at 1 m/s through doors d1 and d2. Wait before
    # walking varies the phase of the backoff. No metric uses waiting samples.
    cross = 110 + phase
    index = np.arange(cross + 70) - cross
    s = np.clip(index * MS / 1000, -4.5, 4.5)
    x = 5. + np.clip(s, -2.5, 2.5)
    y = 3.8 - np.maximum(0., np.abs(s) - 2.5)
    xyz = np.column_stack((10. - x if reverse else x, y, np.full(len(x), 1.2)))
    a, b = (RIGHT, LEFT) if reverse else (LEFT, RIGHT)
    width = BANDS[case]
    if width is None:
        mask = np.full(len(index), ALL)
    elif width >= 0:
        mask = np.where(index < -width, a, np.where(index < 0, ALL, b))
    else:
        during = 0 if case == "blackout" else BRIDGE
        mask = np.where(index < 0, a, np.where(index < -width, during, b))
    visible = ((mask[:, None] >> np.arange(6)) & 1).astype(bool)
    return index, xyz, visible


def run_tag(exe, xyz, visible):
    distances = np.linalg.norm(xyz[:, None, :] - ANCHORS[None, :, :], axis=2)
    data = np.concatenate((ANCHORS.flatten(), np.where(visible, distances, 0).flatten()))
    result = subprocess.run([exe], input=" ".join(map(str, data)), text=True,
                            capture_output=True, check=True, timeout=10)
    rows = np.array([line.split()[1:] for line in result.stdout.splitlines()
                     if line.startswith("sample ")], dtype=float)
    if rows.shape != (len(xyz), 9) or not np.isfinite(rows).all():
        raise ValueError("missing or non-finite packet")
    if not np.array_equal(rows[:, 0] // MS, np.arange(len(xyz))):
        raise ValueError("missing or duplicate TDMA cycle")
    heard = ((rows[:, 1, None].astype(int) >> np.arange(6)) & 1).astype(bool)
    good = (rows[:, 3] == 1) & (rows[:, 4] == 0)  # retained z is NOT fresh
    if np.any(heard & ~visible) or np.any(good & (heard.sum(axis=1) < 4)):
        raise ValueError("invisible anchor or stale fix counted")
    attempted = ((rows[:, 2, None].astype(int) >> np.arange(6)) & 1).astype(bool)
    early = ((rows[:, 8, None].astype(int) >> np.arange(6)) & 1).astype(bool)
    ordinary_hits = (heard & ~early).sum(axis=1)
    if np.any(early.any(axis=1) & ((ordinary_hits < 1) | (ordinary_hits > 3))):
        raise ValueError("early poll outside partial-contact state")
    if np.any(heard != (attempted & visible)) or np.any(rows[:, 0] % MS >= 33):
        raise ValueError("unexpected reply or mock slot overrun")
    return good, rows[:, 5:8], attempted, early, rows[:, 0] % MS


def run_tunnel(xyz, visible):
    # Solver-only upper control (no backoff, no packet quantization).
    it = iter(visible)

    def mask_solver(anchors, measured, valid, prior, bounds, ceiling_m, rssi):
        return wt.solve_position(anchors, measured, np.asarray(valid) & next(it),
                                 prior, bounds=bounds, ceiling_m=ceiling_m)

    t = np.arange(len(xyz)) * MS / 1000
    traj = wt.Trajectory("walk", 1000 / MS, t, xyz)
    result = wt.run_seed(HOUSE, traj, sigma_los=0, solver=mask_solver, collect_fixes=True)
    return np.array([row["fix_valid"] for row in result["fixes"]])


def summarize(exe, case, phases):
    latencies, stable, xy, z = [], [], [], []
    extra = 0
    probes = fixes = total = traversals = tunnel_fixes = tunnel_total = 0
    for reverse in (False, True):
        for phase in range(phases):
            index, xyz, visible = trial(case, phase, reverse)
            good, pos, polls, early, elapsed = run_tag(exe, xyz, visible)
            window = (index >= -68) & (index <= 68)  # ~9.04 s, no warmup
            valid = good & window
            if phase == 0:
                reference = run_tunnel(xyz, visible)
                tunnel_fixes += int(reference[window].sum())
                tunnel_total += int(window.sum())
            delta = pos - xyz
            horizontal = np.linalg.norm(delta[:, :2], axis=1)
            vertical = np.abs(delta[:, 2])
            xy.extend(horizontal[valid])
            z.extend(vertical[valid])
            extra += int(early[window].sum())
            probes += int(polls[window].sum())
            total += int(window.sum())
            fixes += int(valid.sum())
            traversals += 1
            first = np.flatnonzero(valid & (index >= 0))
            if first.size:
                k = first[0]
                latencies.append(int(index[k] * MS + elapsed[k]))
            # Arrival of a third consecutive usable fix, not merely a one-off.
            usable = valid & (index >= 0) & (horizontal <= .50) & (vertical <= .30)
            ok = np.flatnonzero(usable[:-2] & usable[1:-1] & usable[2:])
            if ok.size:
                k = ok[0] + 2
                stable.append(int(index[k] * MS + elapsed[k]))
    return {"case": case, "walks": traversals, "fixes": fixes, "cycles": total,
            "fresh_3d_pct": round(100 * fixes / total, 2),
            "ls_control_pct": round(100 * tunnel_fixes / tunnel_total, 2),
            "not_recovered": traversals - len(latencies),
            "polls_per_cycle": round(probes / total, 3),
            "early_per_walk": round(extra / traversals, 2),
            "not_stable": traversals - len(stable),
            "stable_p95_ms": int(np.percentile(stable, 95, method="higher")) if stable else None,
            "first_fresh_ms_p50_p95_max":
                [int(np.percentile(latencies, p, method="higher")) for p in (50, 95, 100)] if latencies else None,
            "p95_xy_m": round(float(np.percentile(xy, 95)), 4) if xy else None,
            "p95_z_m": round(float(np.percentile(z, 95)), 4) if z else None}


def long_loss(base, variant):
    # After an old fix degraded to 2 or 0 reachable links, failed early probes
    # must leave all ordinary retries untouched. Check 66 s, not just the gap.
    xyz = np.repeat([[5.0, 3.8, 1.2]], 1120, axis=0)
    for remaining in (BRIDGE, 0):
        mask = np.where(np.arange(len(xyz)) < 120, LEFT, remaining)
        visible = ((mask[:, None] >> np.arange(6)) & 1).astype(bool)
        _, _, ordinary, off, _ = run_tag(base, xyz, visible)
        good, _, attempts, extra, _ = run_tag(variant, xyz, visible)
        if off.any() or good[120:].any() or extra[152:].any():
            raise ValueError("unbounded probes or false recovery")
        if not np.array_equal(ordinary, attempts & ~extra):
            raise ValueError("regular retry displaced")
        if bool(extra.any()) != bool(remaining):
            raise ValueError("expected early probes only with partial visibility")
        print(json.dumps({"case": f"loss66s_mask{remaining}",
                          "baseline_polls": int(ordinary[120:].sum()),
                          "extra_polls": int(extra.sum())}))


def quartets(base, variant):
    """Cover every ordered change of four IDs, even when geometry cannot fix."""
    rank_ok = {}
    for ids in combinations(range(6), 4):
        points = ANCHORS[list(ids)]
        mask = sum(1 << i for i in ids)
        rank_ok[mask] = bool(np.linalg.matrix_rank(points[1:] - points[0]) == 3)
    print(json.dumps({"coplanar_ids": [[i + 1 for i in range(6) if mask & (1 << i)]
                                       for mask, ok in rank_ok.items() if not ok]}))

    rows = {}
    # Reuse the same path for each pair. The reverse ID transition is tested
    # separately; this sweep measures only the 69 cycles AFTER the change.
    for phase in range(0, 32, 4):
        index, xyz, _ = trial("hard", phase, False)
        after = (index >= 0) & (index <= 68)
        for old, new in permutations(rank_ok, 2):
            masks = np.where(index < 0, old, new)
            visible = ((masks[:, None] >> np.arange(6)) & 1).astype(bool)
            pair = []
            for exe in (base, variant):
                good, _, polls, early, elapsed = run_tag(exe, xyz, visible)
                valid = good & after
                if bool(good[index == -1].item()) != rank_ok[old] or valid.any() != rank_ok[new]:
                    raise ValueError(f"{old}->{new}: fix disagrees with geometry")
                if early.any() and (exe == base or not rank_ok[old]):
                    raise ValueError(f"{old}->{new}: unexpected early poll")
                hits = np.flatnonzero(valid)
                ms = index[hits[0]] * MS + elapsed[hits[0]] if hits.size else -1
                pair.append([valid.sum(), ms, polls[after].sum(), early[after].sum()])
            if pair[1][0] < pair[0][0] or pair[1][1] > pair[0][1]:
                raise ValueError(f"{old}->{new} phase {phase}: handover regression")
            rows.setdefault((rank_ok[old], rank_ok[new]), []).append(pair)

    for (old_ok, new_ok), samples in rows.items():
        data = np.asarray(samples)
        improved = int((data[:, 1, 1] < data[:, 0, 1]).sum())
        if old_ok and new_ok and not improved:
            raise ValueError("no earlier fixes across eligible groups")
        summary = {"eligible_before": old_ok, "eligible_after": new_ok,
                   "walks": len(samples), "faster": improved}
        for profile, scores in zip(("factory", "experiment"), data.transpose(1, 0, 2)):
            summary[profile] = {
                "fresh_after_pct": round(100 * scores[:, 0].mean() / after.sum(), 2),
                "first_ms_p50_p95": [int(np.percentile(scores[:, 1], p, method="higher"))
                                     for p in (50, 95)] if new_ok else None,
                "polls": int(scores[:, 2].sum()), "early": int(scores[:, 3].sum())}
        print(json.dumps(summary))


def compare(base, variant, phases):
    long_loss(base, variant)
    for name in BANDS:
        a = summarize(base, name, phases)
        b = summarize(variant, name, phases)
        print(json.dumps({"factory": a, "experiment": b}))
        if a["early_per_walk"] or b["fixes"] < a["fixes"]:
            raise ValueError(f"{name}: default changed or fresh fix loss")
        if name in ("control", "overlap") and a != b:
            raise ValueError(f"{name}: healthy path changed")
        if name == "lost":
            if b["not_recovered"] != b["walks"]:
                raise ValueError("fix with only two anchors")
        elif b["not_recovered"] or b["not_stable"]:
            raise ValueError(f"{name}: failed to recover")
        if name in ("hard", "short_overlap", "gap") and b["fixes"] == a["fixes"]:
            raise ValueError(f"{name}: handover benefit missing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("factory", type=Path)
    parser.add_argument("experiment", type=Path)
    parser.add_argument("--phases", type=int, default=32, choices=range(1, 65), metavar="N")
    parser.add_argument("--quartets", action="store_true",
                        help="also test all 210 transitions with eight fixed phases")
    args = parser.parse_args()
    compare(args.factory.resolve(), args.experiment.resolve(), args.phases)

    if args.quartets:
        quartets(args.factory.resolve(), args.experiment.resolve())
