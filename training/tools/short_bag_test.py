"""Synthetic 'missing packet' test.

The sample video only has full bags, so we fake short bags: erase one labelled packet
(inpainting) from a full-bag frame and check the detector's count drops by one.
"""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np
from rfdetr import RFDETRSmall

ap = argparse.ArgumentParser()
ap.add_argument("--weights", required=True)
ap.add_argument("--frames", required=True)
ap.add_argument("--labels", required=True)
ap.add_argument("--names", nargs="+", required=True, help="frames showing one full bag")
ap.add_argument("--trials", type=int, default=5, help="packets removed per frame (one at a time)")
ap.add_argument("--conf", type=float, default=0.45)
ap.add_argument("--out", default="results/short_bag_test")
args = ap.parse_args()

random.seed(0)
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
model = RFDETRSmall.from_checkpoint(args.weights, trust_checkpoint=True).inference(compile=False)
labels = json.loads(Path(args.labels).read_text())


def count(img):
    return len(model.predict(img[:, :, ::-1].copy(), threshold=args.conf))


ok = total = 0
for name in args.names:
    img = cv2.imread(str(Path(args.frames) / name))
    base = count(img)
    for k, (x1, y1, x2, y2) in enumerate(random.sample(labels[name], args.trials)):
        mask = np.zeros(img.shape[:2], np.uint8)
        cv2.rectangle(mask, (int(x1), int(y1)), (int(x2), int(y2)), 255, -1)
        edited = cv2.inpaint(img, mask, 9, cv2.INPAINT_TELEA)
        n = count(edited)
        total += 1
        ok += n == base - 1
        print(f"{name} removed packet {k}: full={base} -> after removal={n} {'PASS' if n == base - 1 else 'FAIL'}")
        if k == 0:
            cv2.imwrite(str(out / f"{Path(name).stem}_removed.jpg"), edited)
print(f"{ok}/{total} removals detected as exactly one packet fewer")
