"""Audit F-017: a worker process (reader or post) that dies must not leave the counter waiting forever.

rk_count.py's main process reads from and writes to its workers through qget() / qput(), which check every
0.5 s whether the worker on the other side is still alive and raise ChildDied when it is not (the counter then
exits with code 5 and the UI restarts a stream run). No model, video or board needed.

  python tests/test_supervision.py
"""
import multiprocessing as mp
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rk_count  # noqa: E402

LIMIT_S = 2.0  # time allowed to notice a dead worker


def _exit_at_once():
    pass


def _send_then_exit(q):
    q.put("last words")


def _hang():
    time.sleep(60)


def _ctx():
    return mp.get_context("spawn")  # the same on Windows and Linux; the board uses fork, which only starts faster


def test_get_from_dead_worker_raises():
    ctx = _ctx()
    q = ctx.Queue()
    p = ctx.Process(target=_exit_at_once, name="reader")
    p.start()
    t0 = time.monotonic()
    try:
        rk_count.qget(q, p)
        raise AssertionError("qget returned although nothing was sent")
    except rk_count.ChildDied as e:
        assert str(e) == "reader", e
    assert time.monotonic() - t0 < LIMIT_S + 2, time.monotonic() - t0  # + process start-up


def test_get_keeps_what_the_worker_sent_before_dying():
    ctx = _ctx()
    q = ctx.Queue()
    p = ctx.Process(target=_send_then_exit, args=(q,), name="reader")
    p.start()
    p.join()
    assert rk_count.qget(q, p) == "last words"


def test_put_to_dead_consumer_raises():
    ctx = _ctx()
    q = ctx.Queue(maxsize=1)
    q.put("fills the queue")
    p = ctx.Process(target=_exit_at_once, name="post")
    p.start()
    p.join()
    t0 = time.monotonic()
    try:
        rk_count.qput(q, "one more", p)
        raise AssertionError("qput returned although the queue is full and its consumer is gone")
    except rk_count.ChildDied as e:
        assert str(e) == "post", e
    assert time.monotonic() - t0 < LIMIT_S, time.monotonic() - t0


def test_live_worker_is_waited_for():
    """A worker that is alive but slow is not mistaken for a dead one."""
    ctx = _ctx()
    q = ctx.Queue()
    p = ctx.Process(target=_hang, name="reader", daemon=True)
    p.start()
    import threading
    threading.Timer(1.5, lambda: q.put("late but fine")).start()
    assert rk_count.qget(q, p) == "late but fine"
    p.terminate()


if __name__ == "__main__":
    for f in (test_get_from_dead_worker_raises, test_get_keeps_what_the_worker_sent_before_dying,
              test_put_to_dead_consumer_raises, test_live_worker_is_waited_for):
        f()
        print(f.__name__, "ok")
    print("all passed")
