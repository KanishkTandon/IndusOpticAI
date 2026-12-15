"""1Packet counter for the RK3566 board: YOLOX on the NPU + bag counting + RS232 result pulses.

Three processes run at the same time (separate processes, so Python's GIL never makes one wait for another):
  [reader]  decode frame + letterbox into a shared-memory ring of input buffers
  [main]    YOLOX inference on the NPU
  [post]    boxes + NMS -> bag grouping/tracking/voting -> RS232 pulse per finished bag

Each bag is decided as soon as it starts to leave the view. OK (exactly --expected packets and the frames
agree) pulses the OK line; CHECK / SHORT / OVER pulses the reject line.

  python3 rk_count.py --source sample/sample_h264.mp4                     # video file
  python3 rk_count.py --source rtsp://user:pass@192.168.3.150/stream      # IP camera
  python3 rk_count.py --source 0                                          # USB camera
  python3 rk_count.py --rs232-test                                        # pulse OK then reject, 3x

For the web UI (ui/server.js): --events prints one JSON object per line (start / stats / bag / done), and
--view-fd N writes annotated JPEG frames (4-byte big-endian length + JPEG) to file descriptor N.
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import os
import queue
import signal
import struct
import threading
import time
from multiprocessing import shared_memory
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DEFAULT_MODEL = HERE / "models" / "rknn" / "packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn"
N_SLOTS = 6  # input buffers in shared memory


def open_source(src: str):
    import cv2
    cap = cv2.VideoCapture(int(src) if src.isdigit() else src)
    if not cap.isOpened():
        raise SystemExit(f"cannot open video source {src}")
    return cap, cap.get(cv2.CAP_PROP_FPS) or 30.0


def pin(args, role: str):
    """Restrict this process to the CPU cores given for its role in --cpus, e.g. 'npu:3 reader:0-2 post:0-2'."""
    import os
    for part in (args.cpus or "").split():
        name, _, cores = part.partition(":")
        if name == role:
            cpus = set()
            for c in cores.split(","):
                a, _, b = c.partition("-")
                cpus.update(range(int(a), int(b or a) + 1))
            os.sched_setaffinity(0, cpus)
    if role == "npu" and args.npu_nice:
        os.nice(args.npu_nice)


def pyav_frames(src: str):
    """Yield (yuv420p array, h, w) with PyAV (FFmpeg): files, RTSP/HTTP streams, or /dev/videoN."""
    import av
    opts = {"rtsp_transport": "tcp", "fflags": "nobuffer"} if src.startswith("rtsp") else {}
    network = "://" in src
    c = av.open(src, format="v4l2" if src.startswith("/dev/video") else None, options=opts,
                timeout=(10, 10) if network else None)  # network sources: give up after 10 s without data
    s = c.streams.video[0]
    s.codec_context.thread_type = "AUTO"  # frame threads: decoding is spread over the cores
    fps = float(s.average_rate or s.guessed_rate or 30)

    def gen():
        try:
            for f in c.decode(s):
                if f.format.name != "yuv420p":
                    f = f.reformat(format="yuv420p")
                yield f.to_ndarray(), f.height, f.width
        finally:
            c.close()
    return gen(), fps


def reader_proc_pyav(args, shm, H, W, free_slots, q_in, info):
    """PyAV decode -> YUV letterbox into shared memory (faster than OpenCV's full-frame BGR conversion)."""
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    import cv2

    from packet_counter.rk_yolox import Letterbox
    pin(args, "reader")
    cv2.setNumThreads(args.cv_threads)
    lb = Letterbox(H, W, np.ndarray((N_SLOTS, H, W, 3), np.uint8, buffer=shm.buf))
    try:
        frames, fps = pyav_frames(args.source)
    except Exception as e:  # unreachable camera, bad link, unreadable file
        info.put(("error", f"cannot open the video source: {e}"))
        return
    info.put(fps)
    pace = args.realtime and "://" not in args.source and not args.source.startswith("/dev/video")
    i, busy, t_start = 0, 0.0, time.perf_counter()
    while not (args.max_frames and i >= args.max_frames):
        k = free_slots.get()
        if pace:  # files: play at the video's own speed (streams and cameras are already real time)
            wait = t_start + i / fps - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        s = time.perf_counter()
        try:
            item = next(frames, None)
        except Exception as e:  # stream dropped / timed out
            print(f"video source ended with an error: {e}", flush=True)
            item = None
        if item is None:
            break
        yuv, h, w = item
        lb.into_i420(yuv, h, w, k)
        busy += time.perf_counter() - s
        q_in.put((i, k, (h, w), time.perf_counter()))
        i += 1
    q_in.put(None)
    info.put(("reader", busy, i))


def reader_proc(args, shm, H, W, free_slots, q_in, info):
    """(Forked, so it shares `shm` with the parent.) Decode + letterbox into shared memory; send (frame index, slot, frame size, time) to the NPU process."""
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    import cv2

    from packet_counter.rk_yolox import Letterbox
    pin(args, "reader")
    cv2.setNumThreads(args.cv_threads)
    lb = Letterbox(H, W, np.ndarray((N_SLOTS, H, W, 3), np.uint8, buffer=shm.buf))
    try:
        cap, fps = open_source(args.source)
    except SystemExit as e:
        info.put(("error", str(e)))
        return
    info.put(fps)
    i, busy = 0, 0.0
    while not (args.max_frames and i >= args.max_frames):
        k = free_slots.get()
        s = time.perf_counter()
        ok, frame = cap.read()
        if not ok:
            break
        lb.into(frame, k)
        busy += time.perf_counter() - s
        q_in.put((i, k, frame.shape[:2], time.perf_counter()))
        i += 1
    q_in.put(None)
    info.put(("reader", busy, i))
    cap.release()


class ViewWriter:
    """Sends JPEG frames to the UI on a file descriptor from its own thread; keeps only the newest frame,
    so a slow or absent viewer never holds up counting."""

    def __init__(self, fd: int):
        self.f = os.fdopen(fd, "wb", buffering=0)
        self.q: queue.Queue = queue.Queue(maxsize=1)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def put(self, jpg: bytes):
        try:
            self.q.put_nowait(jpg)
        except queue.Full:
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            self.q.put_nowait(jpg)

    def _run(self):
        while (b := self.q.get()) is not None:
            try:
                self.f.write(struct.pack(">I", len(b)) + b)
            except OSError:  # viewer gone
                return


def render_view(slot, hw, H, W, boxes, bags, counter, scale=2):
    """Annotated view of one frame: the model's input image (enlarged), packet boxes and a label per bag."""
    import cv2

    from packet_counter.counter import verdict
    from packet_counter.rk_yolox import letterbox_ratio
    r = letterbox_ratio(hw, (H, W))
    nh, nw = min(H, int(hw[0] * r)), min(W, int(hw[1] * r))
    vis = cv2.resize(slot[:nh, :nw], (nw * scale, nh * scale), interpolation=cv2.INTER_LINEAR)
    k = r * scale
    for tid, g, bb, full in bags:
        if counter.counts[tid]:
            final, status, _ = verdict(counter.counts[tid], counter.cfg)
            good = status == "OK" and final == counter.cfg.expected
            col = (80, 200, 80) if good else (60, 60, 235)  # BGR: green / red
            text = f"Bag {tid}: {final}"
        else:
            col, text = (200, 200, 200), f"Bag {tid}: {len(g)}..."
        for i in g:
            x1, y1, x2, y2 = (boxes[i] * k).astype(int)
            cv2.rectangle(vis, (x1, y1), (x2, y2), col, 1)
        x1, y1, x2, y2 = (bb * k).astype(int)
        cv2.rectangle(vis, (x1 - 4, y1 - 4), (x2 + 4, y2 + 4), col, 2 if full else 1)
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        ty = int(np.clip(y1 + th + 8, th + 8, vis.shape[0] - 6))
        cv2.rectangle(vis, (6, ty - th - 6), (14 + tw, ty + 6), (0, 0, 0), -1)
        cv2.putText(vis, text, (10, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2, cv2.LINE_AA)
    ok, jpg = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return jpg.tobytes() if ok else None


def emit(obj: dict):
    """One JSON event per line on stdout (for the UI)."""
    print(json.dumps(obj, default=str), flush=True)


def post_proc(args, H, W, fps, q_out, info):
    """Boxes -> bag counting -> RS232 pulses + CSV, per finished bag."""
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    pin(args, "post")
    from packet_counter.counter import BagCounter, CountConfig
    from packet_counter.rk_yolox import YOLOXDecoder
    from packet_counter.rs232 import PulseOutput

    out = PulseOutput(args.serial, args.ok_pin, args.reject_pin, args.ok_ms, args.reject_ms, args.gap_ms,
                      dry_run=args.serial == "none", invert_pins=args.invert_pins)
    decode = YOLOXDecoder(H, W)
    cfg = CountConfig(expected=args.expected, conf=args.conf)
    counter = BagCounter(cfg, fps=fps)
    Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
    f_csv = open(args.csv, "w", newline="")
    w_csv = csv.DictWriter(f_csv, ["bag_id", "time_s", "decided_frame", "packet_count", "agreement",
                                   "frames_counted", "status", "pulse", "latency_ms"])
    w_csv.writeheader()
    rows, busy, last = [], 0.0, 0
    view = ViewWriter(args.view_fd) if args.view_fd else None
    if args.events:
        emit({"type": "start", "source": args.source, "fps": fps, "expected": cfg.expected,
              "serial": out.port or args.serial, "ok_pin": out.pins["ok"], "reject_pin": out.pins["reject"]})
    t_stats, n_stats = time.perf_counter(), 0

    def report(found, t_frame):
        for r in found:
            r["pulse"] = out.send_result(r["status"], r["packet_count"], cfg.expected)
            r["latency_ms"] = round((time.perf_counter() - t_frame) * 1000, 1)  # frame read -> pulse queued
            rows.append(r)
            w_csv.writerow(r)
            f_csv.flush()
            if args.events:
                emit({"type": "bag", **r})
            elif not args.quiet:
                print(f"bag {r['bag_id']:>4}  {r['packet_count']:>3} packets  {r['status']:5s}  "
                      f"agreement {r['agreement']:.2f}  -> {r['pulse'].upper()} pulse (pin {out.pins[r['pulse']]})",
                      flush=True)

    while (item := q_out.get()) is not None:
        i, outs, hw, t_frame, slot = item
        s = time.perf_counter()
        boxes, _ = decode(outs, hw, cfg.conf)
        bags = counter.update(i, boxes, hw[0])
        found = counter.finished(i)
        busy += time.perf_counter() - s
        report(found, t_frame)
        last = i
        if view is not None and slot is not None:
            jpg = render_view(slot, hw, H, W, boxes, bags, counter)
            if jpg:
                view.put(jpg)
        n_stats += 1
        if args.events and time.perf_counter() - t_stats >= 0.5:
            now = time.perf_counter()
            emit({"type": "stats", "frame": i, "fps": round(n_stats / (now - t_stats), 1),
                  "packets_visible": int(len(boxes)), "bags_visible": len(bags), "pulse_errors": out.errors})
            t_stats, n_stats = now, 0
    report(counter.finished(last, flush=True), time.perf_counter())
    out.close()
    f_csv.close()
    if args.events:
        ok = sum(r["pulse"] == "ok" for r in rows)
        emit({"type": "done", "frames": last + 1, "bags": len(rows), "ok": ok, "reject": len(rows) - ok,
              "pulses_sent": len(out.log), "pulse_errors": out.errors, "csv": args.csv})
    info.put(("post", busy, rows, len(out.log), out.pins, out.errors, out.port))


def rs232_test(args):
    from packet_counter.rs232 import PulseOutput
    out = PulseOutput(args.serial, args.ok_pin, args.reject_pin, args.ok_ms, args.reject_ms, args.gap_ms,
                      dry_run=args.serial == "none", invert_pins=args.invert_pins)
    print("port:", out.port or "NOT FOUND", "| line states before:", out.status())
    for _ in range(3):
        for kind in ("ok", "reject"):
            print(f"  pulse {kind:6s} on pin {out.pins[kind]} for {out.pulse_s[kind] * 1000:.0f} ms", flush=True)
            out.pulse(kind)
            time.sleep(out.pulse_s[kind] + out.gap_s + args.test_pause)
    print("line states after:", out.status())
    out.close()
    print("done; pulses sent:", len(out.log), "| failed:", out.errors)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default=str(HERE / "sample" / "sample_h264.mp4"))
    ap.add_argument("--model", default=str(DEFAULT_MODEL))
    ap.add_argument("--conf", type=float, default=0.45)
    ap.add_argument("--expected", type=int, default=30)
    ap.add_argument("--serial", default="auto", help="RS232 port, 'auto' = first USB serial port, 'none' = dry run")
    ap.add_argument("--ok-pin", type=int, default=7, help="OK (green) output: 7 = RTS, 4 = DTR")
    ap.add_argument("--reject-pin", type=int, default=4, help="reject (red) output: 4 = DTR, 7 = RTS")
    ap.add_argument("--ok-ms", type=int, default=100, help="OK (green) pulse length")
    ap.add_argument("--reject-ms", type=int, default=1200, help="reject (red) pulse length")
    ap.add_argument("--gap-ms", type=int, default=200, help="minimum gap between two pulses")
    ap.add_argument("--invert-pins", type=lambda s: tuple(int(x) for x in s.split(",") if x), default=(),
                    help="pins that rest ON and switch OFF for a pulse, e.g. '4' or '4,7' (depends on the wiring)")
    ap.add_argument("--rs232-test", action="store_true", help="only pulse OK then reject 3 times, then exit")
    ap.add_argument("--test-pause", type=float, default=0.7, help="--rs232-test: extra pause after each pulse (s)")
    ap.add_argument("--csv", default=str(HERE / "results" / "rk_bags.csv"))
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--cv-threads", type=int, default=2, help="OpenCV threads in the reader process")
    ap.add_argument("--quiet", action="store_true", help="do not print every bag")
    ap.add_argument("--cpus", default="",
                    help="optional CPU pinning, e.g. 'npu:3 reader:0-2 post:0-2' (measured: no gain on the RK3566)")
    ap.add_argument("--npu-nice", type=int, default=0, help="nice value for the NPU process (negative = higher priority)")
    ap.add_argument("--events", action="store_true", help="print JSON events (start / stats / bag / done) for the UI")
    ap.add_argument("--view-fd", type=int, default=0, help="write annotated JPEG frames to this file descriptor")
    ap.add_argument("--view-fps", type=float, default=15, help="annotated frames per second for --view-fd")
    ap.add_argument("--realtime", action="store_true", help="play video files at their own speed (for watching)")
    ap.add_argument("--decoder", choices=["pyav", "opencv"], default="pyav",
                    help="pyav: shrink in YUV before colour conversion (faster); opencv: cv2.VideoCapture")
    args = ap.parse_args()
    if args.rs232_test:
        return rs232_test(args)

    from packet_counter.rk_yolox import input_size_from_name
    H, W = input_size_from_name(args.model)
    ctx = mp.get_context("fork")

    def on_term(*_):  # stop cleanly on SIGTERM (the UI's Stop button), so shared memory is released
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_term)
    shm = shared_memory.SharedMemory(create=True, size=N_SLOTS * H * W * 3)
    reader = post = det = None
    try:
        free_slots, q_in, q_out, info = ctx.Queue(), ctx.Queue(), ctx.Queue(maxsize=4), ctx.Queue()
        for k in range(N_SLOTS):
            free_slots.put(k)
        # start the children before the NPU runtime is created in this process
        reader = ctx.Process(target=reader_proc_pyav if args.decoder == "pyav" else reader_proc, args=(args, shm, H, W, free_slots, q_in, info), daemon=True)
        reader.start()
        fps = info.get()
        if isinstance(fps, tuple) and fps[0] == "error":
            if args.events:
                emit({"type": "error", "message": fps[1]})
            print(fps[1], flush=True)
            reader.join()
            raise SystemExit(2)
        post = ctx.Process(target=post_proc, args=(args, H, W, fps, q_out, info), daemon=True)
        post.start()

        from packet_counter.rk_yolox import RKYOLOX
        pin(args, "npu")
        det = RKYOLOX(args.model)
        inputs = np.ndarray((N_SLOTS, H, W, 3), np.uint8, buffer=shm.buf)
        t0, n, npu = None, 0, 0.0
        view_every, t_view = 1 / max(args.view_fps, 0.1), 0.0
        try:
            while (item := q_in.get()) is not None:
                i, k, hw, t_frame = item
                t0 = t0 or time.perf_counter()
                s = time.perf_counter()
                outs = det.infer(inputs[k: k + 1])
                npu += time.perf_counter() - s
                slot = None
                if args.view_fd and s - t_view >= view_every:
                    slot, t_view = inputs[k].copy(), s
                free_slots.put(k)
                q_out.put((i, outs, hw, t_frame, slot))
                n += 1
        except KeyboardInterrupt:
            raise
        q_out.put(None)
        stats = {}
        for _ in range(2):
            m = info.get()
            stats[m[0]] = m
        post.join()
        reader.join()
        wall = time.perf_counter() - (t0 or time.perf_counter())
        det.release()
        del inputs
    except KeyboardInterrupt:  # Stop: end the children, release the NPU, report
        inputs = None  # drop the view of shared memory before it is closed
        for p in (reader, post):
            if p is not None and p.is_alive():
                p.terminate()
        if det is not None:
            det.release()
        if args.events:
            emit({"type": "stopped"})
        return
    finally:
        shm.close()
        shm.unlink()

    _, rbusy, _ = stats["reader"]
    if n == 0:  # the source opened but gave no frames (bad file, stream refused or dropped)
        msg = "no video frames could be read from the source (see the log for the reason)"
        if args.events:
            emit({"type": "error", "message": msg})
        print(msg, flush=True)
        raise SystemExit(3)
    _, pbusy, rows, pulses, pins, perr, port = stats["post"]
    ok = sum(r["pulse"] == "ok" for r in rows)
    print(f"\n{n} frames in {wall:.1f} s = {n / max(wall, 1e-9):.1f} fps | busy per frame: reader {rbusy / max(n, 1) * 1000:.1f} ms, "
          f"npu {npu / max(n, 1) * 1000:.1f} ms, post {pbusy / max(n, 1) * 1000:.1f} ms")
    print(f"{len(rows)} bags: {ok} OK pulses (pin {pins['ok']}), {len(rows) - ok} reject pulses (pin {pins['reject']}) | "
          f"{pulses} pulses sent on {port or args.serial}" + (f", {perr} FAILED" if perr else "")
          + f" | model {Path(args.model).stem} | csv {args.csv}")


if __name__ == "__main__":
    main()
