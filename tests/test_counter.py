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


def close_camera_frames(n_bags=8, frame_h=500, v=6.0, gap=90, pitch=43, ph=40, keep=0.6):
    """Synthetic boxes for a camera so close that a bag (3 x 10 packets, moving down) nearly fills the frame, as in
    a phone video. A packet cut by the frame edge is only detected while `keep` of it is in view (every 7th frame
    `0.85`, like a detector that flickers), so a bag entering at the top shows no packets at its top edge."""
    bag_h = 9 * pitch + ph
    frames = []
    for fi in range(int((n_bags * (bag_h + gap) + frame_h) / v)):
        need = (0.85 if fi % 7 == 0 else keep) * ph
        boxes = [(x, max(y1, 0), x + 70, min(y1 + ph, frame_h))
                 for k in range(n_bags) for r in range(10)
                 for y1 in [fi * v - bag_h - k * (bag_h + gap) + r * pitch]
                 if min(y1 + ph, frame_h) - max(y1, 0) >= need for x in (20, 95, 170)]
        frames.append(np.array(boxes, np.float32).reshape(-1, 4))
    return frames, frame_h


def test_close_camera():
    """A bag that has only partly come in must not be decided (the 7th bag of a phone video was rejected as 12
    packets that way), and the end of one bag must not be joined to the start of the next."""
    cases = [dict(v=6.0), dict(v=4.0), dict(v=6.0, keep=0.75),
             dict(frame_h=870, pitch=80, ph=75, v=4.0, gap=60)]  # bag 92% of the frame height, like the phone video
    for kw in cases:
        frames, h = close_camera_frames(**kw)
        c = BagCounter(CountConfig(), fps=60)
        rows = []
        for i, b in enumerate(frames):
            c.update(i, b, h)
            rows += c.finished(i)
        rows += c.finished(len(frames) - 1, flush=True)
        assert summary(rows) == [(30, "OK")] * 8, (kw, summary(rows))
        assert [r["bag_id"] for r in rows] == list(range(1, 9)), (kw, [r["bag_id"] for r in rows])


def moved_camera_frames(s=0.7, scale_after=3, n_bags=9, frame_h=900, v=4.0, gap=120, keep=0.6):
    """Bags of 3 x 10 packets moving down; from bag `scale_after` on they are `s` times the size (the camera was
    moved further away or closer)."""
    sizes = [1.0 if k < scale_after else s for k in range(n_bags)]
    bag_h = [(9 * 43 + 40) * z for z in sizes]
    starts = np.cumsum([0] + [h + gap for h in bag_h[:-1]])
    frames = []
    for fi in range(int((starts[-1] + bag_h[-1] + frame_h) / v)):
        boxes = []
        for k, z in enumerate(sizes):
            for r in range(10):
                y1 = fi * v - bag_h[k] - starts[k] + r * 43 * z
                a, b = max(y1, 0), min(y1 + 40 * z, frame_h)
                if b - a >= keep * 40 * z:
                    boxes += [(x * z, a, (x + 70) * z, b) for x in (20, 95, 170)]
        frames.append(np.array(boxes, np.float32).reshape(-1, 4))
    return frames, frame_h


def replay(frames, h, fps=60, cfg=None):
    c = BagCounter(cfg or CountConfig(), fps=fps)
    rows = []
    for i, b in enumerate(frames):
        c.update(i, b, h)
        rows += c.finished(i)
    return rows + c.finished(len(frames) - 1, flush=True)


def test_camera_moved():
    """The normal bag height is learned from the first bags; if the camera is then moved, bags must still be
    counted (with the height rule applied everywhere, bags 30% smaller were never 'fully visible' and passed
    with no result at all)."""
    for s in (0.7, 0.85, 1.3):
        rows = replay(*moved_camera_frames(s=s))
        assert summary(rows) == [(30, "OK")] * 9, (s, summary(rows))
        assert [r["bag_id"] for r in rows] == list(range(1, 10))


def test_belt_direction_glitch(ref):
    """A wrong belt speed for a moment (a mismatched track) must not make a leaving bag look like an arriving one:
    its counts would be dropped and it would pass with no result."""
    for k in range(len(ref)):
        end = ref[k]["decided_frame"]
        c = BagCounter(CountConfig(), fps=FPS)
        upd = c.tracker.update

        def update(boxes, fi, upd=upd, t=c.tracker, end=end):
            ids = upd(boxes, fi)
            if end - 20 <= fi <= end:
                t.v[1] = -3.0  # the belt seems to run backwards for 20 frames while the bag leaves
            return ids
        c.tracker.update = update
        rows, _ = run(counter=c)
        assert summary(rows) == [(30, "OK")] * 9, (k, summary(rows))


def test_never_fully_seen():
    """A bag that is never fully in view (here: the edge margin is bigger than the frame allows) still gets a
    result, CHECK, when it has gone, so it can never pass without one. (The 9th bag is still in view when the
    video ends; a bag still in view when counting stops gets no result, so Stop never flashes the red lamp.)"""
    rows, _ = run(counter=BagCounter(CountConfig(edge=400), fps=FPS))
    assert len(rows) == 8 and all(r["status"] == "CHECK" and r.get("unseen") for r in rows), summary(rows)
    assert [r["bag_id"] for r in rows] == list(range(1, 9))


if __name__ == "__main__":
    ref = test_sample()
    print("sample: 9 x 30 OK")
    test_dropped_frames(); print("every 2nd / 3rd frame: 9 x 30 OK")
    test_bag_hidden(ref); print("bag hidden 0.85 s: still 9 x 30 OK")
    test_bag_split_by_arm(ref); print("bag split by an empty band: no extra bag, 9 x 30 OK")
    test_two_bags_touching(); print("two touching bags: split into 30 + 30")
    test_close_camera(); print("close camera (bag fills the frame), 4 cases: 8 x 30 OK, no extra bag numbers")
    test_camera_moved(); print("camera moved after 3 bags (bags 0.7x, 0.85x, 1.3x the size): 9 x 30 OK")
    test_belt_direction_glitch(ref); print("belt speed wrong for 20 frames while each bag leaves: 9 x 30 OK")
    test_never_fully_seen(); print("bags never fully in view: a CHECK for each one that passed, none without a result")
    dt = test_memory_constant(); print(f"20 loops of the sample (160 bags): no state left behind ({dt:.1f} s)")
    print("all passed")
