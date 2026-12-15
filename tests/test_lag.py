"""LagMeter tests (no board needed): a startup burst or a constant delay must not look like lag; a real backlog must.

  python tests/test_lag.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rk_count import LagMeter  # noqa: E402

FPS = 30.0


def simulate(arrival):
    """arrival(i) -> wall time frame i arrives (frame i has time stamp i / FPS). Returns lag per frame."""
    now = [0.0]
    m = LagMeter(clock=lambda: now[0])
    out = []
    for i in range(int(120 * FPS)):
        now[0] = arrival(i)
        out.append(m(i / FPS))
    return out


def test_startup_burst():
    # the first 2 s of video arrive at once, then frames come in real time, 0.6 s after the burst
    lag = simulate(lambda i: 0.6 + i / FPS if i >= 60 else 0.6 + i / FPS * 0.01)
    assert max(lag[int(5 * FPS):]) < 0.05, max(lag[int(5 * FPS):])


def test_constant_offset_fades():
    # one early frame sets the reference 0.6 s below the normal delay (the case seen on the live line)
    lag = simulate(lambda i: (0.2 if i == 100 else 0.8) + i / FPS)
    assert lag[int(10 * FPS)] > 0.3                       # visible at first
    assert max(lag[int(45 * FPS):]) < 0.05, max(lag[int(45 * FPS):])  # gone after about 30 s


def test_jitter_stays_low():
    import random
    random.seed(1)
    lag = simulate(lambda i: i / FPS + random.uniform(0, 0.3))
    assert max(lag[int(5 * FPS):]) < 0.35, max(lag[int(5 * FPS):])


def test_backlog_is_seen():
    # processing at 27 fps instead of 30: the backlog grows by 0.1 s per second
    lag = simulate(lambda i: i / 27.0)
    assert lag[int(20 * FPS)] > 1.0, lag[int(20 * FPS)]  # over the catch-up threshold within 20 s of video


if __name__ == "__main__":
    for f in (test_startup_burst, test_constant_offset_fades, test_jitter_stays_low, test_backlog_is_seen):
        f()
        print(f.__name__, "ok")
    print("all passed")
