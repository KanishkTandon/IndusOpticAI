"""Speed test for the packet counter on this machine.

Part A - model only (no video, no pre/post-processing): every precision under several
OpenVINO settings, reporting latency (ms per frame) and throughput (frames per second).
Part B - full pipeline, stage by stage (decode / preprocess / inference / postprocess / counting),
first as shipped (one frame at a time), then with the faster settings found in Part A.

    .venv\\Scripts\\python.exe speed_test.py            (writes results\\speed_test.md)
"""
from __future__ import annotations

import argparse
import json
import platform
import queue
import statistics
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import openvino as ov

from packet_counter import BagCounter, CountConfig, OpenVINODetector, YOLOXDetector, model_path_for, open_video

HERE = Path(__file__).resolve().parent


# ----------------------------------------------------------------- Part A: model only
def compile_cfg(device, hint, threads=None, pcores=False, streams=None):
    cfg = {"PERFORMANCE_HINT": hint}
    if "NPU" not in device:
        cfg["INFERENCE_PRECISION_HINT"] = "f32"  # RF-DETR needs f32 compute (see detector.py)
    if threads:
        cfg["INFERENCE_NUM_THREADS"] = threads
    if pcores and device == "CPU":
        cfg["SCHEDULING_CORE_TYPE"] = "PCORE_ONLY"
    if streams:
        cfg["NUM_STREAMS"] = streams
    return cfg


def time_sync(compiled, x, n):
    req = compiled.create_infer_request()
    for _ in range(5):
        req.infer({0: x})
    t = []
    for _ in range(n):
        s = time.perf_counter()
        req.infer({0: x})
        t.append(time.perf_counter() - s)
    return statistics.median(t) * 1000, n / sum(t), 1


def time_async(compiled, x, n):
    nreq = compiled.get_property("OPTIMAL_NUMBER_OF_INFER_REQUESTS")
    q = ov.AsyncInferQueue(compiled, nreq)
    lat = []
    q.set_callback(lambda req, start: lat.append(time.perf_counter() - start))
    for _ in range(nreq * 2):
        q.start_async({0: x}, time.perf_counter())
    q.wait_all()
    lat.clear()
    s = time.perf_counter()
    for _ in range(n):
        q.start_async({0: x}, time.perf_counter())
    q.wait_all()
    return statistics.median(lat) * 1000, n / (time.perf_counter() - s), nreq


def part_a(core, models_dir, devices, n):
    rows = []
    for device in devices:
        variants = [("LATENCY", "1 frame at a time (as shipped)", {}, time_sync)]
        if device == "CPU":
            variants.append(("LATENCY", "1 frame at a time, P-cores only", {"pcores": True}, time_sync))
        variants.append(("THROUGHPUT", "several frames in parallel", {}, time_async))
        for prec in ("fp32", "fp16", "int8"):
            xml = str(model_path_for(prec, models_dir))
            for hint, label, kw, fn in variants:
                try:
                    cm = core.compile_model(xml, device, compile_cfg(device, hint, **kw))
                    shape = [int(d) for d in cm.input(0).shape]  # this model's own input size
                    x = np.random.default_rng(0).standard_normal(shape).astype(np.float32)
                    ms, fps, nreq = fn(cm, x, n)
                except Exception as e:  # e.g. a device that cannot run this model
                    print(f"  {device} {prec} {label}: FAILED {type(e).__name__}: {str(e)[:120]}", flush=True)
                    continue
                r = dict(device=device, precision=prec, input=shape[-1], mode=label, requests=nreq,
                         latency_ms=round(ms, 1), fps=round(fps, 1))
                rows.append(r)
                print("  ", r, flush=True)
    return rows


# ----------------------------------------------------------------- Part B: pipeline stages
class FastDetector(OpenVINODetector):
    """Same model and outputs; resizes in uint8 before converting to float (less work per frame)."""

    def preprocess(self, bgr):
        small = cv2.resize(bgr, (self.res, self.res), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) * (1 / 255.0)
        rgb = (rgb - self.mean) / self.std
        return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])

    def postprocess(self, boxes, logits, W, H, threshold):
        scores = 1.0 / (1.0 + np.exp(-np.clip(logits.max(axis=1), -88, 88)))
        keep = scores > threshold
        cx, cy, bw, bh = boxes[keep].T
        xyxy = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1) * [W, H, W, H]
        xyxy = np.clip(xyxy, 0, [W, H, W, H]).astype(np.float32)
        order = np.argsort(-scores[keep])
        return xyxy[order], scores[keep][order]

    # uniform interface for the pipelines: prep(frame) -> (input, ctx); post(request, ...) -> xyxy
    def prep(self, frame, fast_pre=True):
        return (self.preprocess(frame) if fast_pre else OpenVINODetector.preprocess(self, frame)), None

    def post(self, req, ctx, W, H, thr):
        boxes = req.get_output_tensor(self.i_boxes).data[0].astype(np.float32)
        logits = req.get_output_tensor(self.i_logits).data[0].astype(np.float32)
        return self.postprocess(boxes, logits, W, H, thr)[0]


class FastYOLOX(YOLOXDetector):
    """YOLOX: letterbox in uint8 (already the fast path), decode is in the model, NMS in numpy/OpenCV."""

    def prep(self, frame, fast_pre=True):
        return self.preprocess(frame)

    def post(self, req, ctx, W, H, thr):
        return self.postprocess(req.get_output_tensor(0).data, ctx, W, H, thr)[0]


def make_detector(xml, device):
    xml = Path(xml)
    return FastYOLOX(xml, device) if xml.with_name(xml.name + ".yolox.json").exists() else FastDetector(xml, device)


def pipeline_sequential(video, det, cfg, fast_pre):
    """As shipped: decode -> preprocess -> infer -> postprocess -> count, one frame at a time."""
    fps, W, H, frames = open_video(video)
    counter = BagCounter(cfg, fps=fps)
    st = dict(decode=0.0, preprocess=0.0, inference=0.0, postprocess=0.0, counting=0.0)
    n = 0
    t0 = time.perf_counter()
    it = iter(frames)
    while True:
        s = time.perf_counter()
        frame = next(it, None)
        st["decode"] += time.perf_counter() - s
        if frame is None:
            break
        s = time.perf_counter()
        x, ctx = det.prep(frame, fast_pre)
        st["preprocess"] += time.perf_counter() - s
        s = time.perf_counter()
        det.request.infer({0: x})
        st["inference"] += time.perf_counter() - s
        s = time.perf_counter()
        xyxy = det.post(det.request, ctx, W, H, cfg.conf)
        st["postprocess"] += time.perf_counter() - s
        s = time.perf_counter()
        counter.update(n, xyxy, H)
        st["counting"] += time.perf_counter() - s
        n += 1
    wall = time.perf_counter() - t0
    return n, wall, {k: round(v / n * 1000, 2) for k, v in st.items()}, counter.results()


def pipeline_parallel(video, det, cfg):
    """Decode in its own thread, keep several frames in flight on the CPU, count in frame order."""
    fps, W, H, frames = open_video(video)
    counter = BagCounter(cfg, fps=fps)
    nreq = det.compiled.get_property("OPTIMAL_NUMBER_OF_INFER_REQUESTS")
    q_in: queue.Queue = queue.Queue(maxsize=nreq * 2)

    def reader():
        for f in frames:
            q_in.put(det.prep(f))
        q_in.put(None)

    threading.Thread(target=reader, daemon=True).start()
    done: dict = {}
    lock = threading.Lock()

    def on_done(req, userdata):
        idx, ctx = userdata
        xyxy = det.post(req, ctx, W, H, cfg.conf)
        with lock:
            done[idx] = xyxy

    aq = ov.AsyncInferQueue(det.compiled, nreq)
    aq.set_callback(on_done)
    t0 = time.perf_counter()
    n = nxt = 0
    while True:
        item = q_in.get()
        if item is None:
            break
        x, ctx = item
        aq.start_async({0: x}, (n, ctx))
        n += 1
        with lock:  # count finished frames strictly in order
            while nxt in done:
                counter.update(nxt, done.pop(nxt), H)
                nxt += 1
    aq.wait_all()
    while nxt in done:
        counter.update(nxt, done.pop(nxt), H)
        nxt += 1
    return n, time.perf_counter() - t0, nreq, counter.results()


def bag_summary(results):
    return " ".join(f"{r['packet_count']}{'(' + r['status'] + ')' if r['status'] != 'OK' else ''}" for r in results)


def part_b(models_dir, video, device, precision, conf=None):
    cfg = CountConfig(conf=conf) if conf else CountConfig()
    xml = model_path_for(precision, models_dir)
    rows = []
    det = make_detector(xml, device)  # LATENCY hint, as shipped
    modes = ((False, "as shipped"), (True, "as shipped + faster preprocessing"))
    if isinstance(det, FastYOLOX):  # YOLOX preprocessing is already the fast path
        modes = ((True, "one frame at a time"),)
    for fast_pre, label in modes:
        n, wall, st, res = pipeline_sequential(video, det, cfg, fast_pre)
        r = dict(mode=label, frames=n, fps=round(n / wall, 1), ms_per_stage=st, bags=bag_summary(res))
        rows.append(r)
        print("  ", r, flush=True)
    det.compiled = ov.Core().compile_model(str(xml), device, compile_cfg(device, "THROUGHPUT"))
    n, wall, nreq, res = pipeline_parallel(video, det, cfg)
    r = dict(mode=f"parallel: decode thread + {nreq} frames in flight + faster preprocessing",
             frames=n, fps=round(n / wall, 1), bags=bag_summary(res))
    rows.append(r)
    print("  ", r, flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=str(HERE / "sample" / "sample.mp4"))
    ap.add_argument("--models-dir", default=str(HERE / "models" / "openvino"))
    ap.add_argument("--devices", default="auto", help="comma list, or 'auto' = CPU plus any GPU")
    ap.add_argument("--iters", type=int, default=100)
    ap.add_argument("--precision", default="int8", help="model used for Part B")
    ap.add_argument("--out", default=str(HERE / "results" / "speed_test.md"))
    ap.add_argument("--skip-pipeline", action="store_true", help="only run Part A")
    ap.add_argument("--conf", type=float, help="detection threshold for Part B (default: CountConfig's)")
    args = ap.parse_args()

    core = ov.Core()
    devices = [d for d in core.available_devices if d == "CPU" or d.startswith("GPU")] \
        if args.devices == "auto" else args.devices.split(",")
    names = {d: core.get_property(d, "FULL_DEVICE_NAME") for d in devices}
    print("devices:", names, flush=True)

    print("Part A: model only", flush=True)
    a = part_a(core, args.models_dir, devices, args.iters)
    b = []
    if not args.skip_pipeline:
        print("Part B: full pipeline on", args.video, flush=True)
        b = part_b(args.models_dir, args.video, "CPU", args.precision, args.conf)

    md = [f"# Speed test - {platform.node()}", "",
          "Devices: " + "; ".join(f"{d} = {n}" for d, n in names.items()) + f" | OpenVINO {ov.__version__}", "",
          "## A. Model only (no video decoding or counting)", "",
          "| Device | Model | Input | Mode | Requests | Latency (ms/frame) | Throughput (fps) |",
          "|---|---|---|---|---|---|---|"]
    md += [f"| {r['device']} | {r['precision'].upper()} | {r['input']} | {r['mode']} | {r['requests']} | "
           f"{r['latency_ms']} | {r['fps']} |" for r in a]
    md += ["", f"## B. Full pipeline ({Path(args.video).name}, {args.precision.upper()}, CPU, no video writing)", "",
           "| Mode | Frames | Pipeline fps | ms per stage (decode / preprocess / inference / postprocess / counting) | Bag counts |",
           "|---|---|---|---|---|"]
    for r in b:
        st = r.get("ms_per_stage")
        st = " / ".join(str(v) for v in st.values()) if st else "overlapped"
        md.append(f"| {r['mode']} | {r['frames']} | {r['fps']} | {st} | {r['bags']} |")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n")
    out.with_suffix(".json").write_text(json.dumps(dict(devices=names, model_only=a, pipeline=b), indent=1))
    print("\n".join(md))


if __name__ == "__main__":
    main()
