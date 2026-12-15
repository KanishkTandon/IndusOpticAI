"""Independent Stage 3A supplementary checks; synthetic/fake only, no physical devices or models."""
from __future__ import annotations

import json
import argparse
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from packet_counter.counter import BagCounter, BagTracker, CountConfig, group_into_bags, verdict
import packet_counter.rs232 as rs232
import rk_count


def packet_boxes(y0=100, x0=50, rows=10, columns=3, pitch=20, height=16, xpitch=100):
    return np.array([[x0 + c * xpitch, y0 + r * pitch, x0 + c * xpitch + 80, y0 + r * pitch + height]
                     for r in range(rows) for c in range(columns)], dtype=np.float32)


def one_group(y0=100):
    return packet_boxes(y0=y0)


class CountingQualification(unittest.TestCase):
    def test_group_gap_boundary_and_membership(self):
        boxes = np.array([[0, 0, 5, 10], [0, 63, 5, 70], [0, 12, 5, 22]], np.float32)
        groups = group_into_bags(boxes, 40)
        self.assertEqual([g.tolist() for g in groups], [[0, 2], [1]])

    def test_two_units_visible_in_same_frame(self):
        b = np.concatenate([one_group(70), one_group(350)])
        c = BagCounter(CountConfig(min_packets=6), fps=30)
        visible = c.update(0, b, 700)
        self.assertEqual(len(visible), 2)
        self.assertEqual(len({v[0] for v in visible}), 2)
        self.assertEqual([len(v[1]) for v in visible], [30, 30])

    def test_tracker_prediction_preserves_id_after_occlusion(self):
        t = BagTracker(min_iou=0.3, max_lost=5)
        box0 = np.array([[10, 100, 110, 150]], np.float32)
        tid = t.update(box0, 0)[0]
        self.assertEqual(t.update(np.array([[10, 110, 110, 160]], np.float32), 1), [tid])
        t.update(np.empty((0, 4), np.float32), 2)
        t.update(np.empty((0, 4), np.float32), 3)
        self.assertEqual(t.update(np.array([[10, 116, 110, 166]], np.float32), 4), [tid])

    def test_one_synthetic_physical_unit_can_receive_two_track_decisions_probe(self):
        # Same fixture-level physical ID returns only after the configured track-loss interval.
        # This demonstrates that tracker IDs alone are not persistent physical-unit identities.
        cfg = CountConfig(expected=30, min_frames=3, exit_frames=1, lost_s=0.5)
        c = BagCounter(cfg, fps=10)
        boxes = one_group()
        decisions = []
        for fi in range(3):
            c.update(fi, boxes, 700)
            decisions.extend(c.finished(fi))
        for fi in range(3, 9):
            c.update(fi, np.empty((0, 4), np.float32), 700)
            decisions.extend(c.finished(fi))
        c.update(9, boxes, 700)
        decisions.extend(c.finished(9))
        c.update(10, boxes, 700)
        decisions.extend(c.finished(10))
        c.update(11, one_group(y0=0), 700)
        decisions.extend(c.finished(11))
        physical_identity = "fixture-unit-A"
        attributed = [(physical_identity, row["bag_id"]) for row in decisions]
        self.assertEqual(len(attributed), 2, attributed)
        self.assertNotEqual(attributed[0][1], attributed[1][1], attributed)

    def test_track_expiry_boundary(self):
        t = BagTracker(max_lost=2)
        box = np.array([[0, 0, 100, 100]], np.float32)
        first = t.update(box, 0)[0]
        t.update(np.empty((0, 4), np.float32), 2)
        self.assertIn(first, t.tracks)
        t.update(np.empty((0, 4), np.float32), 3)
        self.assertNotIn(first, t.tracks)
        self.assertNotEqual(t.update(box, 4)[0], first)

    def test_physical_units_remain_separate_from_tracker_ids_probe(self):
        # Physical IDs are fixture truth; tracker IDs are generated independently and must be compared, not equated.
        physical = {"unit-A": [np.array([0, 0, 100, 100], np.float32)],
                    "unit-B": [np.array([200, 0, 300, 100], np.float32)]}
        t = BagTracker()
        initial = t.update(np.array([physical["unit-A"][0], physical["unit-B"][0]]), 0)
        later = t.update(np.array([physical["unit-B"][0], physical["unit-A"][0]]), 1)
        self.assertEqual(len(set(initial)), 2)
        self.assertEqual(len(set(later)), 2)
        # An identity exchange is a probe outcome; do not promote it without a representative motion fixture.
        self.assertCountEqual(initial, later)

    def test_count_votes_correct_short_over_uncertain(self):
        cfg = CountConfig(expected=30)
        self.assertEqual(verdict([30, 30, 30], cfg)[1], "OK")
        self.assertEqual(verdict([24, 24, 24], cfg)[1], "SHORT")
        self.assertEqual(verdict([31, 31, 31], cfg)[1], "OVER")
        self.assertEqual(verdict([24, 30, 31, 24], cfg)[1], "CHECK")

    def test_finalization_once_after_exit(self):
        cfg = CountConfig(expected=30, min_frames=3, exit_frames=1)
        c = BagCounter(cfg, fps=30)
        b = one_group()
        for fi in range(3):
            c.update(fi, b, 700)
            self.assertEqual(c.finished(fi), [])
        # The same tracked unit is now clipped at the upper edge, modeling exit; this clears its
        # full/hidden flag while retaining the tracker identity.
        c.update(3, one_group(y0=0), 700)
        first = c.finished(3)
        second = c.finished(3)
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_stoppage_does_not_mature_exit_timer(self):
        c = BagCounter(CountConfig(exit_frames=3, min_frames=3), fps=30)
        b = one_group()
        outputs = []
        for fi in range(8):
            c.update(fi, b, 700)  # same location: conveyor has stopped
            outputs.extend(c.finished(fi))
        self.assertEqual(outputs, [])

    def test_partial_edge_does_not_add_count_evidence(self):
        c = BagCounter(CountConfig(), fps=30)
        visible = c.update(0, one_group(y0=0), 700)
        tid = visible[0][0]
        self.assertFalse(visible[0][3])
        self.assertEqual(c.counts.get(tid, []), [])

    def test_missing_and_duplicate_detections_are_characterized(self):
        # Detector output is deliberately perturbed; this checks vote behavior, not detector accuracy.
        self.assertEqual(verdict([30, 30, 29, 30], CountConfig(expected=30))[1], "OK")
        self.assertEqual(verdict([31, 31, 31], CountConfig(expected=30))[1], "OVER")


class OutputBoundaryQualification(unittest.TestCase):
    def make_output(self, operation, *, retry_s=0.0):
        out = rs232.PulseOutput("none", ok_ms=0, reject_ms=0, gap_ms=0, dry_run=True, retry_s=retry_s)
        out._send = operation
        return out

    def test_enqueue_ack_is_not_operation_ack(self):
        entered, release = threading.Event(), threading.Event()

        def operation(kind):
            entered.set()
            release.wait(2)
            return "not sent"

        out = self.make_output(operation, retry_s=0.0)
        try:
            intent = out.send_result("SHORT", 24, 30)
            self.assertEqual(intent, "reject")
            self.assertTrue(entered.wait(1))
            self.assertEqual(len(out.log), 0)
            self.assertEqual(out.errors, 0)
        finally:
            release.set()
            out.close()
        self.assertEqual(out.errors, 1)

    def test_serial_worker_orders_concurrent_requests(self):
        active, lock = [0], threading.Lock()
        operations = []

        def operation(kind):
            with lock:
                self.assertEqual(active[0], 0)
                active[0] += 1
            time.sleep(0.01)
            operations.append(kind)
            with lock:
                active[0] -= 1
            return "sent"

        out = self.make_output(operation)
        try:
            producers = [threading.Thread(target=lambda k=k: out.pulse(k)) for k in ("ok", "reject", "ok", "reject")]
            for p in producers: p.start()
            for p in producers: p.join(1)
            self.assertTrue(all(not p.is_alive() for p in producers))
            deadline = time.monotonic() + 2
            while len(operations) < 4 and time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertEqual(len(operations), 4)
            self.assertEqual(out.errors, 0)
        finally:
            out.close()

    def test_pulse_and_gap_timing_are_requested_in_software(self):
        class Clock:
            def __init__(self):
                self.now, self.sleeps, self.lock = 0.0, [], threading.Lock()

            def monotonic(self):
                with self.lock: return self.now

            def time(self):
                return self.monotonic()

            def sleep(self, seconds):
                with self.lock:
                    self.sleeps.append(seconds)
                    self.now += seconds

        clock = Clock()
        out = rs232.PulseOutput("none", ok_ms=75, gap_ms=25, dry_run=True)
        try:
            with mock.patch.object(rs232, "time", clock):
                out.pulse("ok")
                deadline = time.monotonic() + 1
                while not out.log and time.monotonic() < deadline:
                    time.sleep(0.002)
                out.close()
                self.assertEqual(clock.sleeps[:2], [0.075, 0.025])
                self.assertFalse(out.worker.is_alive())
        finally:
            # worker already consumed its sentinel; close restores state and joins idempotently
            if out.worker.is_alive():
                out.close()

    def test_queued_pulse_can_become_stale_while_an_earlier_output_runs(self):
        entered, release, second_started = threading.Event(), threading.Event(), threading.Event()
        starts = []

        def operation(kind):
            starts.append((kind, time.monotonic()))
            if kind == "ok":
                entered.set()
                release.wait(2)
            else:
                second_started.set()
            return "sent"

        out = self.make_output(operation, retry_s=0.02)
        try:
            out.pulse("ok")
            self.assertTrue(entered.wait(1))
            out.pulse("reject")
            queued = out.q.queue[0]
            queued_due = queued[1]
            time.sleep(0.06)  # exceed the pending request's retry/expiry window
            release.set()
            self.assertTrue(second_started.wait(1))
            self.assertGreater(starts[1][1] - queued_due, out.retry_s)
            self.assertEqual(out.errors, 0)
            self.assertEqual(out.late, 0)
            self.assertEqual([x[1] for x in out.log], ["ok", "reject"])
        finally:
            release.set()
            out.close()

    def test_multiple_failed_attempts_expire_at_configured_three_seconds(self):
        class Clock:
            def __init__(self): self.now, self.sleeps, self.lock = 0.0, [], threading.Lock()
            def monotonic(self):
                with self.lock: return self.now
            def time(self): return self.monotonic()
            def sleep(self, seconds):
                with self.lock:
                    self.sleeps.append(seconds)
                    self.now += seconds

        clock, attempts = Clock(), []
        out = self.make_output(lambda kind: (attempts.append(kind), "not sent")[1], retry_s=3.0)
        try:
            with mock.patch.object(rs232, "time", clock):
                out.pulse("reject")
                deadline = time.monotonic() + 1
                while not out.errors and time.monotonic() < deadline:
                    time.sleep(0.002)
                self.assertEqual(out.errors, 1)
                self.assertGreaterEqual(len(attempts), 16)
                self.assertGreater(clock.now, 3.0)
                self.assertLessEqual(clock.now, 3.3)
        finally:
            if out.worker.is_alive():
                out.close()

    def test_repeated_retries_preserve_pending_request_order(self):
        attempts = []

        def operation(kind):
            attempts.append(kind)
            # Force two failures of the first request, then allow recovery.
            if len(attempts) <= 2:
                return "not sent"
            return "sent"

        out = self.make_output(operation, retry_s=1.0)
        try:
            out.pulse("reject")
            out.pulse("ok")
            deadline = time.monotonic() + 3
            while len(out.log) < 2 and time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertEqual(attempts, ["reject", "reject", "reject", "ok"])
            self.assertEqual(out.late, 1)
            self.assertEqual(out.errors, 0)
        finally:
            out.close()

    def test_shutdown_waits_for_current_operation_then_stops_worker(self):
        entered, release, closed = threading.Event(), threading.Event(), threading.Event()

        def operation(_kind):
            entered.set()
            release.wait(2)
            return "sent"

        out = self.make_output(operation)
        out.pulse("ok")
        self.assertTrue(entered.wait(1))
        closer = threading.Thread(target=lambda: (out.close(), closed.set()))
        closer.start()
        self.assertFalse(closed.wait(0.05))
        release.set()
        closer.join(1)
        self.assertTrue(closed.is_set())
        self.assertFalse(out.worker.is_alive())


class PipelineLifecycleQualification(unittest.TestCase):
    HELPER = ROOT / "tests" / "qualification" / "helpers" / "pipeline_main.py"
    EVIDENCE = []

    def run_harness(self, mode, timeout=8):
        with tempfile.TemporaryDirectory(prefix="indusoptic-stage3a-") as td:
            marker, shm_marker = str(Path(td) / "worker"), str(Path(td) / "shm")
            started = time.monotonic()
            p = subprocess.run([sys.executable, str(self.HELPER), mode, marker, shm_marker],
                               cwd=ROOT, capture_output=True, text=True, timeout=timeout)
            elapsed = time.monotonic() - started
            record = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertTrue(Path(shm_marker).exists())
            name = Path(shm_marker).read_text().strip().lstrip("/")
            shm_clean = not Path("/dev/shm", name).exists()
            self.assertTrue(shm_clean, "shared memory remained after rk_count.main cleanup")
            pids = [int(f.read_text()) for f in Path(td).glob("worker.*") if f.suffix in (".reader", ".post")]
            child_states = {}
            for pid in pids:
                deadline = time.monotonic() + 2
                while Path(f"/proc/{pid}").exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                child_states[str(pid)] = Path(f"/proc/{pid}").exists()
                self.assertFalse(child_states[str(pid)], f"child {pid} survived parent exit")
            self.EVIDENCE.append({"mode": mode, "exit_code": p.returncode, "elapsed_seconds": round(elapsed, 4),
                                  "child_pids": pids, "child_alive_after_parent_exit": child_states,
                                  "children_alive_before_helper_exit": record["children_alive_before_helper_exit"],
                                  "shared_memory_unlinked": shm_clean, "stdout": p.stdout.strip()})
            return p, record, marker

    def test_reader_failure_uses_real_main_exit_code_and_cleanup(self):
        p, rec, _ = self.run_harness("reader_failure")
        self.assertEqual(p.returncode, 5)
        self.assertIn("reader process stopped unexpectedly (exit code 17)", p.stdout)
        # Current main calls terminate but returns before explicitly joining its peer.
        self.assertTrue(rec["children_alive_before_helper_exit"])

    def test_normal_workers_start_process_one_frame_and_close_queues(self):
        p, rec, _ = self.run_harness("normal")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("1 frames in", p.stdout)
        self.assertEqual(rec["free_slots_initial"], 6)
        self.assertEqual(rec["q_out_maxsize"], 4)

    def test_post_failure_uses_real_main_exit_code_and_cleanup(self):
        p, rec, _ = self.run_harness("post_failure")
        self.assertEqual(p.returncode, 5)
        self.assertIn("post process stopped unexpectedly (exit code 23)", p.stdout)
        self.assertTrue(rec["children_alive_before_helper_exit"])

    def test_decoder_error_after_frames_is_not_reported_as_finished(self):
        p, rec, _ = self.run_harness("decoder_error")
        self.assertEqual(p.returncode, 6)
        self.assertIn('"type": "error"', p.stdout)
        self.assertIn("synthetic decoder failure", p.stdout)

    def test_parent_inference_exception_is_nonzero_and_releases_resources(self):
        p, rec, _ = self.run_harness("inference_failure")
        self.assertEqual(p.returncode, 99)  # harness reports the uncaught production exception distinctly
        self.assertIn("HARNESS_EXCEPTION RuntimeError: synthetic inference failure", p.stdout)
        self.assertTrue(rec["children_alive_before_helper_exit"])

    def test_sigterm_terminates_workers_with_bounded_cleanup(self):
        with tempfile.TemporaryDirectory(prefix="indusoptic-stage3a-term-") as td:
            marker, shm_marker = str(Path(td) / "worker"), str(Path(td) / "shm")
            p = subprocess.Popen([sys.executable, str(self.HELPER), "parent_termination", marker, shm_marker],
                                 cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                ready = Path(marker + ".ready")
                deadline = time.monotonic() + 4
                while not ready.exists() and p.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(ready.exists(), "parent never reached the blocked production qget path")
                started = time.monotonic()
                p.send_signal(signal.SIGTERM)
                stdout, stderr = p.communicate(timeout=5)
                elapsed = time.monotonic() - started
                self.assertEqual(p.returncode, 0, (stdout, stderr))
                self.assertLess(elapsed, 5)
                rec = json.loads(stdout.strip().splitlines()[-1])
                self.assertEqual(rec["helper_exit"], 0)
                name = Path(shm_marker).read_text().strip().lstrip("/")
                shm_clean = not Path("/dev/shm", name).exists()
                self.assertTrue(shm_clean)
                pids = [int(f.read_text()) for f in Path(td).glob("worker.*") if f.suffix in (".reader", ".post")]
                child_states = {}
                for pid in pids:
                    deadline = time.monotonic() + 2
                    while Path(f"/proc/{pid}").exists() and time.monotonic() < deadline:
                        time.sleep(0.02)
                    child_states[str(pid)] = Path(f"/proc/{pid}").exists()
                    self.assertFalse(child_states[str(pid)], f"child {pid} survived SIGTERM cleanup")
                self.EVIDENCE.append({"mode": "parent_termination", "signal": "SIGTERM", "exit_code": p.returncode,
                                      "elapsed_seconds": round(elapsed, 4), "child_pids": pids,
                                      "child_alive_after_parent_exit": child_states,
                                      "shared_memory_unlinked": shm_clean, "stdout": stdout.strip(), "stderr": stderr.strip()})
            finally:
                if p.poll() is None:
                    p.kill()
                    p.communicate(timeout=2)

    def test_bounded_queue_put_observes_dead_consumer(self):
        class DeadConsumer:
            name = "post"
            @staticmethod
            def is_alive(): return False

        q = queue.Queue(maxsize=1)
        q.put("occupied")
        with self.assertRaises(rk_count.ChildDied) as caught:
            rk_count.qput(q, "second", DeadConsumer())
        self.assertEqual(str(caught.exception), "post")

    @classmethod
    def tearDownClass(cls):
        results = ROOT / "tests" / "qualification" / "results"
        results.mkdir(parents=True, exist_ok=True)
        (results / "pipeline_lifecycle.json").write_text(json.dumps(cls.EVIDENCE, indent=2) + "\n")


class CliQualification(unittest.TestCase):
    @staticmethod
    def parser_without_starting_runtime():
        parsers = []

        class StopBeforeRuntime(Exception):
            pass

        def capture(parser, *args, **kwargs):
            parsers.append(parser)
            raise StopBeforeRuntime

        with mock.patch.object(argparse.ArgumentParser, "parse_args", capture):
            with unittest.TestCase().assertRaises(StopBeforeRuntime):
                rk_count.main()
        return parsers[0]

    def test_cli_defaults_and_expected_count_override(self):
        parser = self.parser_without_starting_runtime()
        defaults = parser.parse_args([])
        self.assertEqual(defaults.expected, 30)
        self.assertEqual(defaults.decoder, "auto")
        self.assertEqual(defaults.pulse_retry_s, 3.0)
        self.assertEqual(defaults.serial_baud, 0)
        args = parser.parse_args(["--expected", "24", "--source", "0", "--model", "fixture_416x256.rknn"])
        self.assertEqual((args.expected, args.source, args.model), (24, "0", "fixture_416x256.rknn"))
        opts = parser.parse_args(["--decoder", "pyav", "--realtime", "--serial", "none", "--ok-ms", "50"])
        self.assertEqual((opts.decoder, opts.realtime, opts.serial, opts.ok_ms), ("pyav", True, "none", 50))

    def test_invalid_typed_cli_value_rejected_before_startup(self):
        parser = self.parser_without_starting_runtime()
        with self.assertRaises(SystemExit) as caught:
            parser.parse_args(["--expected", "twenty-four"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
