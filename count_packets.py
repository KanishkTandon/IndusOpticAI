"""Count biscuit packets in each outer bag on the conveyor.

Default backend is OpenVINO (CPU), which needs only openvino + numpy + opencv.

Examples:
  python count_packets.py --source sample\\sample.mp4                       # OpenVINO INT8 on CPU
  python count_packets.py --source sample\\sample.mp4 --precision fp32
  python count_packets.py --source 0 --show                                  # live camera 0
  python count_packets.py --source video.mp4 --backend pytorch        # needs rfdetr (see requirements-pc.txt)

Outputs (in --out): annotated.mp4 and bag_counts.csv (one row per bag).
"""
import argparse
import csv
import time
from pathlib import Path

import cv2

from packet_counter import (PRECISIONS, BagCounter, CountConfig, TorchDetector, draw, model_path_for,
                            open_detector, open_video)

HERE = Path(__file__).resolve().parent


def build_detector(args):
    if args.backend == "pytorch":
        return TorchDetector(args.weights)
    xml = Path(args.model) if args.model else model_path_for(args.precision, args.models_dir)
    return open_detector(xml, device=args.device, threads=args.threads)  # RF-DETR or YOLOX


def run(source, detector, cfg: CountConfig, out_dir: Path | None = None, write_video=True, show=False, quiet=False):
    fps, W, H, frames = open_video(str(source))
    counter = BagCounter(cfg, fps=fps)
    writer = None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    if out_dir and write_video:
        writer = cv2.VideoWriter(str(out_dir / "annotated.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    t0, det_time, fi = time.time(), 0.0, -1
    for fi, frame in enumerate(frames):
        td = time.perf_counter()
        boxes, _ = detector.predict(frame, cfg.conf)
        det_time += time.perf_counter() - td
        bags = counter.update(fi, boxes, H)
        if writer or show:
            vis = draw(frame, boxes, bags, counter)
            if writer:
                writer.write(vis)
            if show:
                cv2.imshow("packet counter (q to quit)", cv2.resize(vis, (W // 2, H // 2)))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        if not quiet and fi % 200 == 0:
            print(f"frame {fi}", flush=True)
    if writer:
        writer.release()
    if show:
        cv2.destroyAllWindows()
    n = fi + 1
    stats = {"frames": n, "pipeline_fps": n / (time.time() - t0), "model_ms": 1000 * det_time / max(n, 1)}
    rows = counter.results()
    if out_dir:
        with open(out_dir / "bag_counts.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["bag_id"])
            w.writeheader()
            w.writerows(rows)
    return rows, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, help="video file, or camera index such as 0")
    ap.add_argument("--out", default="output", help="folder for annotated.mp4 + bag_counts.csv")
    ap.add_argument("--no-video", action="store_true", help="only write the CSV (faster)")
    ap.add_argument("--show", action="store_true", help="show a live window")
    ap.add_argument("--backend", choices=["openvino", "pytorch"], default="openvino")
    ap.add_argument("--precision", choices=PRECISIONS, default="int8", help="OpenVINO model to use")
    ap.add_argument("--model", help="explicit OpenVINO .xml (overrides --precision)")
    ap.add_argument("--models-dir", default=str(HERE / "models" / "openvino"))
    ap.add_argument("--device", default="CPU", help="OpenVINO device: CPU, GPU, NPU, AUTO")
    ap.add_argument("--threads", type=int, help="limit OpenVINO CPU threads")
    ap.add_argument("--weights", default=str(HERE / "models" / "pytorch" / "packet_rfdetr_s.pth"),
                    help="PyTorch checkpoint for --backend pytorch")
    d = CountConfig()
    ap.add_argument("--expected", type=int, default=d.expected, help="packets in a full bag")
    ap.add_argument("--conf", type=float, default=d.conf, help="detection score threshold")
    ap.add_argument("--min-agreement", type=float, default=d.min_agreement,
                    help="vote share below which a bag is marked CHECK")
    ap.add_argument("--gap", type=float, default=d.gap, help="min empty pixels between bags")
    ap.add_argument("--edge", type=float, default=d.edge, help="margin for 'bag fully visible'")
    args = ap.parse_args()

    cfg = CountConfig(expected=args.expected, conf=args.conf, gap=args.gap, edge=args.edge,
                      min_agreement=args.min_agreement)
    detector = build_detector(args)
    print("detector:", detector.name)
    out = Path(args.out)
    rows, stats = run(args.source, detector, cfg, out, write_video=not args.no_video, show=args.show)
    for r in rows:
        print(f"bag {r['bag_id']:>3}  t={r['time_s']:>6}s  count={r['packet_count']:>3}  "
              f"agreement={r['agreement']:.2f}  {r['status']}")
    print(f"{len(rows)} bags | {stats['frames']} frames | model {stats['model_ms']:.1f} ms/frame | "
          f"pipeline {stats['pipeline_fps']:.1f} fps | results in {out}")


if __name__ == "__main__":
    main()
