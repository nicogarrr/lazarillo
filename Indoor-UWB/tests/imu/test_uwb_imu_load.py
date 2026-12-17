#!/usr/bin/env python3
"""Regresiones deterministas de la cola simulada, sin radio ni broker."""
import random
import tempfile
import unittest
from pathlib import Path

from bench_uwb_imu_load import US, Packet, consume, ideal, read_traces, trial


def step_by_step(packets, stop, hz, sample_us, service_us):
    """Referencia independiente en pasos de un microsegundo."""
    incoming = {p.at: p for p in packets}
    waiting = active = None
    overwritten = 0
    out = []
    for t in range(stop):
        if t in incoming:
            overwritten += int(waiting is not None)
            waiting = incoming[t]
        if hz and t % (US // hz) < sample_us:
            continue
        if active is None and waiting is not None:
            active, waiting = waiting, None
            left = service_us
        if active is not None:
            left -= 1
            if left == 0:
                out.append((active, t + 1))
                active = None
    return out, overwritten


class BudgetTest(unittest.TestCase):
    def test_reference(self):
        rng = random.Random(42)
        for i in range(500):
            packets = [Packet(t, j, 6, True, False, 0, (1., 1., 1.))
                       for j, t in enumerate(sorted(rng.sample(range(151), 30)))]
            args = (packets, 151, rng.choice([0, 100000, 200000]), rng.randrange(5),
                    rng.randint(1, 21))
            self.assertEqual(consume(*args), step_by_step(*args), i)

    def test_control(self):
        for slots, n in [(1, 2000), (2, 1000)]:
            p = ideal(slots, 66 * US)
            a = trial(p, 66 * US, 0, 500, 1000)
            b = trial(p, 66 * US, 100, 500, 1000)
            self.assertEqual(a["six_fresh"], n)
            self.assertEqual(b["six_fresh"], n)
            self.assertEqual(b["overwritten"], 0)
            self.assertEqual(a, trial(p, 66 * US, 0, 500, 1000))

    def test_pressure_not_pending(self):
        stop = 66 * US
        a = trial(ideal(1, stop), stop, 100, 500, 32000)
        b = trial(ideal(2, stop), stop, 100, 500, 32000)
        self.assertEqual((a["overwritten"], a["pending"]), (40, 1))
        self.assertEqual(b["overwritten"], 0)

    def test_stale_not_fresh(self):
        p = ideal(1, US)[:4]
        p[0] = p[0]._replace(held=True)
        p[1] = p[1]._replace(valid=False)
        p[2] = p[2]._replace(age_ms=500)
        p[3] = p[3]._replace(n=4)
        a = trial(p, US, 0, 0, 1000)
        self.assertEqual((a["six"], a["fresh"], a["six_fresh"]), (3, 1, 0))
        self.assertIsNone(a["p95_gap_ms"])

    def test_invalid_budget(self):
        for args in [(200, 5000, 1), (200, 6000, 1), (7, 0, 1), (10, 0, 0)]:
            with self.assertRaises(ValueError):
                consume([], US, *args)

    def test_mixed_tags_use_separate_queues(self):
        header = "t_us,seq,fix_valid,z_clamped,fix_age_ms,n_resp,x,y,z,resp_mask,tag_id\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.csv"
            path.write_text(header + "".join(
                f"{seq * 66000 + (tag - 1) * 33000},{seq},1,0,0,6,0,0,1,63,{tag}\n"
                for seq in range(10) for tag in (1, 2)))
            streams = read_traces(path, 0, 660000)
            self.assertEqual(set(streams), {1, 2})
            for tag, packets in streams.items():
                a = trial(packets, 660000, 100, 500, 30000, tag)
                self.assertEqual((a["six_fresh"], a["overwritten"], a["pending"]), (10, 0, 0))
                self.assertEqual(a["p99_gap_ms"], 66.5)

    def test_bad_trace(self):
        header = "t_us,seq,fix_valid,z_clamped,fix_age_ms,n_resp,x,y,z,resp_mask\n"
        row = "100,4294967295,1,0,0,6,0,0,1,63\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.csv"
            path.write_text(header + row + "102,0,1,0,0,6,0,0,1,63\n")
            self.assertEqual(len(read_traces(path, 0, US)[1]), 2)
            for bad in [row, "103,2,1,0,0,6,0,0,1,63\n",
                        "103,0,1,0,0,6,0,0,1,31\n",
                        "103,0,1,0,0,6,0,0,nan,63\n"]:
                path.write_text(header + row + bad)
                with self.assertRaises(ValueError):
                    read_traces(path, 0, US)


if __name__ == "__main__":
    unittest.main()
