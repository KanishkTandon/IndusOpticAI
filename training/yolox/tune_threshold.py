"""Pick each model's detection threshold on the validation frames (not the test frames).

  python training/yolox/tune_threshold.py models/openvino_yolox_nano/int8 models/openvino/int8 ...

Prints F1 / exact-count rate per threshold and the best one (most exact-count frames, then F1).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from benchmark import iou_matrix, load_test_set  # noqa: E402
from packet_counter import model_path_for, open_detector  # noqa: E402

THRESHOLDS = [0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7]


def scores_at(dets, gts, thr):
    tp = fp = fn = exact = 0
    for (boxes, scores), gt in zip(dets, gts):
        pred = boxes[scores > thr]
        exact += len(pred) == len(gt)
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
    return 2 * p * r / max(p + r, 1e-9), exact / len(gts)


def main():
    val = load_test_set(ROOT / "training" / "dataset" / "valid")
    imgs = [cv2.imread(str(p)) for p, _ in val]
    gts = [g for _, g in val]
    best = {}
    for d in sys.argv[1:]:
        det = open_detector(model_path_for("int8", d))
        dets = [det.predict(im, min(THRESHOLDS) - 0.01) for im in imgs]
        rows = [(t, *scores_at(dets, gts, t)) for t in THRESHOLDS]
        t, f1, ex = max(rows, key=lambda r: (r[2], r[1]))
        best[d] = t
        print(f"{d}: " + "  ".join(f"{t:.2f}:F1 {f:.3f}/exact {e:.0%}" for t, f, e in rows))
        print(f"  -> best threshold {t} (val F1 {f1:.3f}, exact {ex:.0%})")
    print(json.dumps(best))


if __name__ == "__main__":
    main()
