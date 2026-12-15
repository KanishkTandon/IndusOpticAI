"""Clean OWLv2 pseudo-labels with temporal voting.

Packets ride the conveyor, so a packet seen in frame t is also in frames t±k, just shifted.
We estimate the per-frame image shift (phase correlation), move neighbouring frames'
detections into frame t, cluster them, and keep a box only if enough frames agree.
This fills single-frame misses and removes one-off false positives.

Writes {frame: [[x1,y1,x2,y2], ...]} for the frames that should become training images.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def iomin(a, b):
    """Intersection over the smaller box."""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    return inter / (min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) + 1e-9)


ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True)
ap.add_argument("--raw", required=True, help="autolabel.py output for every frame")
ap.add_argument("--out", required=True)
ap.add_argument("--review", required=True)
ap.add_argument("--k", type=int, default=3, help="neighbours on each side")
ap.add_argument("--min-score", type=float, default=0.12)
ap.add_argument("--iou", type=float, default=0.5)
ap.add_argument("--iomin", type=float, default=0.55, help="drop a box this much inside another")
ap.add_argument("--vote",type=float, default=0.5, help="fraction of frames that must agree")
ap.add_argument("--every", type=int, default=2, help="emit labels for every Nth frame")
args = ap.parse_args()

raw = json.loads(Path(args.raw).read_text())
names = sorted(raw)
frames_dir = Path(args.frames)
H, W = cv2.imread(str(frames_dir / names[0])).shape[:2]

# --- per-frame shift between consecutive frames (packets move, camera wobbles) ---
# use the central strip (conveyor) so the static machine frame doesn't pull the estimate to 0
x0, x1c = int(0.2 * W), int(0.8 * W)
grays = [cv2.cvtColor(cv2.imread(str(frames_dir / n)), cv2.COLOR_BGR2GRAY)[:, x0:x1c].astype(np.float32) for n in names]
win = cv2.createHanningWindow((x1c - x0, H), cv2.CV_32F)
shift = [(0.0, 0.0)]
for a, b in zip(grays[:-1], grays[1:]):
    (dx, dy), _ = cv2.phaseCorrelate(a, b, win)
    shift.append((dx, dy))
cum = np.cumsum(np.array(shift), axis=0)  # position offset of frame i relative to frame 0


def det_list(n):
    return [d for d in raw[n] if d[4] >= args.min_score]


review = Path(args.review)
review.mkdir(parents=True, exist_ok=True)
out = {}
for t in range(0, len(names), args.every):
    cands = []  # (box_in_t_coords, score, source_frame)
    frames_used = []
    for s in range(max(0, t - args.k), min(len(names), t + args.k + 1)):
        dx, dy = cum[t] - cum[s]
        frames_used.append((s, dx, dy))
        for x1, y1, x2, y2, sc in det_list(names[s]):
            cands.append((np.array([x1 + dx, y1 + dy, x2 + dx, y2 + dy]), sc, s))
    cands.sort(key=lambda c: -c[1])
    clusters = []
    for box, sc, s in cands:
        for c in clusters:
            if iou(c["ref"], box) > args.iou and s not in c["frames"]:
                c["boxes"].append(box); c["scores"].append(sc); c["frames"].add(s)
                break
        else:
            clusters.append({"ref": box, "boxes": [box], "scores": [sc], "frames": {s}})
    keep = []
    for c in clusters:
        b = np.median(np.array(c["boxes"]), axis=0)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        # how many frames could have seen this packet (its centre inside that frame)?
        visible = sum(1 for s, dx, dy in frames_used if 0 <= cy - dy < H and 0 <= cx - dx < W)
        if len(c["frames"]) >= max(2, args.vote * visible):
            b = np.clip(b, [0, 0, 0, 0], [W, H, W, H])
            if b[2] - b[0] > 40 and b[3] - b[1] > 25:
                keep.append((b, len(c["frames"]) + float(np.mean(c["scores"]))))
    # final suppression between fused boxes: strongest agreement first; drop a box if most
    # of it lies inside an already kept box (shiny packets often get a 2nd, nested box)
    keep.sort(key=lambda kb: -kb[1])
    final = []
    for b, _ in keep:
        if all(iou(b, f) < args.iou and iomin(b, f) < args.iomin for f in final):
            final.append(b)
    out[names[t]] = [[round(float(v), 1) for v in b] for b in final]
    vis = cv2.imread(str(frames_dir / names[t]))
    for b in final:
        cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (0, 200, 0), 2)
    cv2.putText(vis, f"{len(final)}", (10, 40), 0, 1.2, (0, 200, 0), 3)
    cv2.imwrite(str(review / names[t]), vis)

Path(args.out).write_text(json.dumps(out, indent=1))
print("frames labelled:", len(out), " mean boxes/frame:", round(np.mean([len(v) for v in out.values()]), 1))
print("median |dy| per frame:", round(float(np.median(np.abs(np.array(shift)[1:, 1]))), 1), "px")
