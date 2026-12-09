#!/usr/bin/env python3
"""Static guard: the TDMA scheduler in uwb_tag.ino and the emulator model agree.

g++ is not always available (this checkout: no g++/cargo). These checks do not
replace the C++ host tests: they only fail if the sketch stops calling the
one-sweep-per-cycle helper, if the old 12 ms updater returns, or if the
emulator drops its one-sweep-per-slot model. No hardware claim.
"""
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # Indoor-UWB/
SKETCH = ROOT / 'firmware' / 'tag' / 'uwb_tag' / 'uwb_tag.ino'
RUNNER = HERE / 'tag_runner.inc'


def text(path):
    return path.read_text(encoding='utf-8')


class TdmaScheduler(unittest.TestCase):
    def setUp(self):
        self.sk = text(SKETCH)
        blocks = re.findall(r'// BEGIN HOST-TESTABLE(.*?)// END HOST-TESTABLE',
                            self.sk, re.S)
        self.assertGreaterEqual(len(blocks), 1)
        self.host = '\n'.join(blocks)

    def test_helpers_are_host_testable(self):
        for name in ('tdmaTick', 'tdmaCycleIndexFromMs',
                     'tdmaTimeInCycleFromMs', 'tdmaSweepDue'):
            self.assertIn(name, self.host, name)
        self.assertRegex(self.host,
                         r'uint64_t\s+tdmaCycleIndexFromMs\s*\(\s*uint64_t',
                         'cycle index must not truncate epoch ms to 32 bits')
        self.assertRegex(self.host,
                         r'\*\s*last_cycle\s*==\s*cycle_index')

    def test_task_uses_the_cycle_guard(self):
        task = self.sk[self.sk.index('void TaskUWB'):]
        self.assertRegex(task, r'uint64_t\s+last_swept_cycle\s*=\s*UINT64_MAX')
        self.assertRegex(task,
                         r'tdmaSweepDue\s*\([^;]*&last_swept_cycle\)',
                         'TaskUWB must call tdmaSweepDue(&last_swept_cycle)')
        self.assertRegex(task, r'TdmaTick\s+tick\s*=\s*tdmaTick\s*\(\s*currentMillis\s*\)')
        # The old 12 ms gate allowed 2-3 sweeps inside one 33 ms slot.
        self.assertNotIn('updateInterval', task)
        self.assertNotRegex(task, r'if\s*\(\s*is_my_slot\s*\)')

    def test_low_power_probe_is_not_eaten_by_slot_misses(self):
        task = self.sk[self.sk.index('void TaskUWB'):]
        self.assertRegex(task, r'lastProbeMs')
        self.assertRegex(task, r'probe_due\s*=\s*!lowPowerMode\s*\|\|')
        # lastProbeMs must be refreshed only when a probe actually starts.
        self.assertRegex(task,
                         r'if\s*\(lowPowerMode\)\s*lastProbeMs\s*=\s*currentMillis')

    def test_emulator_keeps_one_sweep_per_slot(self):
        runner = text(RUNNER)
        self.assertRegex(runner, r'last_slot_idx')
        self.assertRegex(runner, r'slot_idx\s*==\s*last_slot_idx')
        self.assertRegex(runner, r'tdma_my_slot\s*\(')
        # Constants come from the extracted sketch namespace, not a copy.
        self.assertIn('NS::TDMA_CYCLE_MS', runner)
        self.assertIn('NS::TDMA_SLOT_DURATION_MS', runner)


if __name__ == '__main__':
    unittest.main()
