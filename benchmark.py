"""Compare the OpenVINO FP32 / FP16 / INT8 models (and optionally PyTorch) on:

  1. detection accuracy on the held-out test frames (precision / recall / F1 at IoU 0.5,
     and per-frame packet-count error) against the test labels
  2. model latency on this machine's CPU
  3. the full bag-counting pipeline on a video

Writes a markdown report.

Example:
  python benchmark.py                                   # OpenVINO FP32/FP16/INT8 on CPU
  python benchmark.py --torch-weights models\\pytorch\\packet_rfdetr_s.pth   # + PyTorch (training env)
"""
import argparse
import json
import platform
import time
from pathlib import Path

import cv2
import numpy as np

from count_packets import run
from packet_counter import PRECISIONS, CountConfig, TorchDetector, model_path_for, open_detector

HERE = Path(__file__).resolve().parent


def load_test_set(test_dir: Path):
    coco = json.loads((test_dir / "_annotations.coco.json").read_text())
    gts = {im["id"]: [] for im in coco["images"]}
    for a in coco["annotations"]:
        x, y, w, h = a["bbox"]
        gts[a["image_id"]].append([x, y, x + w, y + h])
    return [(test_dir / im["file_name"], np.array(gts[im["id"]], np.float32).reshape(-1, 4)) for im in coco["images"]]


def iou_matrix(a, b):
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    area = lambda x: (x[:, 2] - x[:, 0]) * (x[:, 3] - x[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def evaluate(detector, test_set, conf):
    tp = fp = fn = 0
    count_err, times = [], []
    for path, gt in test_set:
        img = cv2.imread(str(path))
        t = time.perf_counter()
        pred, _ = detector.predict(img, conf)
        times.append(time.perf_counter() - t)
        count_err.append(abs(len(pred) - len(gt)))
        matched = set()
        if len(pred) and len(gt):
            ious = iou_matrix(pred, gt)
            for i in np.argsort(-ious.max(1)):  # greedy one-to-one matching
                cand = ious[i].copy()
                cand[list(matched)] = -1
                j = int(cand.argmax())
                if cand[j] >= 0.5:
                    matched.add(j)
        tp += len(matched)
        fp += len(pred) - len(matched)
        fn += len(gt) - len(matched)
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return {"precision": p, "recall": r, "f1": 2 * p * r / max(p + r, 1e-9),
            "count_mae": float(np.mean(count_err)), "exact_count_frames": float(np.mean(np.array(count_err) == 0))}


def latency(detector, img, n=50):
    for _ in range(5):
        detector.predict(img)
    t = time.perf_counter()
    for _ in range(n):
        detector.predict(img)
    return 1000 * (time.perf_counter() - t) / n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=str(HERE / "sample" / "sample.mp4"))
    ap.add_argument("--test-dir", default=str(HERE / "training" / "dataset" / "test"))
    ap.add_argument("--models-dir", default=str(HERE / "models" / "openvino"))
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--torch-weights", help="also benchmark the PyTorch checkpoint (CUDA if available)")
    ap.add_argument("--out", default=str(HERE / "results" / "benchmark.md"))
    ap.add_argument("--conf", type=float, help="detection threshold (default: CountConfig's)")
    ap.add_argument("--precisions", nargs="+", default=list(PRECISIONS), choices=PRECISIONS)
    args = ap.parse_args()

    cfg = CountConfig(conf=args.conf) if args.conf else CountConfig()
    test_set = load_test_set(Path(args.test_dir))
    sample_img = cv2.imread(str(test_set[0][0]))
    rows = []
    candidates = [(f"OpenVINO {p.upper()} ({args.device})", p) for p in args.precisions]
    if args.torch_weights:
        candidates.append(("PyTorch FP32 (CUDA)", "torch"))
    for label, key in candidates:
        if key == "torch":
            det, size = TorchDetector(args.torch_weights), Path(args.torch_weights).stat().st_size
        else:
            xml = model_path_for(key, args.models_dir)
            det = open_detector(xml, device=args.device)
            size = xml.stat().st_size + xml.with_suffix(".bin").stat().st_size
        print("benchmarking", label, flush=True)
        acc = evaluate(det, test_set, cfg.conf)
        ms = latency(det, sample_img)
        bags, stats = run(args.video, det, cfg, out_dir=None, quiet=True)
        rows.append({"model": label, "size_mb": size / 1e6, "latency_ms": ms, **acc,
                     "pipeline_fps": stats["pipeline_fps"],
                     "bags": " ".join(f"{b['packet_count']}{'' if b['status'] == 'OK' else '(' + b['status'] + ')'}"
                                      for b in bags)})
        print(json.dumps(rows[-1], indent=1), flush=True)

    import openvino as ov
    try:
        dev_name = ov.Core().get_property(args.device, "FULL_DEVICE_NAME").strip()
    except Exception:
        dev_name = platform.processor() or platform.machine()
    md = [f"# OpenVINO benchmark\n",
          f"Device: {args.device} = {dev_name} | {platform.system()} | OpenVINO {ov.__version__.split('-')[0]}\n",
          f"Test set: {len(test_set)} held-out frames, {sum(len(g) for _, g in test_set)} labelled packets. "
          f"Video: {Path(args.video).name}. Threshold {cfg.conf}.\n",
          "| Model | Size (MB) | Latency (ms/frame) | Precision | Recall | F1 | Frames with exact count | "
          "Count error (packets/frame) | Pipeline fps | Bag counts |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['model']} | {r['size_mb']:.0f} | {r['latency_ms']:.0f} | {r['precision']:.3f} | "
                  f"{r['recall']:.3f} | {r['f1']:.3f} | {r['exact_count_frames']:.0%} | {r['count_mae']:.2f} | "
                  f"{r['pipeline_fps']:.1f} | {r['bags']} |")
    md.append("\nLabels are auto-generated (OWLv2 + temporal voting), so accuracy is measured against pseudo-labels. "
              "Pipeline fps includes ffmpeg decoding and the counting logic, without writing video.")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n")
    (out.with_suffix(".json")).write_text(json.dumps(rows, indent=1))
    print("\n".join(md))


if __name__ == "__main__":
    main()
