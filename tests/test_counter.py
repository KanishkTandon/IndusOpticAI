"""Counter regression tests, no NPU needed: replays the detector's recorded boxes for sample/sample_h264.mp4
(tests/data/sample_boxes.npz, recorded on the RK3566 with the production model) through BagCounter.

  python tests/test_counter.py
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from packet_counter.counter import BagCounter, CountConfig  # noqa: E402

DATA = np.load(ROOT / "tests" / "data" / "sample_boxes.npz")
N, FPS, H = int(DATA["n"]), float(DATA["fps"]), int(DATA["h"])
FRAMES = [DATA[f"f{i}"] for i in range(N)]


def run(frames=FRAMES, step=1, counter=None):
    c = counter or BagCounter(CountConfig(), fps=FPS)
    rows = []
    for i in range(0, len(frames), step):
        c.update(i, frames[i], H)
        rows += c.finished(i)
    rows += c.finished(len(frames) - 1, flush=True)
    return rows, c


def summary(rows):
    return [(r["packet_count"], r["status"]) for r in rows]


def bag_frames(rows_ref, k):
    """Frames in which the k-th bag (0-based) was fully in view, from a reference run."""
    r = rows_ref[k]
    last_full = r["decided_frame"] - CountConfig().exit_frames
    return last_full - r["frames_counted"] + 1, last_full + 1


def mask(frames, f0, f1, keep):
    out = list(frames)
    for i in range(f0, f1):
        out[i] = frames[i][keep(frames[i])]
    return out


def test_sample():
    rows, _ = run()
    assert summary(rows) == [(30, "OK")] * 9, summary(rows)
    return rows


def test_dropped_frames():  # catching up with a live stream: every 2nd / 3rd frame only
    for step in (2, 3):
        rows, _ = run(step=step)
        assert len(rows) == 9 and all(s == "OK" for _, s in summary(rows)), (step, summary(rows))


def test_bag_hidden(ref):
    """Bag 5 disappears completely for 0.85 s while fully in view (a hand over the camera) and is fully visible
    again afterwards: still one bag, still 30 (before: counted twice)."""
    f0, f1 = bag_frames(ref, 4)
    frames = mask(FRAMES, f0 + 8, f0 + 33, lambda b: np.zeros(len(b), bool))
    rows, _ = run(frames)
    assert summary(rows) == [(30, "OK")] * 9, summary(rows)


def test_bag_split_by_arm(ref):
    """An arm hides one row of bag 6 for 0.5 s, leaving an empty band: no extra bag, no reject."""
    f0, f1 = bag_frames(ref, 5)
    mid = (f0 + f1) // 2

    def keep(b):
        ys = (b[:, 1] + b[:, 3]) / 2
        bag = ys[(ys > np.percentile(ys, 5))]
        band = np.median(bag)
        return np.abs(ys - band) > 60  # drop the packets of the middle row(s)
    frames = mask(FRAMES, mid, mid + 15, keep)
    rows, c = run(frames)
    assert len(rows) == 9, summary(rows)
    assert all(s == "OK" for _, s in summary(rows)), summary(rows)


def test_two_bags_touching():
    """Two bags with almost no gap between them (once the normal bag height is known) are split again."""
    c = BagCounter(CountConfig(), fps=FPS)
    c.bag_heights.extend([900.0] * 5)
    rng = np.random.default_rng(0)

    def bag(y0):
        b = []
        for r in range(10):
            for col in range(3):
                x, y = 60 + col * 200, y0 + r * 90
                b.append([x, y, x + 190, y + 88])
        return np.array(b, np.float32) + rng.normal(0, 2, (30, 4)).astype(np.float32)
    boxes = np.concatenate([bag(0), bag(930)])  # 30 px apart: closer than the 40 px gap rule
    from packet_counter.counter import group_into_bags
    groups = c._regroup(boxes, group_into_bags(boxes, c.cfg.gap))
    assert sorted(len(g) for g in groups) == [30, 30], [len(g) for g in groups]


def test_memory_constant():
    """Decided bags are forgotten: replaying the sample 20 times leaves no per-bag state behind."""
    c = BagCounter(CountConfig(), fps=FPS)
    t0 = time.perf_counter()
    total = 0
    for loop in range(20):
        for i in range(N):
            fi = loop * N + i
            c.update(fi, FRAMES[i], H)
            total += len(c.finished(fi))
    assert total == 160, total  # 8 per loop: the first and last bag of the clip meet at the loop point (as in the 8 h run)
    state = len(c.counts) + len(c.first_seen) + len(c.last_full) + len(c.heights) + len(c.decided)
    assert state <= 6, state
    return time.perf_counter() - t0


if __name__ == "__main__":
    ref = test_sample()
    print("sample: 9 x 30 OK")
    test_dropped_frames(); print("every 2nd / 3rd frame: 9 x 30 OK")
    test_bag_hidden(ref); print("bag hidden 0.85 s: still 9 x 30 OK")
    test_bag_split_by_arm(ref); print("bag split by an empty band: no extra bag, 9 x 30 OK")
    test_two_bags_touching(); print("two touching bags: split into 30 + 30")
    dt = test_memory_constant(); print(f"20 loops of the sample (160 bags): no state left behind ({dt:.1f} s)")
    print("all passed")
