"""Benchmark the packet detector on a Rockchip board: NPU (RKNN) and CPU (ONNX Runtime).

For each model: latency / fps of the model alone, accuracy on the held-out test frames,
and optionally the full bag-counting pipeline on a video.

  python3 rknn_bench.py --rknn models/rknn/*.rknn --onnx models/onnx/*.onnx --out results/rk3566.md
  python3 rknn_bench.py --rknn models/rknn/packet_rfdetr_n_384_int8_rk3566.rknn --pipeline sample/sample_h264.mp4
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import statistics
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


class RKNNDetector:
    """RKNN model with mean/std built in: input is RGB uint8 NHWC."""

    def __init__(self, path):
        from rknnlite.api import RKNNLite
        self.rk = RKNNLite(verbose=False)
        assert self.rk.load_rknn(path) == 0, f"load_rknn failed: {path}"
        assert self.rk.init_runtime() == 0, "init_runtime failed (NPU driver / librknnrt?)"
        self.res = int(Path(path).stem.split("_")[3])  # packet_rfdetr_<m>_<size>_<dtype>_<platform>
        self.name = "NPU " + Path(path).stem

    def prepare(self, bgr):
        small = cv2.resize(bgr, (self.res, self.res), interpolation=cv2.INTER_LINEAR)
        return np.ascontiguousarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB)[None])

    def run(self, x):
        return self.rk.inference(inputs=[x], data_format="nhwc")


class HybridDetector(RKNNDetector):
    """Backbone on the NPU (RKNN), transformer head on the CPU (ONNX Runtime).

    Needed on RK3566: its runtime has no GridSample, which the RF-DETR decoder uses.
    """

    def __init__(self, rknn_path, head_path, threads):
        super().__init__(rknn_path)
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        self.head = ort.InferenceSession(head_path, so, providers=["CPUExecutionProvider"])
        self.head_in = self.head.get_inputs()[0]
        self.name = f"NPU {Path(rknn_path).stem} + CPU head"
        self.t_npu = self.t_cpu = 0.0

    def run(self, x):
        s = time.perf_counter()
        feat = np.asarray(self.rk.inference(inputs=[x], data_format="nhwc")[0], np.float32)
        want = list(self.head_in.shape)
        if list(feat.shape) != want and feat.ndim == 4:  # NHWC -> NCHW if the runtime returned channels-last
            feat = feat.transpose(0, 3, 1, 2)
        m = time.perf_counter()
        out = self.head.run(None, {self.head_in.name: np.ascontiguousarray(feat)})
        e = time.perf_counter()
        self.t_npu += m - s
        self.t_cpu += e - m
        return out


def head_for(rknn_path):
    """models/rknn/packet_rfdetr_n_384_backbone_int8_rk3566.rknn -> models/onnx/packet_rfdetr_n_384_head.onnx"""
    stem = Path(rknn_path).stem
    return str(HERE / "models" / "onnx" / (stem.split("_backbone")[0] + "_head.onnx"))


class ONNXDetector:
    """ONNX Runtime on the board's CPU, float32 NCHW input."""

    def __init__(self, path, threads):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        self.res = int(self.sess.get_inputs()[0].shape[-1])
        self.name = "CPU " + Path(path).stem + " fp32 (onnxruntime)"

    def prepare(self, bgr):
        small = cv2.resize(bgr, (self.res, self.res), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) * (1 / 255.0)
        return np.ascontiguousarray(((rgb - MEAN) / STD).transpose(2, 0, 1)[None])

    def run(self, x):
        return self.sess.run(None, {self.inp: x})


class YOLOXMixin:
    """YOLOX raw outputs (1, anchors, 4 + 1 + classes): box offsets, objectness, class scores.
    Input: BGR frame letterboxed top-left into SxS, padded with 114, 0-255."""

    nms_iou = 0.5
    num_classes = 1  # packet

    def setup_yolox(self, S):
        self.res = S
        grids, strides = [], []
        for st in (8, 16, 32):
            n = S // st
            yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
            grids.append(np.stack([xv, yv], -1).reshape(-1, 2))
            strides.append(np.full((n * n, 1), st))
        self.grid = np.concatenate(grids).astype(np.float32)
        self.stride = np.concatenate(strides).astype(np.float32)

    def letterbox(self, bgr):
        h, w = bgr.shape[:2]
        self.ratio = r = min(self.res / h, self.res / w)
        canvas = np.full((self.res, self.res, 3), 114, np.uint8)
        canvas[: int(h * r), : int(w * r)] = cv2.resize(bgr, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
        return canvas

    def detect(self, bgr, threshold):
        x = self.prepare(bgr)
        return self.postprocess(self.run(x), bgr.shape[1], bgr.shape[0], threshold, self.ratio)

    def postprocess(self, outs, W, H, threshold, ratio):
        """Model outputs -> boxes (xyxy, original-frame pixels) and scores. Thread-safe (no self state)."""
        n = self.grid.shape[0]
        if len(outs) == 9:  # split model: reg/obj/cls logits per level, sigmoid here
            def rows(t, c):
                t = np.asarray(t, np.float32)
                return t[0].reshape(c, -1).T if t.shape[1] == c else t.reshape(-1, c)  # NCHW or NHWC
            per_level = []
            for k in range(3):
                reg, obj, cls = outs[3 * k: 3 * k + 3]
                per_level.append(np.concatenate([rows(reg, 4), 1 / (1 + np.exp(-rows(obj, 1))),
                                                 1 / (1 + np.exp(-rows(cls, self.num_classes)))], 1))
            out = np.concatenate(per_level)
        else:
            out = np.asarray(outs[0], np.float32)
            # (1, anchors, 6) as exported; accept a channels-first (1, 6, anchors) layout too
            out = out.reshape(n, -1) if out.shape[-1] != n else out.reshape(-1, n).T
        scores = out[:, 4] * out[:, 5:].max(axis=1)
        keep = scores > threshold
        o, s = out[keep], scores[keep]
        if not len(s):
            return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
        xy = (o[:, :2] + self.grid[keep]) * self.stride[keep]
        wh = np.exp(np.clip(o[:, 2:4], -10, 10)) * self.stride[keep]
        xywh = np.concatenate([xy - wh / 2, wh], 1) / ratio
        idx = np.array(cv2.dnn.NMSBoxes(xywh.tolist(), s.tolist(), threshold, self.nms_iou)).reshape(-1)
        xyxy = np.concatenate([xywh[idx, :2], xywh[idx, :2] + xywh[idx, 2:]], 1)
        xyxy = np.clip(xyxy, 0, [W, H, W, H]).astype(np.float32)
        order = np.argsort(-s[idx])
        return xyxy[order], s[idx][order]


class YOLOXRKNN(YOLOXMixin, RKNNDetector):
    """YOLOX on the NPU: input BGR uint8 NHWC (no normalisation); decode + NMS on the CPU."""

    def __init__(self, path):
        RKNNDetector.__init__(self, path)  # name packet_yolox_<m>_<size>_<dtype>_<platform>
        self.setup_yolox(self.res)

    def prepare(self, bgr):
        return np.ascontiguousarray(self.letterbox(bgr)[None])


class YOLOXONNX(YOLOXMixin, ONNXDetector):
    """YOLOX raw model on the board's CPU (ONNX Runtime fp32), for comparison with the NPU."""

    def __init__(self, path, threads):
        ONNXDetector.__init__(self, path, threads)
        self.setup_yolox(self.res)

    def prepare(self, bgr):
        return np.ascontiguousarray(self.letterbox(bgr).transpose(2, 0, 1)[None], dtype=np.float32)


def detect(det, bgr, threshold):
    """Boxes (xyxy pixels) and scores for any detector here."""
    if hasattr(det, "detect"):
        return det.detect(bgr, threshold)
    return decode(det.run(det.prepare(bgr)), bgr.shape[1], bgr.shape[0], threshold)


def decode(outputs, W, H, threshold):
    """outputs = [boxes (1,Q,4) cxcywh 0-1, logits (1,Q,C)] in either order -> xyxy pixels, scores."""
    a, b = (np.asarray(o, np.float32)[0] for o in outputs[:2])
    boxes, logits = (a, b) if a.shape[-1] == 4 and b.shape[-1] != 4 else (b, a)
    scores = 1.0 / (1.0 + np.exp(-np.clip(logits.max(axis=1), -88, 88)))
    keep = scores > threshold
    cx, cy, bw, bh = boxes[keep].T
    xyxy = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1) * [W, H, W, H]
    xyxy = np.clip(xyxy, 0, [W, H, W, H]).astype(np.float32)
    order = np.argsort(-scores[keep])
    return xyxy[order], scores[keep][order]


def iou_matrix(a, b):
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    area = lambda x: (x[:, 2] - x[:, 0]) * (x[:, 3] - x[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def evaluate(det, test_dir, conf):
    """Same metric as benchmark.py: greedy one-to-one matching at IoU 0.5."""
    coco = json.loads((test_dir / "_annotations.coco.json").read_text())
    gts = {im["id"]: [] for im in coco["images"]}
    for a in coco["annotations"]:
        x, y, w, h = a["bbox"]
        gts[a["image_id"]].append([x, y, x + w, y + h])
    tp = fp = fn = 0
    errs = []
    for im in coco["images"]:
        img = cv2.imread(str(test_dir / im["file_name"]))
        gt = np.array(gts[im["id"]], np.float32).reshape(-1, 4)
        pred, _ = detect(det, img, conf)
        errs.append(abs(len(pred) - len(gt)))
        matched = set()
        if len(pred) and len(gt):
            ious = iou_matrix(pred, gt)
            for i in np.argsort(-ious.max(1)):
                cand = ious[i].copy()
                cand[list(matched)] = -1
                j = int(cand.argmax())
                if cand[j] >= 0.5:
                    matched.add(j)
        tp += len(matched)
        fp += len(pred) - len(matched)
        fn += len(gt) - len(matched)
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return dict(precision=round(p, 3), recall=round(r, 3), f1=round(2 * p * r / max(p + r, 1e-9), 3),
                exact_count=f"{np.mean(np.array(errs) == 0):.0%}", count_mae=round(float(np.mean(errs)), 2))


def speed(det, img, n):
    x = det.prepare(img)
    for _ in range(3):
        det.run(x)
    if isinstance(det, HybridDetector):
        det.t_npu = det.t_cpu = 0.0
    t = []
    for _ in range(n):
        s = time.perf_counter()
        det.run(x)
        t.append(time.perf_counter() - s)
    split = {}
    if isinstance(det, HybridDetector):
        split = dict(npu_backbone_ms=round(det.t_npu / n * 1000, 1), cpu_head_ms=round(det.t_cpu / n * 1000, 1))
    pre = []
    for _ in range(10):
        s = time.perf_counter()
        det.prepare(img)
        pre.append(time.perf_counter() - s)
    ms = statistics.median(t) * 1000
    return dict(model_ms=round(ms, 1), model_fps=round(1000 / ms, 1), **split,
                preprocess_ms=round(statistics.median(pre) * 1000, 1))


def pipeline_threaded(det, video, conf, max_frames):
    """YOLOX only. Three stages overlap: [decode + letterbox] -> [NPU] -> [decode boxes + NMS + count].
    The NPU call and OpenCV release the GIL, so the CPU work hides behind the NPU time."""
    import queue
    import threading

    from packet_counter.counter import BagCounter, CountConfig, open_video
    cfg = CountConfig(conf=conf)
    fps, W, H, frames = open_video(video)
    counter = BagCounter(cfg, fps=fps)
    ratio = min(det.res / H, det.res / W)
    q_in, q_out = queue.Queue(maxsize=4), queue.Queue(maxsize=4)
    n_done = [0]

    def reader():
        for i, frame in enumerate(frames):
            if max_frames and i >= max_frames:
                break
            q_in.put(det.prepare(frame))
        q_in.put(None)

    def poster():
        while (outs := q_out.get()) is not None:
            boxes, _ = det.postprocess(outs, W, H, conf, ratio)
            counter.update(n_done[0], boxes, H)
            n_done[0] += 1

    t0 = time.perf_counter()
    threads = [threading.Thread(target=reader, daemon=True), threading.Thread(target=poster, daemon=True)]
    for t in threads:
        t.start()
    while (x := q_in.get()) is not None:
        q_out.put(det.run(x))
    q_out.put(None)
    threads[1].join()
    wall = time.perf_counter() - t0
    res = counter.results()
    bags = " ".join(f"{r['packet_count']}{'' if r['status'] == 'OK' else '(' + r['status'] + ')'}" for r in res)
    return dict(frames=n_done[0], pipeline_fps=round(n_done[0] / wall, 2), bags=bags)


def pipeline(det, video, conf, max_frames):
    from packet_counter.counter import BagCounter, CountConfig, open_video
    cfg = CountConfig(conf=conf)
    fps, W, H, frames = open_video(video)
    counter = BagCounter(cfg, fps=fps)
    n = 0
    t0 = time.perf_counter()
    for frame in frames:
        boxes, _ = detect(det, frame, conf)
        counter.update(n, boxes, H)
        n += 1
        if max_frames and n >= max_frames:
            break
    wall = time.perf_counter() - t0
    res = counter.results()
    bags = " ".join(f"{r['packet_count']}{'' if r['status'] == 'OK' else '(' + r['status'] + ')'}" for r in res)
    return dict(frames=n, pipeline_fps=round(n / wall, 2), bags=bags)


def npu_freq():
    try:
        f = glob.glob("/sys/class/devfreq/*npu*/cur_freq")[0]
        return f"{int(open(f).read()) // 1_000_000} MHz"
    except Exception:
        return "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rknn", nargs="*", default=[])
    ap.add_argument("--onnx", nargs="*", default=[])
    ap.add_argument("--threads", type=int, default=os.cpu_count())
    ap.add_argument("--iters", type=int, default=30)
    ap.add_argument("--conf", type=float, default=0.45)
    ap.add_argument("--test-dir", default=str(HERE / "training" / "dataset" / "test"))
    ap.add_argument("--pipeline", help="video for the full counting pipeline (8-bit H.264 recommended)")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--threaded", action="store_true", help="also run the overlapped 3-stage pipeline (YOLOX)")
    ap.add_argument("--out", default=str(HERE / "results" / "rk3566.md"))
    args = ap.parse_args()

    test_dir = Path(args.test_dir)
    sample = cv2.imread(str(sorted(test_dir.glob("*.jpg"))[0]))
    def make_rknn(p):
        if "_yolox_" in p:
            return YOLOXRKNN(p)
        return HybridDetector(p, head_for(p), args.threads) if "_backbone" in p else RKNNDetector(p)

    def make_onnx(p):
        return YOLOXONNX(p, args.threads) if "_yolox_" in p else ONNXDetector(p, args.threads)

    dets = [(p, lambda p=p: make_rknn(p)) for p in args.rknn] + [(p, lambda p=p: make_onnx(p)) for p in args.onnx]
    rows = []
    for path, make in dets:
        try:
            det = make()
            r = dict(model=det.name, input=det.res, size_mib=round(os.path.getsize(path) / 2**20, 1))
            r.update(speed(det, sample, args.iters))
            r.update(evaluate(det, test_dir, args.conf))
            if args.pipeline:
                r.update(pipeline(det, args.pipeline, args.conf, args.max_frames))
                if args.threaded and isinstance(det, YOLOXMixin):
                    p = pipeline_threaded(det, args.pipeline, args.conf, args.max_frames)
                    r.update(threaded_fps=p["pipeline_fps"], threaded_bags=p["bags"])
        except Exception as e:
            r = dict(model=Path(path).name, error=f"{type(e).__name__}: {str(e)[:200]}")
        rows.append(r)
        print(json.dumps(r), flush=True)

    md = [f"# Packet detector on {platform.node()}", "",
          f"Board: {open('/proc/device-tree/model').read().strip(chr(0)) if os.path.exists('/proc/device-tree/model') else platform.machine()}"
          f" | NPU clock now {npu_freq()} | CPU threads for ONNX Runtime: {args.threads}", "",
          "| Model | Input | Size (MiB) | Model (ms) | Model fps | Preprocess (ms) | Precision | Recall | F1 | Exact count | Count MAE |"
          + (" Pipeline fps | Bag counts |" if args.pipeline else "")
          + (" Threaded pipeline fps | Bag counts (threaded) |" if args.threaded else ""),
          "|---|---|---|---|---|---|---|---|---|---|---|" + ("---|---|" if args.pipeline else "")
          + ("---|---|" if args.threaded else "")]
    for r in rows:
        if "error" in r:
            md.append(f"| {r['model']} | FAILED: {r['error']} |")
            continue
        ms = f"{r['model_ms']}" + (f" ({r['npu_backbone_ms']} NPU + {r['cpu_head_ms']} CPU)" if "npu_backbone_ms" in r else "")
        line = (f"| {r['model']} | {r['input']} | {r['size_mib']} | {ms} | {r['model_fps']} | {r['preprocess_ms']} | "
                f"{r['precision']} | {r['recall']} | {r['f1']} | {r['exact_count']} | {r['count_mae']} |")
        if args.pipeline:
            line += f" {r.get('pipeline_fps')} | {r.get('bags')} |"
        if args.threaded:
            line += f" {r.get('threaded_fps', '-')} | {r.get('threaded_bags', '-')} |"
        md.append(line)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n")
    out.with_suffix(".json").write_text(json.dumps(rows, indent=1))
    print("\n".join(md))


if __name__ == "__main__":
    main()
