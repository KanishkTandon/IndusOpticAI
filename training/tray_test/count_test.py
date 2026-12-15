"""Count every group in a video with a 2-class (packet, group) YOLOX model. Laptop test only.

line=tray: cut y 480:1420, rotate 90 CW, scale 0.5 (as in training); groups travel bottom -> top and are
           still being filled by hand in the bottom part, so a group is only counted while its whole box
           is above --zone (fraction of height) and clear of the top edge.
line=bag : frames as they are; a bag is counted while fully inside the frame (edge margin).
Each tracked group gets the majority count of its counted frames. Also reports the old gap rule on the same
packets, for comparison."""
import os, sys, json, argparse, collections, av, cv2, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from torch_yolox import TorchYOLOX
from groups import group_boxes
sys.path.insert(0, os.environ["PC_ROOT"])
from packet_counter.counter import verdict, CountConfig  # the board's OK rule

ap = argparse.ArgumentParser()
ap.add_argument("--exp"); ap.add_argument("--ckpt"); ap.add_argument("--video"); ap.add_argument("--line", choices=["tray", "bag"])
ap.add_argument("--size", default="640x256", help="model input HxW")
ap.add_argument("--conf", type=float, default=0.45); ap.add_argument("--gconf", type=float, default=0.5)
ap.add_argument("--zone", type=float, default=0.6); ap.add_argument("--edge", type=float, default=15)
ap.add_argument("--gap", type=float, default=10); ap.add_argument("--every", type=int, default=1)
ap.add_argument("--save", help="write an annotated mp4 here")
ap.add_argument("--expected", type=int, default=30)
a = ap.parse_args()
H_, W_ = map(int, a.size.split("x"))
det = TorchYOLOX(a.exp, a.ckpt, size=(H_, W_), conf=0.1)


def iou(p, q):
    ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = ix * iy
    return i / ((p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - i + 1e-9)


class Tracker:
    def __init__(self, name):
        self.name, self.tracks, self.done, self.nid = name, {}, [], 1

    def step(self, boxes_counts, frame_i, H):
        used = set()
        for tid, t in list(self.tracks.items()):
            best, bj = 0.3, None
            for j, (b, c, ok) in enumerate(boxes_counts):
                if j not in used and iou(t["box"], b) > best:
                    best, bj = iou(t["box"], b), j
            if bj is None:
                t["lost"] += 1
                if t["lost"] > 10:
                    self.finish(tid)
                continue
            used.add(bj)
            b, c, ok = boxes_counts[bj]
            t.update(box=b, lost=0)
            if ok:
                t["votes"].append(c); t["frames"].append(frame_i)
        for j, (b, c, ok) in enumerate(boxes_counts):
            if j not in used:
                self.tracks[self.nid] = {"box": b, "lost": 0, "votes": [c] if ok else [], "frames": [frame_i] if ok else [], "start": frame_i}
                self.nid += 1

    def finish(self, tid):
        t = self.tracks.pop(tid)
        if len(t["votes"]) >= 3:
            cnt = collections.Counter(t["votes"])
            c = cnt.most_common(1)[0]
            # misses are the usual error (half-hidden packets), so prefer the highest count seen in >= 25% of frames
            high = max(k for k, v in cnt.items() if v >= 0.25 * len(t["votes"]))
            st = verdict(t["votes"], CountConfig(expected=a.expected))[1]
            self.done.append({"status": st, "count": c[0], "count_high": high, "agree": round(c[1] / len(t["votes"]), 2), "n": len(t["votes"]),
                              "first": t["frames"][0], "last": t["frames"][-1], "hist": dict(collections.Counter(t["votes"]))})

    def close(self):
        for tid in list(self.tracks):
            self.finish(tid)


c = av.open(a.video); c.streams.video[0].thread_type = "AUTO"
fps = float(c.streams.video[0].average_rate)
trk_model, trk_gap = Tracker("model groups"), Tracker("gap rule")
writer = None
for i, fr in enumerate(c.decode(video=0)):
    if i % a.every:
        continue
    img = fr.to_ndarray(format="bgr24")
    if a.line == "tray":
        img = cv2.resize(cv2.rotate(img[480:1420], cv2.ROTATE_90_CLOCKWISE), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    H, W = img.shape[:2]
    d = det(img)
    P = d[(d[:, 5] == 0) & (d[:, 4] >= a.conf)]
    G = d[(d[:, 5] == 1) & (d[:, 4] >= a.gconf)]
    pc = np.stack([(P[:, 0] + P[:, 2]) / 2, (P[:, 1] + P[:, 3]) / 2], 1) if len(P) else np.zeros((0, 2))
    zone_y = a.zone * H if a.line == "tray" else H - a.edge

    def countable(b):
        return b[1] > a.edge and b[3] < zone_y

    # model groups: packets whose centre is inside the group box (each packet to one group: largest overlap)
    owner = -np.ones(len(P), int)
    for k, g in enumerate(G):
        inside = (pc[:, 0] >= g[0] - 4) & (pc[:, 0] <= g[2] + 4) & (pc[:, 1] >= g[1] - 4) & (pc[:, 1] <= g[3] + 4)
        owner[inside & (owner < 0)] = k
    mg = [(g[:4].tolist(), int((owner == k).sum()), countable(g)) for k, g in enumerate(G)]
    trk_model.step(mg, i, H)
    gg = [(b, n, countable(b)) for b, n in group_boxes(P[:, :4].tolist(), a.gap, W=W, H=H)] if len(P) else []
    trk_gap.step(gg, i, H)

    if a.save:
        vis = img.copy()
        for p in P:
            cv2.rectangle(vis, (int(p[0]), int(p[1])), (int(p[2]), int(p[3])), (0, 200, 0), 1)
        for b, n, ok in mg:
            col = (255, 0, 255) if ok else (160, 160, 160)
            cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), col, 3)
            cv2.putText(vis, str(n), (int(b[0]) + 6, int(b[1]) + 40), 0, 1.3, col, 3)
        if a.line == "tray":
            cv2.line(vis, (0, int(zone_y)), (W, int(zone_y)), (0, 165, 255), 2)
        if writer is None:
            writer = cv2.VideoWriter(a.save, cv2.VideoWriter_fourcc(*"mp4v"), fps / a.every, (W, H))
        writer.write(vis)
if writer:
    writer.release()
trk_model.close(); trk_gap.close()
for t in (trk_model, trk_gap):
    sc = collections.Counter(g["status"] for g in t.done)
    print(f"{t.name:12s} [board rule]: {len(t.done)} groups: " + ", ".join(f"{k} {v}" for k, v in sorted(sc.items())))
    for key, rule in (("count", "most common"), ("count_high", "high >=25%")):
        counts = collections.Counter(g[key] for g in t.done)
        ok = counts[a.expected]
        print(f"{t.name:12s} [{rule}]: {len(t.done)} groups, {ok} at {a.expected}, others {sorted((k, v) for k, v in counts.items() if k != a.expected)}")
json.dump({"model": trk_model.done, "gap": trk_gap.done, "fps": fps}, open(os.path.splitext(a.save or a.video)[0] + ".groups.json" if a.save else "last_groups.json", "w"), indent=0)
