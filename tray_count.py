"""Tray line counter for the UI: the tray pipeline (training/tray_test/count_test.py) as a live counter.

It takes the same command line and gives the same output as the board's rk_count.py, so ui/server.js runs it
the same way:
  --events      one JSON event per line on stdout (start / stats / bag / done / error)
  --view-fd N   annotated JPEG frames on file descriptor N (4-byte big-endian length, then the JPEG)
  --csv         one row per tray

The picture: the CCTV frame (2592x1944) is cut to the belt (--crop rows), turned 90 degrees clockwise and
halved (--scale), as the model was trained. A 2-class YOLOX-Nano (packet, group) runs in PyTorch on the GPU
(on the CPU if there is none). Each group box is tracked from frame to frame. Its packets (packet boxes whose
centre is inside it) are counted while the whole box is above --zone (a fraction of the height: lower down,
trays are still being filled by hand) and clear of the top edge (--edge). When a tray has left, its result is
the board's rule (packet_counter.counter.verdict) over those frames. Groups counted in fewer than 3 frames are
not trays (a hand, a tray only half seen) and are only logged.

Laptop use; RS232 is never used here (--serial is accepted and ignored): every tray's output is "off".
The UI (ui/server.js) starts it for the "tray" pipeline of config/pipelines.json, with the model and settings
given there.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import queue
import signal
import struct
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "training" / "third_party" / "YOLOX"))
sys.path.insert(0, str(HERE / "training" / "yolox" / "exps"))
from packet_counter.counter import CountConfig, verdict  # noqa: E402  the board's OK rule

# the same CSV columns as rk_count.py (output: always "off" here, there is no RS232)
CSV_FIELDS = ["bag_id", "time_s", "decided_frame", "packet_count", "agreement", "frames_counted", "status",
              "pulse", "output", "latency_ms", "output_ms", "datetime"]
MIN_FRAMES = 3      # a group counted in fewer frames than this is not a tray
LOST_FRAMES = 10    # a track not matched for this many frames has left


def emit(obj: dict):
    print(json.dumps(obj, default=str), flush=True)


def belt_area(s: str):
    a, b = (float(x) / 100 for x in s.split(","))
    if not 0 <= a < b <= 1:
        raise argparse.ArgumentTypeError("left must be smaller than right, both 0-100")
    return a, b


# ---------------------------------------------------------------------------------------------------- model
class Detector:
    """YOLOX checkpoint (2 classes: packet, group) in PyTorch; same letterbox as training (top-left, pad 114)."""

    def __init__(self, exp_file: str, ckpt: str, size: tuple[int, int], conf=0.1, nms=0.5):
        import torch
        from yolox.exp import get_exp
        self.torch = torch
        exp = get_exp(exp_file)
        self.size, self.nc, self.conf, self.nms = size, exp.num_classes, conf, nms
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.half = self.device == "cuda"
        model = exp.get_model().eval()
        sd = torch.load(ckpt, map_location="cpu", weights_only=False)  # our own checkpoint
        model.load_state_dict(sd["model"])
        model.to(self.device)
        self.model = model.half() if self.half else model
        self.graph = None  # GPU: the network is recorded once as a CUDA graph and replayed (2 ms instead of 30)

    def _net(self, x):
        torch = self.torch
        if self.device != "cuda":
            return self.model(x)
        if self.graph is None:
            head = self.model.head
            head.decode_in_inference = False  # box decoding uses CPU tensors: done after the graph
            self.gx = torch.zeros_like(x)
            s = torch.cuda.Stream()
            s.wait_stream(torch.cuda.current_stream())
            with torch.cuda.stream(s):
                for _ in range(3):
                    self.model(self.gx)
            torch.cuda.current_stream().wait_stream(s)
            self.graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(self.graph):
                self.gy = self.model(self.gx)
        self.gx.copy_(x)
        self.graph.replay()
        return self.model.head.decode_outputs(self.gy.clone(), dtype=self.gy.type())

    def __call__(self, bgr: np.ndarray) -> np.ndarray:
        """-> (n, 6): x1 y1 x2 y2 score class, in the coordinates of bgr."""
        from yolox.utils import postprocess
        torch = self.torch
        H, W = self.size
        r = min(H / bgr.shape[0], W / bgr.shape[1])
        nh, nw = int(bgr.shape[0] * r), int(bgr.shape[1] * r)
        canvas = np.full((H, W, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x = torch.from_numpy(canvas.transpose(2, 0, 1)[None].copy()).to(self.device)
        x = x.half() if self.half else x.float()
        with torch.no_grad():
            out = postprocess(self._net(x).float(), self.nc, self.conf, self.nms, class_agnostic=False)[0]
        if out is None:
            return np.zeros((0, 6), np.float32)
        o = out.cpu().numpy()
        boxes = o[:, :4] / r
        boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, bgr.shape[1])
        boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, bgr.shape[0])
        return np.concatenate([boxes, (o[:, 4] * o[:, 5])[:, None], o[:, 6:7]], 1)


# -------------------------------------------------------------------------------------------------- tracking
def iou(p, q) -> float:
    ix = max(0, min(p[2], q[2]) - max(p[0], q[0]))
    iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = ix * iy
    return i / ((p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - i + 1e-9)


class Tracker:
    """Group boxes matched frame to frame by overlap (as in count_test.py); votes only from countable frames."""

    def __init__(self):
        self.tracks: dict[int, dict] = {}
        self.nid = 1

    def step(self, groups, frame_i) -> list[dict]:
        """groups: [(box, packet count, countable)]. Returns the tracks that ended at this frame."""
        ended, used = [], set()
        for tid, t in list(self.tracks.items()):
            best, bj = 0.3, None
            for j, (b, _, _) in enumerate(groups):
                if j not in used and iou(t["box"], b) > best:
                    best, bj = iou(t["box"], b), j
            if bj is None:
                t["lost"] += 1
                if t["lost"] > LOST_FRAMES:
                    ended.append(self.tracks.pop(tid))
                continue
            used.add(bj)
            b, c, ok = groups[bj]
            t.update(box=b, lost=0, now=c, ok=ok)
            if ok:
                t["votes"].append(c)
                t["frames"].append(frame_i)
        for j, (b, c, ok) in enumerate(groups):
            if j not in used:
                self.tracks[self.nid] = {"id": self.nid, "box": b, "lost": 0, "now": c, "ok": ok,
                                         "votes": [c] if ok else [], "frames": [frame_i] if ok else []}
                self.nid += 1
        return ended

    def close(self) -> list[dict]:
        ended = list(self.tracks.values())
        self.tracks.clear()
        return ended


# ------------------------------------------------------------------------------------------------- the video
def open_video(src: str):
    import av
    live = "://" in src
    opts = {"rtsp_transport": "tcp"} if src.startswith("rtsp") else {}
    c = av.open(src, options=opts, timeout=(10, 10) if live else None)
    s = c.streams.video[0]
    s.thread_type = "AUTO"
    fps = float(s.average_rate or s.guessed_rate or 20)
    return c, s, fps, live


def reader(c, s, q: queue.Queue, live: bool, stop: threading.Event, max_frames: int, prep):
    """Decode and cut/turn/shrink on its own thread. Live streams: when counting falls behind, the oldest frame
    is dropped."""
    n = 0
    try:
        for fr in c.decode(s):
            if stop.is_set() or (max_frames and n >= max_frames):
                break
            img = prep(fr.to_ndarray(format="bgr24"))
            if live and q.full():
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
            q.put(("frame", img))
            n += 1
        q.put(("end", None))
    except Exception as e:  # stream dropped, decoder error
        q.put(("error", str(e)))
    finally:
        c.close()


class ViewWriter:
    """Newest annotated frame to the UI from its own thread; a slow viewer never holds up counting."""

    def __init__(self, fd: int):
        self.f = os.fdopen(fd, "wb", buffering=0)
        self.q: queue.Queue = queue.Queue(maxsize=1)
        threading.Thread(target=self._run, daemon=True).start()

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
        while True:
            b = self.q.get()
            try:
                self.f.write(struct.pack(">I", len(b)) + b)
            except OSError:
                return


def render(img, P, groups, tracker, zone_y, belt, decided):
    vis = img.copy()
    H, W = vis.shape[:2]
    for p in P:
        cv2.rectangle(vis, (int(p[0]), int(p[1])), (int(p[2]), int(p[3])), (0, 200, 0), 1)
    for t in tracker.tracks.values():
        if t["lost"]:
            continue
        b = t["box"]
        col = (255, 0, 255) if t["ok"] else (170, 170, 170)
        cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), col, 3)
        cv2.putText(vis, str(t["now"]), (int(b[0]) + 6, int(b[1]) + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.3, col, 3)
    cv2.line(vis, (0, int(zone_y)), (W, int(zone_y)), (0, 165, 255), 2)
    if belt:
        for fx in belt:
            cv2.line(vis, (int(fx * W), 0), (int(fx * W), H - 1), (0, 220, 255), 1, cv2.LINE_AA)
    for k, (text, good) in enumerate(decided[-3:]):  # the last trays decided, newest at the bottom
        y = 34 + 34 * k
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
        cv2.rectangle(vis, (6, y - th - 8), (16 + tw, y + 8), (0, 0, 0), -1)
        cv2.putText(vis, text, (11, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 200, 80) if good else (60, 60, 235), 2)
    ok, jpg = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return jpg.tobytes() if ok else None


# ------------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True)
    ap.add_argument("--exp", default=str(HERE / "training" / "yolox" / "exps" / "packet_group_yolox_nano.py"))
    ap.add_argument("--ckpt", default=str(HERE / "models" / "torch" / "packet_group_nano.pth"))
    ap.add_argument("--size", default="640x256", help="model input HxW")
    ap.add_argument("--conf", type=float, default=0.45, help="packet confidence")
    ap.add_argument("--gconf", type=float, default=0.5, help="group (tray) confidence")
    ap.add_argument("--crop", default="480:1420", help="rows of the camera frame to keep (the belt); 'none' = all")
    ap.add_argument("--turn", choices=("cw", "ccw", "none"), default="cw", help="turn the cut picture 90 degrees")
    ap.add_argument("--scale", type=float, default=0.5, help="shrink the turned picture by this factor")
    ap.add_argument("--zone", type=float, default=0.6, help="count a tray only while its box is above this share of the height")
    ap.add_argument("--edge", type=float, default=80, help="... and its top is at least this many pixels from the top")
    ap.add_argument("--belt", type=belt_area, default=None, help="count only packets centred inside this part of the width, e.g. '20,80'")
    ap.add_argument("--expected", type=int, default=30)
    ap.add_argument("--csv", default=str(HERE / "results" / "tray_runs.csv"))
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--first-bag-id", type=int, default=1)
    ap.add_argument("--events", action="store_true")
    ap.add_argument("--view-fd", type=int, default=0)
    ap.add_argument("--view-fps", type=float, default=15)
    ap.add_argument("--realtime", action="store_true", help="play video files at their own speed")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--quiet", action="store_true")
    for name in ("--serial", "--model", "--rotate"):  # given by the UI for the board's counter; not used here
        ap.add_argument(name, default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    for name in ("SIGUSR1", "SIGUSR2"):  # the UI's "someone is watching" signals (Linux); the view is always on
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: None)

    H_, W_ = map(int, a.size.split("x"))
    crop = None if a.crop == "none" else tuple(int(v) for v in a.crop.split(":"))
    turn = {"cw": cv2.ROTATE_90_CLOCKWISE, "ccw": cv2.ROTATE_90_COUNTERCLOCKWISE, "none": None}[a.turn]

    try:
        c, s, fps, live = open_video(a.source)
    except Exception as e:
        if a.events:
            emit({"type": "error", "message": f"cannot open the video source: {e}"})
        print(f"cannot open the video source: {e}", file=sys.stderr, flush=True)
        sys.exit(2)
    det = Detector(a.exp, a.ckpt, (H_, W_))
    print(f"tray counter: {Path(a.ckpt).parent.name} on {det.device.upper()}, input {H_}x{W_}, crop rows "
          f"{a.crop}, turn {a.turn}, scale {a.scale}, zone {a.zone}", flush=True)

    def prep(img):  # as in training: cut to the belt, turn upright, shrink
        if crop:
            img = img[crop[0]:crop[1]]
        if turn is not None:
            img = cv2.rotate(img, turn)
        if a.scale != 1:
            img = cv2.resize(img, None, fx=a.scale, fy=a.scale, interpolation=cv2.INTER_AREA)
        return img

    q: queue.Queue = queue.Queue(maxsize=4)
    threading.Thread(target=reader, args=(c, s, q, live, stop, a.max_frames, prep), daemon=True).start()

    cfg = CountConfig(expected=a.expected)
    Path(a.csv).parent.mkdir(parents=True, exist_ok=True)
    new_file = not (a.append and os.path.exists(a.csv) and os.path.getsize(a.csv) > 0)
    f_csv = open(a.csv, "w" if new_file else "a", newline="")
    w_csv = csv.DictWriter(f_csv, CSV_FIELDS, extrasaction="ignore")
    if new_file:
        w_csv.writeheader()
    view = ViewWriter(a.view_fd) if a.view_fd else None
    tracker, bag_id = Tracker(), a.first_bag_id - 1
    n_bags = n_ok = n_ignored = 0
    decided: list[tuple[str, bool]] = []
    started = False
    t_start, t_stats, n_stats, last_view = time.perf_counter(), time.perf_counter(), 0, 0.0
    i, exit_code, error = -1, 0, None

    def report(ended, frame_i, t_frame):
        nonlocal bag_id, n_bags, n_ok, n_ignored
        for t in ended:
            if len(t["votes"]) < MIN_FRAMES:
                if t["votes"]:
                    n_ignored += 1
                    print(f"ignored a group counted in only {len(t['votes'])} frames ({max(t['votes'])} packets at "
                          "most): not a whole tray", flush=True)
                continue
            final, status, agreement = verdict(t["votes"], cfg)
            bag_id += 1
            r = {"bag_id": bag_id, "time_s": round(t["frames"][0] / fps, 2), "decided_frame": frame_i,
                 "packet_count": int(final), "agreement": round(agreement, 2), "frames_counted": len(t["votes"]),
                 "status": status, "pulse": "ok" if status == "OK" else "reject", "output": "off", "output_ms": "",
                 "latency_ms": round((time.perf_counter() - t_frame) * 1000, 1),
                 "datetime": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "votes": dict(sorted(collections.Counter(t["votes"]).items()))}
            n_bags, n_ok = n_bags + 1, n_ok + (status == "OK")
            decided.append((f"Tray {bag_id}: {final} {status}", status == "OK"))
            w_csv.writerow(r)
            f_csv.flush()
            if a.events:
                emit({"type": "bag", **r})
            elif not a.quiet:
                print(f"tray {bag_id:>4}  {final:>3} packets  {status:5s}  agreement {agreement:.2f}  votes {r['votes']}",
                      flush=True)

    while not stop.is_set():
        try:
            kind, img = q.get(timeout=30)
        except queue.Empty:
            error, exit_code = "no frames for 30 s", 3
            break
        if kind == "end":
            break
        if kind == "error":
            error, exit_code = img, 6 if i >= 0 else 3
            print(f"video source ended with an error: {img}", flush=True)
            break
        i += 1
        t_frame = time.perf_counter()
        if a.realtime and not live:  # files at their own speed
            wait = t_start + i / fps - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        H, W = img.shape[:2]
        if not started:
            started = True
            print(f"frames: {W}x{H} after cutting and turning", flush=True)
            if a.events:
                emit({"type": "start", "source": a.source, "fps": fps, "expected": a.expected, "serial": "none",
                      "ok_pin": 7, "reject_pin": 4})

        d = det(img)
        P = d[(d[:, 5] == 0) & (d[:, 4] >= a.conf)]
        G = d[(d[:, 5] == 1) & (d[:, 4] >= a.gconf)]
        pc = np.stack([(P[:, 0] + P[:, 2]) / 2, (P[:, 1] + P[:, 3]) / 2], 1) if len(P) else np.zeros((0, 2))
        if a.belt and len(P):
            keep = (pc[:, 0] >= a.belt[0] * W) & (pc[:, 0] <= a.belt[1] * W)
            P, pc = P[keep], pc[keep]
        zone_y = a.zone * H
        owner = -np.ones(len(P), int)  # each packet to the first group box that holds its centre
        for k, g in enumerate(G):
            inside = (pc[:, 0] >= g[0] - 4) & (pc[:, 0] <= g[2] + 4) & (pc[:, 1] >= g[1] - 4) & (pc[:, 1] <= g[3] + 4)
            owner[inside & (owner < 0)] = k
        groups = [(g[:4].tolist(), int((owner == k).sum()), bool(g[1] > a.edge and g[3] < zone_y))
                  for k, g in enumerate(G)]
        report(tracker.step(groups, i), i, t_frame)

        now = time.perf_counter()
        if view is not None and now - last_view >= 1 / a.view_fps:
            last_view = now
            jpg = render(img, P, groups, tracker, zone_y, a.belt, decided)
            if jpg:
                view.put(jpg)
        n_stats += 1
        if a.events and now - t_stats >= 0.5:
            emit({"type": "stats", "frame": i, "fps": round(n_stats / (now - t_stats), 1),
                  "packets_visible": int(len(P)), "bags_visible": len(G), "pulse_errors": 0, "port_reopens": 0,
                  "port_drops": 0, "pulses_late": 0, "pulses_cut": 0, "lag_s": 0.0, "skipped": 0,
                  "ignored": n_ignored, "unseen": 0, "pulses_expired": 0, "rs232": {"off": True}})
            t_stats, n_stats = now, 0

    stop.set()
    report(tracker.close(), max(i, 0), time.perf_counter())
    f_csv.close()
    took = time.perf_counter() - t_start
    print(f"{i + 1} frames in {took:.1f} s = {(i + 1) / max(took, 1e-9):.1f} fps | trays {n_bags} (OK {n_ok})", flush=True)
    if a.events:
        if error:
            emit({"type": "error", "message": f"the video stopped with an error after {i + 1} frames: {error}"})
        emit({"type": "done", "frames": i + 1, "bags": n_bags, "ok": n_ok, "reject": n_bags - n_ok, "pulses_sent": 0,
              "pulse_errors": 0, "pulses_late": 0, "pulses_cut": 0, "port_drops": 0, "skipped": 0,
              "ignored": n_ignored, "unseen": 0, "outputs": {"off": n_bags} if n_bags else {}, "last_bag_id": bag_id,
              "csv": a.csv})
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
