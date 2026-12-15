"""Independent round-2 requirement probes; characterization assertions can expose current gaps."""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from packet_counter.counter import BagCounter, CountConfig
from packet_counter.rs232 import PulseOutput


def one_packet_group(expected=30, y=100):
    return np.array([(20, y + i * 12, 90, y + i * 12 + 10) for i in range(expected)], dtype=np.float32)


class CountingRound2(unittest.TestCase):
    def test_valid_unit_with_only_one_full_frame_is_ignored_instead_of_check(self):
        """Characterize a valid unit lost before min_frames evidence has accumulated."""
        counter = BagCounter(CountConfig(expected=30, min_frames=3, lost_s=1.0), fps=10)
        boxes = one_packet_group()
        counter.update(0, boxes, 700)
        self.assertEqual(len(counter.counts[next(iter(counter.counts))]), 1)
        decisions = []
        for fi in range(1, 13):
            counter.update(fi, np.empty((0, 4), dtype=np.float32), 700)
            decisions.extend(counter.finished(fi))
        self.assertEqual(decisions, [])
        self.assertEqual(len(counter.ignored), 1)


class OutputRound2(unittest.TestCase):
    def output(self, retry_s=0):
        return PulseOutput("none", ok_ms=0, reject_ms=0, gap_ms=0, dry_run=True, retry_s=retry_s)

    def test_cut_pulse_is_reported_as_sent_and_in_aggregate_log(self):
        out = self.output()
        out._send = lambda _kind: "cut"
        try:
            out.pulse("reject")
            self.assertTrue(self._wait(lambda: out.cut == 1))
            self.assertEqual(out.sent, 1)
            self.assertEqual(len(out.log), 1)
        finally:
            out.close()

    def test_output_queue_is_unbounded(self):
        out = self.output()
        try:
            self.assertEqual(out.q.maxsize, 0)
        finally:
            out.close()

    def test_active_line_exception_is_classified_as_not_sent(self):
        """A setter can change the line and then raise; current state handling calls that safely retryable."""
        out = self.output(retry_s=0)
        out.close()
        line_changes = []

        class FakePort:
            @staticmethod
            def close():
                pass

        out.dry_run = False
        out.ser = FakePort()

        def ambiguous_set(pin, state):
            line_changes.append((pin, state))
            raise OSError("simulated error after line transition")

        out._set = ambiguous_set
        self.assertEqual(out._send("reject"), "not sent")
        self.assertEqual(line_changes, [(4, True)])

    @staticmethod
    def _wait(predicate, timeout=1.0):
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if predicate():
                return True
            time.sleep(0.005)
        return bool(predicate())


if __name__ == "__main__":
    unittest.main(verbosity=2)
