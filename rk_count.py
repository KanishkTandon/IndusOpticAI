"""Packet counter for the RK3566 board: YOLOX on the NPU + bag counting + RS232 result pulses.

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
--view-fd N writes annotated JPEG frames (4-byte big-endian length + JPEG) to file descriptor N. The frames are
only drawn while someone watches: SIGUSR1 = a viewer connected, SIGUSR2 = no viewers.

Live sources (streams, cameras) are checked for lag: how far the newest decoded frame is behind real time. When
it falls behind by more than 1 s, every other frame is skipped until it has caught up; if it is still more than
--max-lag seconds behind, the run ends with exit code 4 so the UI can reconnect with an empty buffer.
"""
from __future__ import annotations

import argparse
import csv
import itertools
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
SHM_PREFIX = "pktcnt_"  # shared memory name: pktcnt_<pid of the main process>


def remove_stale_shm():
    """Shared memory of runs that were killed outright (SIGKILL) is never released (it would stay in RAM until a
    reboot): remove the segments whose process no longer exists."""
    import glob
    for f in glob.glob(f"/dev/shm/{SHM_PREFIX}*"):
        try:
            os.kill(int(f.rsplit("_", 1)[1]), 0)
        except ProcessLookupError:
            try:
                os.unlink(f)
            except OSError:
                pass
        except (ValueError, OSError):
            pass


def open_source(src: str):
    import cv2
    cap = cv2.VideoCapture(int(src) if src.isdigit() else src)
    if not cap.isOpened():
        raise SystemExit(f"cannot open video source {src}")
    return cap, cap.get(cv2.CAP_PROP_FPS) or 30.0


def die_with_parent(parent: int):
    """Child processes: end when the main process ends, even if it is killed outright (SIGKILL, out of memory).
    Otherwise a left-over post process would keep the RS232 port open and the next run could not pulse."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        return
    if os.getppid() != parent:  # the parent died before the line above
        os._exit(1)


def pin(args, role: str):
    """Restrict this process to the CPU cores given for its role in --cpus, e.g. 'npu:3 reader:0-2 post:0-2'."""
    if role != "npu":
        die_with_parent(args.main_pid)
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
                yield f.to_ndarray(), f.height, f.width, f.time
        finally:
            c.close()
    return gen(), fps


def mpp_available() -> bool:
    """GStreamer with Rockchip's hardware video decoder (gstreamer1.0-rockchip1 + librockchip-mpp1) installed?"""
    import shutil
    import subprocess
    if not shutil.which("gst-launch-1.0"):
        return False
    return subprocess.run(["gst-inspect-1.0", "mppvideodec"], capture_output=True).returncode == 0


def turn_code(mode: str, h: int, w: int):
    """OpenCV rotate code for a frame of size h x w, or None: --rotate auto turns landscape frames (w > h) upright
    (90 degrees clockwise); cw / ccw always turn; none never does."""
    import cv2
    if mode == "none" or mode == "auto" and w <= h:
        return None
    return cv2.ROTATE_90_COUNTERCLOCKWISE if mode == "ccw" else cv2.ROTATE_90_CLOCKWISE


def belt_area(s: str):
    """--belt 'left,right' in percent of the frame width -> (left, right) as fractions."""
    try:
        a, b = (float(x) / 100 for x in s.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("use two percentages, e.g. 25,78")
    if not 0 <= a < b <= 1:
        raise argparse.ArgumentTypeError("left must be smaller than right, both 0-100")
    return a, b


def mpp_frames(src: str, H: int, W: int, rotate: str = "none"):
    """Decode with the RK3566's video decoder (VPU, via GStreamer mppvideodec), which also scales the frame to the
    model's letterbox size and converts it to BGR in hardware (RGA): the CPU never touches full-size pixels.

    Returns (frame iterator, fps, (nh, nw), turn); the iterator yields (bgr (nh, nw, 3), h, w, None) with h, w the
    size of the original frame. turn: the rotate code (turn_code) the caller applies to each small frame, or None;
    when set, the frame is scaled for the turned letterbox so it fills the model input once turned.
    Files and RTSP streams with H.264 / H.265 only; raises ValueError for anything else."""
    import fcntl
    import subprocess

    import av

    from packet_counter.rk_yolox import letterbox_ratio
    rtsp = src.startswith("rtsp")
    if "://" in src and not rtsp or src.startswith("/dev/video"):
        raise ValueError("only files and RTSP streams")
    probe = av.open(src, options={"rtsp_transport": "tcp"} if rtsp else {}, timeout=(10, 10) if rtsp else None)
    try:
        s = probe.streams.video[0]
        codec, h, w = s.codec_context.name, s.codec_context.height, s.codec_context.width
        fps = float(s.average_rate or s.guessed_rate or 30)
    finally:
        probe.close()
    if codec not in ("h264", "hevc"):
        raise ValueError(f"codec {codec}")
    turn = turn_code(rotate, h, w)
    r = letterbox_ratio((h, w), (W, H) if turn is not None else (H, W))
    nh, nw = int(h * r) // 4 * 4, int(w * r) // 2 * 2  # the same size Letterbox.into_i420 uses
    c = "264" if codec == "h264" else "265"
    if rtsp:
        head = ["rtspsrc", f"location={src}", "protocols=tcp", "latency=100", "!", f"rtph{c}depay", "!", f"h{c}parse"]
        tail = ["!", "queue", "max-size-buffers=3", "leaky=downstream"]  # if counting falls behind, drop old frames
    else:
        head, tail = ["filesrc", f"location={src}", "!", "parsebin"], []
    # Frames go through a pipe of their own (not stdout: the RGA library prints its version there).
    rfd, wfd = os.pipe()
    cmd = ["gst-launch-1.0", "-q", *head, "!", "mppvideodec", f"width={nw}", f"height={nh}", "format=BGR",
           *tail, "!", "fdsink", f"fd={wfd}", "sync=false"]
    # end with this process (setpriv sets the parent-death signal; a preexec_fn is not safe once threads run here)
    import shutil
    if shutil.which("setpriv"):
        cmd = ["setpriv", "--pdeathsig", "KILL", "--", *cmd]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, pass_fds=(wfd,))
    os.close(wfd)
    try:
        fcntl.fcntl(rfd, 1031, 1 << 20)  # F_SETPIPE_SZ: 1 MB pipe, fewer wake-ups per frame
    except OSError:
        pass
    pipe = os.fdopen(rfd, "rb", buffering=0)
    stride = (nw * 3 + 3) // 4 * 4  # GStreamer pads each row of a raw RGB/BGR frame to a multiple of 4 bytes

    def gen():
        raw = np.empty((nh, stride), np.uint8)
        mv, size, n = memoryview(raw).cast("B"), nh * stride, 0
        frame = raw[:, : nw * 3].reshape(nh, nw, 3)
        try:
            while True:
                got = 0
                while got < size:
                    k = pipe.readinto(mv[got:])
                    if not k:
                        rc = proc.wait()
                        if n == 0:
                            raise RuntimeError(f"the hardware decoder gave no frames (gst-launch exit {rc})")
                        if rc != 0:  # crashed or lost the stream part way: not the end of the video
                            raise RuntimeError(f"the hardware decoder stopped after {n} frames (gst-launch exit {rc})")
                        return
                    got += k
                n += 1
                yield frame, h, w, None
        finally:
            proc.kill()
            proc.wait()
            pipe.close()
    return gen(), fps, (nh, nw), turn


class LagMeter:
    """How far behind real time the newest frame of a live source is (s).

    lag = (arrival time - frame time stamp) - reference, where the reference is the smallest such offset seen,
    i.e. the frame that arrived fastest. Frames of the first 3 s after connecting are not used for it (the
    server sends a burst then, which would make a normal stream look late). The reference rises by 0.02 s per
    second towards the current offset, so a constant offset (network delay, sender clock drift) fades out in
    about half a minute, while a real backlog keeps growing and stays visible. A jump in the time stamps
    (stream restarted, sender looping) starts again.
    """
    WARMUP_S, CREEP = 3.0, 0.02

    def __init__(self, clock=time.perf_counter):
        self.clock = clock
        self.ref, self.last_ts, self.last_now, self.t0 = None, None, None, None

    def __call__(self, ts) -> float:
        now = self.clock()
        if ts is None:
            return 0.0
        if self.last_ts is not None and not (-0.5 < ts - self.last_ts < 5.0):
            self.ref, self.t0 = None, None  # time stamps jumped: start again
        self.t0 = self.t0 if self.t0 is not None else now
        off = now - ts
        if self.ref is not None:
            self.ref = min(off, self.ref + (now - self.last_now) * self.CREEP) if off > self.ref else off
        elif now - self.t0 >= self.WARMUP_S:
            self.ref = off
        self.last_ts, self.last_now = ts, now
        return 0.0 if self.ref is None else off - self.ref


def reader_proc_pyav(args, shm, H, W, free_slots, q_in, info):
    """PyAV decode -> YUV letterbox into shared memory (faster than OpenCV's full-frame BGR conversion).

    Frames go to the NPU as (source frame index, slot, frame size, read time, lag s, frames skipped so far). The
    index counts every decoded frame, so bag timing stays right when frames are skipped to catch up.
    """
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    import cv2

    from packet_counter.rk_yolox import Letterbox
    pin(args, "reader")
    cv2.setNumThreads(args.cv_threads)
    lb = Letterbox(H, W, np.ndarray((N_SLOTS, H, W, 3), np.uint8, buffer=shm.buf))
    prescaled = None  # (nh, nw) when the hardware decoder delivers letterboxed BGR frames
    frames, turn = None, None
    if args.decoder in ("auto", "mpp") and mpp_available():
        try:
            frames, fps, prescaled, turn = mpp_frames(args.source, H, W, args.rotate)
            first = next(frames)  # fall back to software decoding if the hardware path cannot start
            frames = itertools.chain([first], frames)
            print(f"video decoder: hardware (Rockchip VPU), {first[2]}x{first[1]} -> {prescaled[1]}x{prescaled[0]}"
                  + (" (turned upright)" if turn is not None else ""), flush=True)
        except (ValueError, RuntimeError, OSError, StopIteration) as e:
            print(f"video decoder: hardware not used ({e}); using software decoding", flush=True)
            frames, prescaled, turn = None, None, None
        except Exception as e:  # unreachable camera, bad link, unreadable file
            info.put(("error", f"cannot open the video source: {e}"))
            return
    elif args.decoder == "mpp":
        print("video decoder: hardware decoder not installed; using software decoding", flush=True)
    if frames is None:
        try:
            frames, fps = pyav_frames(args.source)
        except Exception as e:  # unreachable camera, bad link, unreadable file
            info.put(("error", f"cannot open the video source: {e}"))
            return
    info.put(fps)
    live = "://" in args.source or args.source.startswith("/dev/video")
    pace = args.realtime and not live
    lag_of, catching_up, skipped, lag = LagMeter(), False, 0, 0.0
    i, busy, t_start, behind_since, error = 0, 0.0, time.perf_counter(), None, None
    # The hardware decoder gives no time stamps, so lag cannot be measured. Instead the reader never waits for
    # counting on a live source: a frame with no free buffer within one frame time is dropped (and counted in
    # `skipped`), so a backlog cannot build up.
    drop_when_busy = bool(prescaled) and live
    # --rotate: a turned frame is letterboxed for the turned shape (lb_t: W x H canvas), then turned into the slot;
    # only the small image is turned, so it costs next to nothing
    lb_t, told = Letterbox(W, H, np.empty((1, W, H, 3), np.uint8)), None
    slot_wait = 1.0 / max(fps, 1.0)
    while not (args.max_frames and i >= args.max_frames):
        if pace:  # files: play at the video's own speed (streams and cameras are already real time)
            wait = t_start + i / fps - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        s = time.perf_counter()
        try:
            item = next(frames, None)
        except Exception as e:  # stream dropped / timed out / decoder crashed
            print(f"video source ended with an error: {e}", flush=True)
            item, error = None, str(e)
        if item is None:
            break
        yuv, h, w, ts = item
        if live:
            lag = lag_of(ts)
            if lag > args.max_lag:
                behind_since = behind_since or s
                if s - behind_since > 3:  # persistently far behind: give up so the UI reconnects with no backlog
                    print(f"stream is {lag:.1f} s behind real time; ending the run to reconnect", flush=True)
                    info.put(("lagging", lag))
                    break
            else:
                behind_since = None
            if lag > 1.0:
                catching_up = True
            elif lag < 0.3:
                catching_up = False
            if catching_up and i % 2:  # behind: skip every other frame until caught up
                skipped += 1
                i += 1
                continue
        if drop_when_busy:
            try:
                k = free_slots.get(timeout=slot_wait)
            except queue.Empty:  # counting is behind: drop this frame rather than fall behind real time
                skipped += 1
                i += 1
                continue
        else:
            k = free_slots.get()
        if not prescaled:
            turn = turn_code(args.rotate, h, w)
        if turn is not None and told != (h, w):
            told = (h, w)
            print(f"frames are {w}x{h}: turned upright to {h}x{w} before counting", flush=True)
        if prescaled and turn is None:
            lb.buffers[k, :prescaled[0], :prescaled[1]] = yuv  # already letterboxed BGR from the hardware
        elif prescaled:
            lb.buffers[k, :prescaled[1], :prescaled[0]] = cv2.rotate(yuv, turn)
        elif turn is None:
            lb.into_i420(yuv, h, w, k)
        else:
            lb_t.into_i420(yuv, h, w, 0)
            lb.buffers[k, :lb_t.nw, :lb_t.nh] = cv2.rotate(lb_t.buffers[0, :lb_t.nh, :lb_t.nw], turn)
        if turn is not None:
            h, w = w, h  # from here on the frame is the turned one
        busy += time.perf_counter() - s
        q_in.put((i, k, (h, w), time.perf_counter(), lag, skipped))
        i += 1
    q_in.put(None)
    info.put(("reader", busy, i, error))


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
        turn = turn_code(args.rotate, *frame.shape[:2])
        if turn is not None:
            frame = cv2.rotate(frame, turn)
        lb.into(frame, k)
        busy += time.perf_counter() - s
        q_in.put((i, k, frame.shape[:2], time.perf_counter(), 0.0, 0))
        i += 1
    q_in.put(None)
    info.put(("reader", busy, i, None))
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


def render_view(slot, hw, H, W, boxes, bags, counter, scale=2, belt=None):
    """Annotated view of one frame: the model's input image (enlarged), packet boxes and a label per bag;
    with belt (left, right as fractions of the width), the two edges of the counted area as yellow lines."""
    import cv2

    from packet_counter.rk_yolox import letterbox_ratio
    r = letterbox_ratio(hw, (H, W))
    nh, nw = min(H, int(hw[0] * r)), min(W, int(hw[1] * r))
    vis = cv2.resize(slot[:nh, :nw], (nw * scale, nh * scale), interpolation=cv2.INTER_LINEAR)
    k = r * scale
    if belt:
        for fx in belt:
            x = int(fx * hw[1] * k)
            cv2.line(vis, (x, 0), (x, vis.shape[0] - 1), (0, 220, 255), 1, cv2.LINE_AA)
    for tid, g, bb, full in bags:
        shown = counter.display(tid)
        if shown:
            final, status = shown
            good = status == "OK" and final == counter.cfg.expected
            col = (80, 200, 80) if good else (60, 60, 235)  # BGR: green / red
            text = f"Bag {counter.numbers.get(tid, '?')}: {final}"
        else:
            col, text = (200, 200, 200), f"{len(g)}..."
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


class ChildDied(Exception):
    """The reader or post process ended without saying so (crashed or was killed)."""


def qget(q, *procs):
    """q.get() that wakes every 0.5 s: lets a pending SIGTERM be handled (a signal taken by another thread does
    not interrupt a blocked read), and raises ChildDied instead of waiting forever if one of `procs` has died."""
    while True:
        try:
            return q.get(timeout=0.5)
        except queue.Empty:
            if any(not p.is_alive() for p in procs):
                try:
                    return q.get(timeout=0.2)  # whatever it sent before it ended is in the pipe by now
                except queue.Empty:
                    raise ChildDied(next(p.name for p in procs if not p.is_alive())) from None


def qput(q, item, *procs):
    """q.put() on a bounded queue that wakes every 0.5 s, like qget(): if the process that empties it has died, a
    plain put() would wait forever (and a SIGTERM could not end it)."""
    while True:
        try:
            return q.put(item, timeout=0.5)
        except queue.Full:
            if any(not p.is_alive() for p in procs):
                raise ChildDied(next(p.name for p in procs if not p.is_alive())) from None


CSV_FIELDS = ["bag_id", "time_s", "decided_frame", "packet_count", "agreement", "frames_counted", "status",
              "pulse", "output", "latency_ms", "output_ms", "datetime"]
# pulse: the signal decided (ok / reject). output: what happened to it on the RS232 lines (sent, late, cut, lost,
# expired, off = no RS232, stopped = the run was stopped first). latency_ms: frame read -> signal requested;
# output_ms: signal requested -> line switched on (or given up).
OUTPUT_NOTE = {"late": " (sent after the adapter came back)", "cut": " (cut short: the adapter dropped off)",
               "lost": " (the adapter was gone: NOT signalled)",
               "expired": " (waited too long behind other signals: NOT signalled)",
               "stopped": " (the run was stopped before it was signalled)"}


def emit(obj: dict):
    """One JSON event per line on stdout (for the UI)."""
    print(json.dumps(obj, default=str), flush=True)


class Stopped(Exception):
    """SIGTERM in the post process: the run was stopped."""


def _stop_post(*_):
    raise Stopped


def post_proc(args, H, W, fps, q_out, info):
    """Boxes -> bag counting -> RS232 pulses + CSV, per finished bag.

    A bag is announced (event 'bag', output 'pending') as soon as it is decided. Its CSV row is written when the
    RS232 output has reported what really happened to its signal (event 'output': sent / late / cut / lost /
    expired), normally within the pulse length; without RS232 (--serial none) the output is 'off' and the row is
    written at once. On Stop, bags still waiting for their output are written with output 'stopped'. The CSV
    column 'pulse' is the signal decided (ok / reject); 'output' is what happened to it (audit F-011)."""
    signal.signal(signal.SIGTERM, _stop_post)
    pin(args, "post")
    from packet_counter.counter import BagCounter, CountConfig
    from packet_counter.rk_yolox import YOLOXDecoder
    from packet_counter.rs232 import PulseOutput

    done_q: queue.SimpleQueue = queue.SimpleQueue()  # (bag id, outcome, ms), from the pulse thread
    out = PulseOutput(args.serial, args.ok_pin, args.reject_pin, args.ok_ms, args.reject_ms, args.gap_ms,
                      dry_run=args.serial == "none", invert_pins=args.invert_pins, retry_s=args.pulse_retry_s,
                      baud=args.serial_baud, stale_s=args.pulse_stale_s,
                      on_done=lambda ref, kind, outcome, ms: done_q.put((ref, outcome, ms)))
    decode = YOLOXDecoder(H, W)
    cfg = CountConfig(expected=args.expected, conf=args.conf)
    counter = BagCounter(cfg, fps=fps, first_id=args.first_bag_id)
    Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
    new_file = not (args.append and os.path.exists(args.csv) and os.path.getsize(args.csv) > 0)
    f_csv = open(args.csv, "w" if new_file else "a", newline="")
    w_csv = csv.DictWriter(f_csv, CSV_FIELDS, extrasaction="ignore")
    if new_file:
        w_csv.writeheader()
    n_bags, n_ok, last_bag_id, busy, last = 0, 0, args.first_bag_id - 1, 0.0, 0  # totals only: memory stays flat
    view = ViewWriter(args.view_fd) if args.view_fd else None
    if args.events:
        emit({"type": "start", "source": args.source, "fps": fps, "expected": cfg.expected,
              "serial": out.port or args.serial, "ok_pin": out.pins["ok"], "reject_pin": out.pins["reject"]})
    t_stats, n_stats = time.perf_counter(), 0
    pending: dict = {}   # bag id -> row waiting for its output result (a few at most)
    outputs: dict = {}   # outcome -> bags

    def write_row(r):
        outputs[r["output"]] = outputs.get(r["output"], 0) + 1
        w_csv.writerow(r)
        f_csv.flush()
        os.fsync(f_csv.fileno())  # on disk now: a power cut loses at most the bag being written

    def settle(ref, outcome, ms):
        r = pending.pop(ref, None)
        if r is None:
            return
        r["output"], r["output_ms"] = outcome, ms
        write_row(r)
        if outcome != "sent":
            print(f"bag {ref}: {r['pulse'].upper()} signal {outcome}" + OUTPUT_NOTE.get(outcome, ""), flush=True)
        if args.events:
            emit({"type": "output", "bag_id": ref, "pulse": r["pulse"], "output": outcome, "output_ms": ms})

    def drain():
        while True:
            try:
                settle(*done_q.get_nowait())
            except queue.Empty:
                return

    def report(found, t_frame):
        nonlocal n_bags, n_ok, last_bag_id
        for r in found:
            r["pulse"] = out.send_result(r["status"], r["packet_count"], cfg.expected, ref=r["bag_id"])  # decided
            r["latency_ms"] = round((time.perf_counter() - t_frame) * 1000, 1)  # frame read -> signal requested
            r["datetime"] = time.strftime("%Y-%m-%d %H:%M:%S")
            n_bags, n_ok, last_bag_id = n_bags + 1, n_ok + (r["pulse"] == "ok"), r["bag_id"]
            if r.get("unseen"):
                print(f"bag {r['bag_id']} passed without ever being fully in view ({r['packet_count']} packets at "
                      "most): CHECK", flush=True)
            if out.dry_run:
                r["output"], r["output_ms"] = "off", ""
                write_row(r)
            else:
                r["output"], r["output_ms"] = "pending", ""
                pending[r["bag_id"]] = r
            if args.events:
                emit({"type": "bag", **r})
            elif not args.quiet:
                print(f"bag {r['bag_id']:>4}  {r['packet_count']:>3} packets  {r['status']:5s}  "
                      f"agreement {r['agreement']:.2f}  -> {r['pulse'].upper()} pulse (pin {out.pins[r['pulse']]})",
                      flush=True)

    lag_max, skipped, n_ignored, n_unseen = 0.0, 0, 0, 0
    try:
        while (item := q_out.get()) is not None:
            drain()
            i, outs, hw, t_frame, slot, lag, skipped = item
            lag_max = max(lag_max, lag)
            s = time.perf_counter()
            boxes, _ = decode(outs, hw, cfg.conf)
            if args.belt:  # count the belt only: packets centred outside it (in a hand, on a table) are ignored
                cx = (boxes[:, 0] + boxes[:, 2]) / 2
                boxes = boxes[(cx >= args.belt[0] * hw[1]) & (cx <= args.belt[1] * hw[1])]
            bags = counter.update(i, boxes, hw[0])
            found = counter.finished(i)
            busy += time.perf_counter() - s
            n_unseen += sum(1 for r in found if r.get("unseen"))
            report(found, t_frame)
            while counter.ignored:
                g = counter.ignored.pop()
                n_ignored += 1
                print(f"ignored a short-lived group of {g['packets']} packets (frame {g['frame']}, seen fully in "
                      f"{g['frames_counted']} frames): part of a bag, not a bag", flush=True)
            last = i
            if view is not None and slot is not None:
                jpg = render_view(slot, hw, H, W, boxes, bags, counter, belt=args.belt)
                if jpg:
                    view.put(jpg)
            n_stats += 1
            if args.events and time.perf_counter() - t_stats >= 0.5:
                now = time.perf_counter()
                emit({"type": "stats", "frame": i, "fps": round(n_stats / (now - t_stats), 1),
                      "packets_visible": int(len(boxes)), "bags_visible": len(bags), "pulse_errors": out.errors,
                      "port_reopens": out.reopens, "port_drops": out.drops, "pulses_late": out.late,
                      "pulses_cut": out.cut, "pulses_expired": out.expired, "lag_s": round(lag_max, 2),
                      "skipped": skipped, "ignored": n_ignored, "unseen": n_unseen, "rs232": out.health()})
                t_stats, n_stats, lag_max = now, 0, 0.0
        found = counter.finished(last, flush=True)
        n_unseen += sum(1 for r in found if r.get("unseen"))
        report(found, time.perf_counter())
        out.close()  # waits for the signals still queued
        drain()
        for ref in list(pending):  # not expected: every queued signal reports before close() returns
            settle(ref, "unconfirmed", "")
    except Stopped:  # Stop: bags still waiting for their output are written as such; outputs back to idle
        out.close(wait=False)
        drain()
        for ref in list(pending):
            settle(ref, "stopped", "")
        f_csv.close()
        return
    f_csv.close()
    if args.events:
        emit({"type": "done", "frames": last + 1, "bags": n_bags, "ok": n_ok, "reject": n_bags - n_ok,
              "pulses_sent": out.sent, "pulse_errors": out.errors, "pulses_late": out.late, "pulses_cut": out.cut,
              "pulses_expired": out.expired, "port_drops": out.drops, "skipped": skipped, "ignored": n_ignored,
              "unseen": n_unseen, "outputs": outputs, "last_bag_id": last_bag_id, "csv": args.csv})
    info.put(("post", busy, (n_bags, n_ok), out.sent, out.pins, out.errors, out.port))


def rs232_test(args):
    from packet_counter.rs232 import PulseOutput
    out = PulseOutput(args.serial, args.ok_pin, args.reject_pin, args.ok_ms, args.reject_ms, args.gap_ms,
                      dry_run=args.serial == "none", invert_pins=args.invert_pins, retry_s=args.pulse_retry_s,
                      baud=args.serial_baud)
    print("port:", out.port or "NOT FOUND", "| line states before:", out.status())
    for _ in range(3):
        for kind in ("ok", "reject"):
            print(f"  pulse {kind:6s} on pin {out.pins[kind]} for {out.pulse_s[kind] * 1000:.0f} ms", flush=True)
            out.pulse(kind)
            time.sleep(out.pulse_s[kind] + out.gap_s + args.test_pause)
    print("line states after:", out.status())
    out.close()
    print("done; pulses sent:", out.sent, "| failed:", out.errors)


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
    ap.add_argument("--pulse-stale-s", type=float, default=5.0,
                    help="a signal that waited longer than this behind other signals is dropped, not sent late")
    ap.add_argument("--pulse-retry-s", type=float, default=3.0,
                    help="a pulse lost to an adapter dropout is sent again if the adapter is back within this time")
    ap.add_argument("--serial-baud", type=int, default=0,
                    help="0 (default): the lamps do not flash when the port is (re)opened; 9600: the old setting")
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
    ap.add_argument("--belt", type=belt_area, default=None,
                    help="count only packets centred inside this part of the width (after --rotate), in percent "
                         "from the left edge, e.g. '25,78'; default: the whole width")
    ap.add_argument("--rotate", choices=("none", "auto", "cw", "ccw"), default="none",
                    help="turn frames 90 degrees before counting: auto = landscape frames only (clockwise), "
                         "cw / ccw = every frame, none = never (default)")
    ap.add_argument("--append", action="store_true", help="add to --csv instead of overwriting it (reconnects)")
    ap.add_argument("--first-bag-id", type=int, default=1, help="number of the first bag (continue after a reconnect)")
    ap.add_argument("--max-lag", type=float, default=5.0,
                    help="live sources: end the run (exit code 4) when frames stay this many seconds behind")
    ap.add_argument("--decoder", choices=["auto", "mpp", "pyav", "opencv"], default="auto",
                    help="auto: the RK3566 hardware decoder when installed (files and RTSP, H.264/H.265), else pyav; "
                         "mpp: hardware; pyav: software, shrinks in YUV before colour conversion; opencv: cv2")
    args = ap.parse_args()
    args.main_pid = os.getpid()
    if args.rs232_test:
        return rs232_test(args)

    from packet_counter.rk_yolox import input_size_from_name
    H, W = input_size_from_name(args.model)
    ctx = mp.get_context("fork")

    import faulthandler
    faulthandler.register(signal.SIGQUIT, all_threads=True)  # kill -QUIT <pid>: print where every thread is (hangs)

    def on_term(*_):  # stop cleanly on SIGTERM (the UI's Stop button), so shared memory is released
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_term)
    viewing = [args.view_fd and not args.events]  # the UI says when someone watches (SIGUSR1 / SIGUSR2)
    signal.signal(signal.SIGUSR1, lambda *_: viewing.__setitem__(0, True))
    signal.signal(signal.SIGUSR2, lambda *_: viewing.__setitem__(0, False))
    remove_stale_shm()
    shm = shared_memory.SharedMemory(name=f"{SHM_PREFIX}{os.getpid()}", create=True, size=N_SLOTS * H * W * 3)
    reader = post = det = free_slots = q_out = None
    try:
        free_slots, q_in, q_out, info = ctx.Queue(), ctx.Queue(), ctx.Queue(maxsize=4), ctx.Queue()
        for k in range(N_SLOTS):
            free_slots.put(k)
        # start the children before the NPU runtime is created in this process
        reader = ctx.Process(target=reader_proc if args.decoder == "opencv" else reader_proc_pyav, name="reader",
                             args=(args, shm, H, W, free_slots, q_in, info), daemon=True)
        reader.start()
        fps = qget(info, reader)
        if isinstance(fps, tuple) and fps[0] == "error":
            if args.events:
                emit({"type": "error", "message": fps[1]})
            print(fps[1], flush=True)
            reader.join()
            raise SystemExit(2)
        post = ctx.Process(target=post_proc, name="post", args=(args, H, W, fps, q_out, info), daemon=True)
        post.start()

        from packet_counter.rk_yolox import RKYOLOX
        pin(args, "npu")
        det = RKYOLOX(args.model)
        inputs = np.ndarray((N_SLOTS, H, W, 3), np.uint8, buffer=shm.buf)
        t0, n, npu = None, 0, 0.0
        view_every, t_view = 1 / max(args.view_fps, 0.1), 0.0
        try:
            while (item := qget(q_in, reader, post)) is not None:
                i, k, hw, t_frame, lag, skipped = item
                t0 = t0 or time.perf_counter()
                s = time.perf_counter()
                outs = det.infer(inputs[k: k + 1])
                npu += time.perf_counter() - s
                slot = None
                if args.view_fd and viewing[0] and s - t_view >= view_every:  # draw only while watched
                    slot, t_view = inputs[k].copy(), s
                free_slots.put(k)
                qput(q_out, (i, outs, hw, t_frame, slot, lag, skipped), post)
                n += 1
        except KeyboardInterrupt:
            raise
        qput(q_out, None, post)
        stats = {}
        while not {"reader", "post"} <= stats.keys():
            m = qget(info, *(p for p in (reader, post) if p.name not in stats))
            stats[m[0]] = m  # "reader", "post", or "lagging" (the reader gave up on a lagging stream)
        post.join()
        reader.join()
        wall = time.perf_counter() - (t0 or time.perf_counter())
        det.release()
        del inputs
    except KeyboardInterrupt:  # Stop: end the children, release the NPU, report
        inputs = None  # drop the view of shared memory before it is closed
        for q in (x for x in (free_slots, q_out) if x is not None):
            q.cancel_join_thread()  # do not wait at exit for data no one will read
        for p in (reader, post):
            if p is not None and p.is_alive():
                p.terminate()
        if det is not None:
            det.release()
        if args.events:
            emit({"type": "stopped"})
        return
    except ChildDied as e:  # a child crashed: clean up and exit with an error (the UI reconnects a stream)
        inputs = None
        for q in (x for x in (free_slots, q_out) if x is not None):
            q.cancel_join_thread()
        for p in (reader, post):
            if p is not None and p.is_alive():
                p.terminate()
        if det is not None:
            det.release()
        msg = f"the {e} process stopped unexpectedly (exit code {(reader if str(e) == 'reader' else post).exitcode})"
        if args.events:
            emit({"type": "error", "message": msg})
        print(msg, flush=True)
        raise SystemExit(5)
    finally:
        shm.close()
        shm.unlink()

    _, rbusy, _, read_error = stats["reader"]
    if n == 0:  # the source opened but gave no frames (bad file, stream refused or dropped)
        msg = "no video frames could be read from the source (see the log for the reason)"
        if args.events:
            emit({"type": "error", "message": msg})
        print(msg, flush=True)
        raise SystemExit(3)
    _, pbusy, (n_bags, ok), pulses, pins, perr, port = stats["post"]
    lagging = stats.get("lagging")
    print(f"\n{n} frames in {wall:.1f} s = {n / max(wall, 1e-9):.1f} fps | busy per frame: reader {rbusy / max(n, 1) * 1000:.1f} ms, "
          f"npu {npu / max(n, 1) * 1000:.1f} ms, post {pbusy / max(n, 1) * 1000:.1f} ms")
    print(f"{n_bags} bags: {ok} OK pulses (pin {pins['ok']}), {n_bags - ok} reject pulses (pin {pins['reject']}) | "
          f"{pulses} pulses sent on {port or args.serial}" + (f", {perr} FAILED" if perr else "")
          + f" | model {Path(args.model).stem} | csv {args.csv}")
    if read_error:  # the video stopped with an error part way (decoder crash, broken file): not a normal end
        msg = f"the video stopped with an error after {n} frames: {read_error}"
        if args.events:
            emit({"type": "error", "message": msg})
        print(msg, flush=True)
        raise SystemExit(6)
    if lagging:
        raise SystemExit(4)


if __name__ == "__main__":
    main()
