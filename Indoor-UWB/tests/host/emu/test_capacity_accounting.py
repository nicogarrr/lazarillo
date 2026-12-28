"""Focused checks for useful-frequency accounting in the capacity bench."""
import unittest

from capacity_task import Case, summarize


HEADER = ("t_us,seq,fix_valid,z_clamped,fix_age_ms,n_resp,x,y,z,resp_mask,start_us,"
          "attempts,resets,tag_id,margin_us,overlap_total,cross_cycle_polls\n")


def trace(*events):
    return HEADER + "".join(
        f"{t},{seq},1,0,0,6,3.9,2,1.2,63,{t},6,0,{tag},0,0,0\n"
        for t, tag, seq in events
    )


class CapacityAccountingTest(unittest.TestCase):
    def test_duplicate_does_not_inflate_fresh_hz(self):
        for replay_time in (1, 200):
            with self.subTest(replay_time=replay_time):
                with self.assertRaisesRegex(ValueError, "Non-increasing sequence for tag 1"):
                    list(summarize(trace((1, 1, 8), (replay_time, 1, 8)),
                                   Case("replay"), 0, 1000000))

    def test_backward_sequence_is_not_another_fix(self):
        with self.assertRaisesRegex(ValueError, "Non-increasing sequence for tag 1"):
            list(summarize(trace((1, 1, 8), (200, 1, 7)), Case("reorder"), 0, 1000000))

    def test_interleaved_tags_and_wrap(self):
        results = list(summarize(
            trace((1, 1, 4294967295), (2, 2, 4294967295), (100, 1, 0), (200, 2, 1)),
            Case("rollover", tags=2), 0, 1000000,
        ))
        self.assertEqual([r["fresh_hz"] for r in results], [2, 2])


if __name__ == "__main__":
    unittest.main()
