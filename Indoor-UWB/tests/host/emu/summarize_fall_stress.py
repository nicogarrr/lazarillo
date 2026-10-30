#!/usr/bin/env python3
"""Summarize current detector functions without running its fixed six-seed checks.

Read only function definitions/imports from the current source using Python's AST.
No copied detector thresholds and no runtime firmware/detector change.
"""
import argparse
import ast
from collections import defaultdict
from pathlib import Path
import math
import numpy as np


def summarize(path, expected):
    tree = ast.parse(Path(__file__).with_name('fall_detect.py').read_text())
    names = {'detect_uwb', 'detect_uwb_slow'}
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in funcs} != names:
        raise ValueError('current detector functions missing')
    ns = {'np': np}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), 'fall_detect.py', 'exec'), ns)
    runs = defaultdict(list)
    for line in Path(path).read_text().splitlines():
        n, seed, *raw = line.split()
        p = tuple(map(float, raw))
        if len(p) != 4 or not all(map(math.isfinite, p)):
            raise ValueError('nonfinite or malformed fix')
        s = int(seed)
        if s < 1:  # emu_fall genera semillas >= 1; una negativa es corrupcion del fichero
            raise ValueError('seed must be >= 1')
        key = n, s
        if runs[key] and p[0] <= runs[key][-1][0]:
            raise ValueError('timestamps not strictly increasing')
        runs[key].append(p)
    scenarios = {'fall', 'slowfall', 'lie', 'pick', 'sitfast', 'sleepfloor', 'droptag'}
    if {n for n, s in runs} != scenarios:
        raise ValueError('missing or unexpected scenario')
    seeds = {s for n, s in runs}
    if len(seeds) != expected or any({s for nn, s in runs if nn == n} != seeds for n in scenarios):
        raise ValueError('seed counts differ')
    print('[SIMULATED] Conditional latency from synthetic event at20s; not real-world accuracy.')
    for n in sorted(scenarios):
        det = []
        for (nn, seed), f in sorted(runs.items()):
            if nn != n:
                continue
            d = ns['detect_uwb'](f)
            if d is None:
                d = ns['detect_uwb_slow'](f)
            if d is not None:
                det.append(d - 20)
        label = 'TP' if n in ('fall', 'slowfall') else 'FP'
        text = f'{n:10} {label} {len(det)}/{expected}'
        if det:
            text += f' latency mean={np.mean(det):.2f}s median={np.median(det):.2f}s p90={np.quantile(det,.9):.2f}s max={max(det):.2f}s'
        print(text)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fixes')
    p.add_argument('--seeds', type=int, default=30)
    args = p.parse_args()
    if not 1 <= args.seeds <= 1000:
        p.error('--seeds must be1..1000')
    try:
        summarize(args.fixes, args.seeds)
    except (ValueError, OSError) as e:
        p.exit(2, f'FAIL: {e}\n')
