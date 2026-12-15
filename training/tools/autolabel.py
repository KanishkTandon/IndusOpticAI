"""Pseudo-label packets in every frame with OWLv2 (zero-shot, Apache-2.0).

Writes data/autolabels.json: {frame_name: [[x1,y1,x2,y2,score], ...]} and review images.
Only used to bootstrap labels; the deployed model is RF-DETR trained on the cleaned labels.
"""
import argparse
import json
from pathlib import Path

import cv2
import torch
import torchvision
from PIL import Image
from transformers import Owlv2ForObjectDetection, Owlv2Processor

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--review", required=True)
ap.add_argument("--thr", type=float, default=0.15)
ap.add_argument("--only", nargs="*", help="subset of frame names (probe)")
ap.add_argument("--model", default="google/owlv2-base-patch16-ensemble")
args = ap.parse_args()

dev = "cuda" if torch.cuda.is_available() else "cpu"
proc = Owlv2Processor.from_pretrained(args.model)
model = Owlv2ForObjectDetection.from_pretrained(args.model).to(dev).eval()
texts = [["a biscuit packet", "a yellow snack packet", "a silver foil packet"]]

review = Path(args.review)
review.mkdir(parents=True, exist_ok=True)
labels = {}
for fp in sorted(Path(args.frames).glob("*.jpg")):
    if args.only and fp.name not in args.only:
        continue
    img = Image.open(fp).convert("RGB")
    W, H = img.size
    inp = proc(text=texts, images=img, return_tensors="pt").to(dev)
    with torch.no_grad():
        out = model(**inp)
    S = max(W, H)  # OWLv2 pads to a square
    r = proc.post_process_grounded_object_detection(out, threshold=args.thr, target_sizes=torch.tensor([[S, S]]))[0]
    boxes, scores = r["boxes"].cpu(), r["scores"].cpu()
    keep = torchvision.ops.nms(boxes, scores, 0.4) if len(boxes) else torch.empty(0, dtype=torch.long)
    dets = []
    for i in keep.tolist():
        x1, y1, x2, y2 = boxes[i].tolist()
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(W, x2), min(H, y2)
        w, h = x2 - x1, y2 - y1
        # drop whole-bag boxes and slivers
        if w <= 0 or h <= 0 or w > 0.45 * W or h > 0.25 * H or w < 40 or h < 25:
            continue
        dets.append([round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1), round(float(scores[i]), 3)])
    labels[fp.name] = dets
    vis = cv2.imread(str(fp))
    for x1, y1, x2, y2, s in dets:
        cv2.rectangle(vis, (int(x1), int(y1)), (int(x2), int(y2)), (0, 0, 255), 2)
    cv2.putText(vis, f"{len(dets)}", (10, 40), 0, 1.2, (0, 0, 255), 3)
    cv2.imwrite(str(review / fp.name), vis)
    print(fp.name, len(dets), flush=True)

Path(args.out).write_text(json.dumps(labels, indent=1))

