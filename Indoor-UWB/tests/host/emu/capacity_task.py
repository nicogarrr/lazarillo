#!/usr/bin/env python3
"""TaskUWB on the native six-anchor emulator. No hardware or RF claim."""
import argparse
from dataclasses import asdict, dataclass, replace
import csv
import io
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TAG = ROOT / 'firmware/tag/uwb_tag/uwb_tag.ino'
ANCHOR = ROOT / 'firmware/anchors/anchor/anchor.ino'
DRIVER = ROOT / 'DW3000/src'
sys.path.insert(0, str(HERE.parent))
import extract_core as ex


def section(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]


def prepare(scratch):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith('UWB_') and k != 'EXTRACT_SKIP_MISSING'}
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    for tool, sketch, name in [(HERE.parent / 'extract_core.py', TAG, 'tag_core.cpp'),
                               (HERE / 'gen_anchor_node.py', ANCHOR, 'anchor_node.h')]:
        subprocess.run([sys.executable, tool, sketch, scratch / name], env=env,
                       check=True, stdout=subprocess.DEVNULL)
    src = TAG.read_text(encoding='utf-8')
    mask = ex.mask_comments_and_literals(src)
    driver = (DRIVER / 'DW3000.cpp').read_text(encoding='utf-8')
    drv_mask = ex.mask_comments_and_literals(driver)
    fwd = TAG.with_name('sketch_fwd.h').read_text(encoding='utf-8')
    fragments = [ex.extract_block(src, mask, r"^struct TagDataPacket\b"),
                 ex.extract_block(src, mask, r"^int ID_PONG\[NUM_ANCHORS\]"),
                 ex.extract_block(fwd, ex.mask_comments_and_literals(fwd), r"^enum RxWaitAction\b"),
                 ex.extract_function(src, mask, 'kalmanGrowPNoFix'),
                 section(src, 'static bool isExpectedRangingFrame(', '// ===== TASKS ====='),
                 ex.extract_function(src, mask, 'TaskUWB')]
    # Each emulated tag gets its own sketch globals as instance members.
    # Only storage classes and test parameters change; TaskUWB stays verbatim.
    core = (scratch / 'tag_core.cpp').read_text(encoding='utf-8')
    # Profiles below vary counts but must preserve the real cycle rule.
    if not re.search(r'const unsigned long TDMA_CYCLE_MS\s*=\s*'
                     r'TDMA_NUM_TAGS\s*\*\s*TDMA_SLOT_DURATION_MS\s*;', core):
        raise ValueError('review changed TDMA cycle formula')
    defaults = section(core, '#define NUM_ANCHORS', 'const unsigned long TDMA_CYCLE_MS')
    defaults += ('static constexpr int default_slots = TDMA_NUM_TAGS;\n'
                 'static constexpr auto default_slot = TDMA_SLOT_DURATION_MS;\n'
                 '#undef TDMA_NUM_TAGS\n#undef TAG_ID\n')
    (scratch / 'defaults.inc').write_text(defaults, encoding='utf-8')
    core = section(core, 'const float anchorsPosDefault', '// Boot de anchorsPos:')
    core = re.sub(r'^static const float ANCHOR_BIAS_M', 'const float ANCHOR_BIAS_M', core, flags=re.M)
    core = re.sub(r'^(constexpr |const int MEDIAN_WINDOW_SIZE)', r'static \1', core, flags=re.M)
    for name, body in [('core.inc', core), ('task.inc', '\n'.join(fragments))]:
        body = re.sub(r'^static (?=\w+ \w+\(|unsigned long \w+\()', '', body, flags=re.M)
        (scratch / name).write_text(body, encoding='utf-8')
    functions = [ex.extract_function(driver, drv_mask, n).replace('DW3000Class::', '')
                 for n in ('ds_processRTInfo', 'convertToCM')]
    constants = (DRIVER / 'DW3000Constants.h').read_text(encoding='utf-8')
    defines = [re.search(r'^#define\s+' + n + r'\s+.+$', constants, re.M).group()
               for n in ('PS_UNIT', 'SPEED_OF_LIGHT')]
    (scratch / 'math.inc').write_text('\n'.join(defines + functions), encoding='utf-8')
    subprocess.run(['g++', '-O2', '-std=c++17', '-I', scratch, '-I', HERE,
                    HERE / 'capacity_task.cpp', '-o', scratch / 'task'], check=True, env=env)
    return env


@dataclass(frozen=True)
class Case:
    name: str
    slot_ms: int = 33
    slots: int = 2
    tags: int = 1
    mask: int = 63
    seed: int = 7
    quantum_us: int = 100
    reply_us: int = 0
    jitter_us: int = 0
    drop: float = 0
    skew_ms: int = 0
    stagger: bool = False
    sync_us: int = 0
    busy_us: int = 0
    period_us: int = 0
    offset_us: int = 0

    @property
    def cycle_us(self):
        return self.slot_ms * self.slots * 1000


def run(scratch, env, case, stop_us):
    args = [case.seed, case.mask, case.slot_ms, case.slots, stop_us, case.quantum_us,
            case.period_us, case.busy_us, case.offset_us, case.drop, case.tags,
            case.sync_us, case.skew_ms, int(case.stagger)]
    return subprocess.run([scratch / 'task', *map(str, args)], check=True,
                          capture_output=True, text=True, timeout=180,
                          env=dict(env, UWB_REPLY_US=str(case.reply_us),
                                   UWB_REPLY_JIT_US=str(case.jitter_us))).stdout


def percentile(values, p):
    if not values:
        return None
    return sorted(values)[math.ceil(p * len(values)) - 1]


def summarize(trace, case, warm, stop):
    """Use a fixed observation window, not span(first, last), even for a dead tag."""
    by_tag = {i: [] for i in range(1, case.tags + 1)}
    overlap = 0
    last_seq = {}
    for row in csv.DictReader(io.StringIO(trace)):
        packet = {k: (float(v) if k in ('x', 'y', 'z') else int(v)) for k, v in row.items()}
        if packet['t_us'] >= stop:
            break
        if (packet['resp_mask'] & ~case.mask
                or bin(packet['resp_mask']).count('1') != packet['n_resp']
                or not 0 <= packet['n_resp'] <= packet['attempts'] <= 6
                or (packet['fix_valid'] and packet['n_resp'] < 4)):
            raise ValueError(f'Inconsistent response: {row}')
        tag = packet['tag_id']
        seq = packet['seq']
        # The emulator never reboots a tag mid-run. Require forward uint32
        # sequence progress per tag, allowing gaps and counter rollover.
        if (tag in last_seq
                and not 0 < (seq - last_seq[tag]) % (1 << 32) < (1 << 31)):
            raise ValueError(f'Non-increasing sequence for tag {tag}: {last_seq[tag]} -> {seq}')
        last_seq[tag] = seq
        by_tag[tag].append(packet)
        overlap = packet['overlap_total']  # global counter up to last observed packet
    duration = (stop - warm) / 1e6
    for tag_id, packets in by_tag.items():
        rows = [r for r in packets if r['t_us'] >= warm]
        fixes = [r for r in rows if r['fix_valid'] and not r['z_clamped']]
        times = [r['t_us'] for r in fixes]
        gaps = [b - a for a, b in zip(times, times[1:])]
        errors = [100 * math.dist((r['x'], r['y'], r['z']), (3.9, 2.0, 1.2)) for r in fixes]
        last = max((r['t_us'] for r in packets if r['t_us'] < warm
                    and r['fix_valid'] and not r['z_clamped']), default=warm - 500000)
        stale = 0
        for t in times + [stop]:
            stale += max(0, t - max(warm, last + 500000))
            last = t
        yield dict(**asdict(case), tag=tag_id, warm_us=warm, stop_us=stop,
                   nominal_hz=1e6 / case.cycle_us, sweeps=len(rows),
                   queue_hz=len(rows) / duration, attempts_hz=sum(r['attempts'] for r in rows) / duration,
                   ranges_hz=sum(r['n_resp'] for r in rows) / duration,
                   six_hz=sum(r['n_resp'] == 6 for r in rows) / duration,
                   solver_hz=sum(r['fix_valid'] for r in rows) / duration,
                   fresh_hz=len(fixes) / duration, fresh_3d=len(fixes),
                   timely_hz=sum(r['margin_us'] >= 0 for r in fixes) / duration,
                   timely_six_hz=sum(r['margin_us'] >= 0 and r['n_resp'] == 6 for r in fixes) / duration,
                   z_held=sum(r['z_clamped'] for r in rows),
                   stale_pct=100 * stale / (stop - warm), error_p95_cm=percentile(errors, .95),
                   gap_p95_us=percentile(gaps, .95), gap_max_us=max(gaps, default=None),
                   jitter_p95_us=percentile([abs(x - case.cycle_us) for x in gaps], .95),
                   sweep_p95_us=percentile([r['t_us'] - r['start_us'] for r in rows], .95),
                   margin_min_us=min((r['margin_us'] for r in rows), default=None),
                   late=sum(r['margin_us'] < 0 for r in rows),
                   resets=sum(r['resets'] for r in rows), overlap_total=overlap,
                   cross_cycle_polls=sum(r['cross_cycle_polls'] for r in rows))


def matrix(default):
    # All nonempty subsets, plus no signal. IDs stay 1..6; missing links are off.
    for mask in range(64):
        yield replace(default, name='subset', mask=mask)
    # First integer slot where 4/6 ranges and complete 6/6 become possible.
    for slot in range(4, 21):
        yield Case('slot', slot_ms=slot, slots=1)
    for quantum in (50, 200):
        for slot in (10, 12, 16, 33):
            yield Case('quantum', slot_ms=slot, slots=1, quantum_us=quantum)
    for slot in (10, 12, 16, 20, 25, 33):
        for reply, jitter in ((100, 50), (300, 100), (600, 200), (1000, 250)):
            yield Case('latency', slot_ms=slot, slots=1, reply_us=reply, jitter_us=jitter)
        for drop in (.02, .10, .25):
            yield Case('loss', slot_ms=slot, slots=1, drop=drop)
        for busy in (250, 500, 1000, 2000, 3000):
            yield Case('blackout', slot_ms=slot, slots=1, period_us=5000, busy_us=busy)
    for n in range(1, 17):
        if n not in (1, 2, 4, 6, 8, 12, 16):
            yield Case('aligned', slot_ms=33, slots=n, tags=n)
            continue
        for slot in (10, 12, 16, 20, 25, 33):
            aligned = Case('aligned', slot_ms=slot, slots=n, tags=n)
            yield aligned
            if n == 1 or slot not in (16, 33):
                continue
            for skew in (1, 3, 4, 5, 10, 12, 13):
                yield replace(aligned, name='offset', skew_ms=skew)
            for seed in (7, 17, 107, 1009, 10007):
                yield replace(aligned, name='cold', stagger=True, sync_us=10**12, seed=seed)
            yield replace(aligned, name='resync', stagger=True, sync_us=25000000)
            yield replace(aligned, name='combined', skew_ms=3, drop=.02,
                          reply_us=300, jitter_us=100, period_us=5000, busy_us=500)


def verify(scratch, env, default):
    def stats(case, duration=2200000):
        trace = run(scratch, env, case, duration)
        return list(summarize(trace, case, 0, duration))

    # Specifically cross a 40-bit wrap: t_tx_local must never be treated as
    # a global time. One tag with two reserved slots is not a two-tag run.
    trace = run(scratch, env, default, 22000000)
    rows = list(csv.DictReader(io.StringIO(trace)))
    assert int(rows[-1]['t_us']) > 18000000
    assert {int(r['t_us']) - int(r['start_us']) for r in rows} == {7800}
    assert all(int(r['n_resp']) == 6 for r in rows)
    assert all(int(b['start_us']) - int(a['start_us']) == default.cycle_us
               for a, b in zip(rows, rows[1:]))
    assert stats(replace(default, mask=7))[0]['solver_hz'] == 0
    assert stats(replace(default, mask=27))[0]['solver_hz'] == 0
    assert stats(replace(default, slots=1, slot_ms=9))[0]['six_hz'] == 0
    fast = stats(replace(default, slots=1, slot_ms=10))[0]
    assert math.isclose(fast['timely_six_hz'], 100) and fast['margin_min_us'] == 2200, fast
    assert stats(replace(default, mask=0))[0]['stale_pct'] == 100
    assert stats(replace(default, slot_ms=3))[0]['attempts_hz'] == 0
    full = stats(replace(default, tags=16, slots=16), 5280000)
    assert all(r['sweeps'] == 10 and not r['overlap_total'] and r['fresh_3d'] == 10
               and r['gap_p95_us'] == 528000 and r['stale_pct'] > 0 for r in full)
    # A clock basis change may keep exactly the same slot phase. A phase-
    # only check incorrectly sends another POLL inside the old sweep.
    resync = stats(replace(default, sync_us=4000))[0]
    assert resync['cross_cycle_polls'] == 0, resync
    slow = stats(replace(default, slots=1, slot_ms=10, reply_us=600, jitter_us=200))[0]
    assert slow['cross_cycle_polls'] == 0, slow
    conflict = stats(replace(default, tags=2, skew_ms=13))
    assert conflict[0]['overlap_total'] > 0
    assert min(r['fresh_hz'] for r in conflict) < 1e6 / default.cycle_us
    for n, slots in ((0, 1), (2, 1), (17, 17)):
        try:
            stats(replace(default, tags=n, slots=slots))
        except subprocess.CalledProcessError as e:
            if e.returncode == 2:
                continue
            raise
        raise AssertionError('invalid tag count accepted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--matrix', action='store_true', help='full host sweep; outputs CSV per tag')
    mode.add_argument('--trace', action='store_true', help='raw queue events incl. 6.6 s warm-up')
    mode.add_argument('--check', action='store_true', help='run deterministic regressions')
    parser.add_argument('--slot-ms', type=int, choices=range(1, 101), metavar='1..100')
    parser.add_argument('--slots', type=int, choices=range(1, 17), metavar='1..16')
    parser.add_argument('--tags', type=int, choices=range(1, 17), default=1, metavar='1..16')
    parser.add_argument('--mask', type=int, choices=range(64), default=63, metavar='0..63')
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--seconds', type=int, default=66)
    args = parser.parse_args()
    if args.check and args.seconds != 66:
        parser.error('--check uses fixed regression windows')
    if not 1 <= args.seconds <= 600:
        parser.error('--seconds must be 1..600')
    if (args.check or args.matrix) and (args.slot_ms or args.slots or args.tags != 1
                                       or args.mask != 63 or args.seed != 7):
        parser.error('custom profiles only apply to single runs')
    if not 0 <= args.seed <= 2147483647:
        parser.error('--seed must be 0..2147483647')
    if args.check and not __debug__:
        parser.error('checks require Python assertions')
    with tempfile.TemporaryDirectory(prefix='uwb-task-') as name:
        scratch = Path(name)
        env = prepare(scratch)
        defaults = subprocess.check_output([scratch / 'task', '--defaults'], env=env, text=True)
        slot, slots, anchors, ids = map(int, defaults.split())
        if (slot, slots, anchors, ids) != (33, 2, 6, 16):
            parser.error('firmware profile changed; review matrix and baseline')
        default = Case('default', slot_ms=slot, slots=slots)
        if args.check:
            verify(scratch, env, default)
            print('PASS: host TaskUWB, masks, reserve, 40-bit wrap, 16 tags, overlaps and ID limits')
            return
        profile = Case('custom', args.slot_ms or slot, args.slots or slots,
                       args.tags, args.mask, args.seed)
        if profile.slots < profile.tags:
            parser.error('reserve at least one slot per active tag with --slots')
        writer = None
        for case in (matrix(default) if args.matrix else [profile]):
            warm = 6600000
            duration = args.seconds * 1000000
            if args.matrix:
                # Whole cycles for an integer number of nominal opportunities/tag.
                duration = math.ceil(duration / case.cycle_us) * case.cycle_us
            stop = warm + duration
            trace = run(scratch, env, case, stop)
            if args.trace:
                sys.stdout.write(trace)
                return
            for row in summarize(trace, case, warm, stop):
                if writer is None:
                    writer = csv.DictWriter(sys.stdout, fieldnames=row, lineterminator='\n')
                    writer.writeheader()
                writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
            sys.stdout.flush()


if __name__ == '__main__':
    main()
