"""Isolated fault harness for the real rk_count.main orchestration (no camera, model or serial device).

Run only via test_pipeline_lifecycle.py. The test replaces process workers and the detector at import time under
the Linux fork context, while retaining production main(), qget/qput, signal handling and shared-memory cleanup.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time
import types

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

mode, marker, shm_marker = sys.argv[1:]
import rk_count


def mark(role):
    Path(marker + "." + role).write_text(str(os.getpid()))


def fake_reader(args, shm, H, W, free_slots, q_in, info):
    mark("reader")
    info.put(30.0)
    if mode == "normal":
        Path(marker + ".free_slots").write_text(str(free_slots.qsize()))
        slot = free_slots.get()
        q_in.put((0, slot, (H, W), time.perf_counter(), 0.0, 0))
        q_in.put(None)
        info.put(("reader", 0.0, 1, None))
        return
    if mode == "inference_failure":
        slot = free_slots.get()
        q_in.put((0, slot, (H, W), time.perf_counter(), 0.0, 0))
        q_in.put(None)
        info.put(("reader", 0.0, 1, None))
        return
    if mode == "decoder_error":
        slot = free_slots.get()
        q_in.put((0, slot, (H, W), time.perf_counter(), 0.0, 0))
        q_in.put(None)
        info.put(("reader", 0.0, 1, "synthetic decoder failure"))
        return
    if mode == "reader_failure":
        time.sleep(0.15)  # allow the parent to receive the FPS before this unexpected exit
        os._exit(17)
    if mode == "post_failure":
        time.sleep(60)  # remain alive while the actual parent detects the post worker exit
    if mode == "parent_termination":
        Path(marker + ".ready").write_text("ready")
        time.sleep(60)


def fake_post(args, H, W, fps, q_out, info):
    mark("post")
    if mode in ("normal", "decoder_error"):
        Path(marker + ".qmax").write_text(str(q_out._maxsize))
        while q_out.get() is not None:
            pass
        info.put(("post", 0.0, (0, 0), 0, {"ok": 7, "reject": 4}, 0, None))
        return
    if mode == "post_failure":
        time.sleep(0.15)
        os._exit(23)
    time.sleep(60)


rk_count.reader_proc = fake_reader
rk_count.post_proc = fake_post
real_shm = rk_count.shared_memory.SharedMemory


def tracked_shm(**kwargs):
    block = real_shm(**kwargs)
    Path(shm_marker).write_text(block.name)
    return block


rk_count.shared_memory.SharedMemory = tracked_shm

fake_model = types.ModuleType("packet_counter.rk_yolox")
fake_model.input_size_from_name = lambda _name: (16, 16)


class FakeDetector:
    def __init__(self, _name):
        pass

    def infer(self, _frame):
        if mode == "inference_failure":
            raise RuntimeError("synthetic inference failure")
        return None

    def release(self):
        pass


fake_model.RKYOLOX = FakeDetector
sys.modules["packet_counter.rk_yolox"] = fake_model

exit_code = 0
try:
    sys.argv = ["rk_count.py", "--source", "unused", "--model", "fixture_16x16",
                "--serial", "none", "--decoder", "opencv", "--events", "--quiet"]
    rk_count.main()
except SystemExit as exc:
    exit_code = int(exc.code or 0)
except BaseException as exc:  # report unexpected harness/application exceptions to the outer test
    print(f"HARNESS_EXCEPTION {type(exc).__name__}: {exc}", flush=True)
    exit_code = 99

record = {"helper_exit": exit_code, "children_alive_before_helper_exit": [p.pid for p in mp.active_children() if p.is_alive()]}
for suffix, key in ((".free_slots", "free_slots_initial"), (".qmax", "q_out_maxsize")):
    if Path(marker + suffix).exists():
        record[key] = int(Path(marker + suffix).read_text())
print(json.dumps(record), flush=True)
raise SystemExit(exit_code)
