"""Bag-level counting logic, independent of which detector produced the packet boxes.

  1. group packet boxes into bags by empty vertical gaps (bags are separated by empty belt)
  2. track bags across frames with an IoU tracker (bags only slide along the conveyor)
  3. while a bag is fully in view, record its packet count for that frame
  4. majority vote -> OK / SHORT / OVER, or CHECK when the frames disagree too much
     (single frames often flicker by one packet: a half-hidden packet scored just under the threshold, or a
     weak box on the overlap of two packets. A clear majority with nearly all frames within +-1 still counts.)
"""
from __future__ import annotations

import shutil
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import cv2
import numpy as np

PALETTE = [(255, 99, 71), (60, 179, 113), (30, 144, 255), (238, 130, 238), (255, 165, 0), (0, 206, 209)]


@dataclass
class CountConfig:
    expected: int = 30          # packets in a full bag
    conf: float = 0.45          # detector score threshold
    gap: float = 40             # min empty pixels between two bags
    edge: float = 25            # bag must be this far from top/bottom edge to be "fully visible"
    min_packets: int = 6        # ignore groups smaller than this
    min_agreement: float = 0.6  # a majority with at least this vote share decides the bag
    flicker_agreement: float = 0.5  # ...or this share, if the majority is unique and nearly all votes are close:
    flicker_tolerance: int = 1      #    within this many packets of the majority
    flicker_share: float = 0.9      #    in at least this share of the frames
    exit_frames: int = 3        # live mode: a bag is decided this many frames after it was last fully visible
    min_frames: int = 3         # live mode: bags counted in fewer full frames than this are CHECK


def group_into_bags(boxes: np.ndarray, gap_px: float) -> list[np.ndarray]:
    """Split packet boxes into bags wherever there is an empty vertical gap > gap_px."""
    if len(boxes) == 0:
        return []
    order = np.argsort(boxes[:, 1])
    groups, cur, cur_bottom = [], [order[0]], boxes[order[0], 3]
    for i in order[1:]:
        if boxes[i, 1] - cur_bottom > gap_px:
            groups.append(np.array(cur))
            cur, cur_bottom = [i], boxes[i, 3]
        else:
            cur.append(i)
            cur_bottom = max(cur_bottom, boxes[i, 3])
    groups.append(np.array(cur))
    return groups


class BagTracker:
    """Minimal IoU tracker: bags only slide along the conveyor, so greedy IoU matching is enough."""

    def __init__(self, min_iou=0.3, max_lost=15):
        self.min_iou, self.max_lost = min_iou, max_lost
        self.tracks: dict[int, dict] = {}
        self.next_id = 1

    @staticmethod
    def _iou(a, b):
        ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        inter = ix * iy
        return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)

    def update(self, boxes: np.ndarray) -> list[int]:
        pairs = sorted(((self._iou(t["box"], b), tid, j) for tid, t in self.tracks.items() for j, b in enumerate(boxes)),
                       reverse=True)
        ids, used = [None] * len(boxes), set()
        for score, tid, j in pairs:
            if score < self.min_iou:
                break
            if tid in used or ids[j] is not None:
                continue
            ids[j] = tid
            used.add(tid)
        for tid in list(self.tracks):
            if tid not in used:
                self.tracks[tid]["lost"] += 1
                if self.tracks[tid]["lost"] > self.max_lost:
                    del self.tracks[tid]
        for j, b in enumerate(boxes):
            if ids[j] is None:
                ids[j] = self.next_id
                self.next_id += 1
            self.tracks[ids[j]] = {"box": b, "lost": 0}
        return ids


def verdict(frame_counts: list[int], cfg: CountConfig) -> tuple[int, str, float]:
    ranked = Counter(frame_counts).most_common()
    final, votes = ranked[0]
    agreement = votes / len(frame_counts)
    unique = len(ranked) == 1 or ranked[1][1] < votes
    close = sum(1 for c in frame_counts if abs(c - final) <= cfg.flicker_tolerance) / len(frame_counts)
    decided = agreement >= cfg.min_agreement or (
        unique and agreement >= cfg.flicker_agreement and close >= cfg.flicker_share)
    if not decided:
        status = "CHECK"
    else:
        status = "OK" if final == cfg.expected else ("SHORT" if final < cfg.expected else "OVER")
    return final, status, agreement


@dataclass
class BagCounter:
    cfg: CountConfig
    fps: float = 30.0
    counts: dict = field(default_factory=lambda: defaultdict(list))
    first_seen: dict = field(default_factory=dict)
    last_seen: dict = field(default_factory=dict)

    def __post_init__(self):
        self.tracker = BagTracker(max_lost=int(self.fps // 2))
        self.last_full: dict = {}
        self.decided: set = set()

    def finished(self, fi: int, flush: bool = False) -> list[dict]:
        """Live mode: bags decided at frame fi (each bag is returned exactly once).

        A bag is decided `exit_frames` frames after it was last fully visible, i.e. as soon as it starts
        to leave the view (or its track is lost). flush=True decides every remaining bag (end of video).
        """
        rows = []
        for tid, c in self.counts.items():
            if not c or tid in self.decided:
                continue
            if not flush and fi - self.last_full.get(tid, fi) < self.cfg.exit_frames:
                continue
            self.decided.add(tid)
            final, status, agreement = verdict(c, self.cfg)
            if len(c) < self.cfg.min_frames:
                status = "CHECK"
            rows.append({"bag_id": tid, "decided_frame": fi, "time_s": round(self.first_seen[tid] / self.fps, 2),
                         "packet_count": final, "agreement": round(agreement, 2), "frames_counted": len(c),
                         "status": status})
        return rows

    def update(self, fi: int, boxes: np.ndarray, frame_h: int):
        """Feed one frame's packet boxes. Returns [(bag_id, packet_idx, bag_box, fully_visible), ...]."""
        groups = [g for g in group_into_bags(boxes, self.cfg.gap) if len(g) >= self.cfg.min_packets]
        bag_boxes = np.array([[boxes[g, 0].min(), boxes[g, 1].min(), boxes[g, 2].max(), boxes[g, 3].max()]
                              for g in groups]).reshape(-1, 4)
        out = []
        for g, bb, tid in zip(groups, bag_boxes, self.tracker.update(bag_boxes)):
            full = bb[1] > self.cfg.edge and bb[3] < frame_h - self.cfg.edge
            self.first_seen.setdefault(tid, fi)
            self.last_seen[tid] = fi
            if full:
                self.counts[tid].append(len(g))
                self.last_full[tid] = fi
            out.append((tid, g, bb, full))
        return out

    def label(self, tid: int, visible: int) -> str:
        if self.counts[tid]:
            final, status, _ = verdict(self.counts[tid], self.cfg)
            return f"Bag {tid}: {final} pkts [{status}]"
        return f"Bag {tid}: {visible} visible (partial)"

    def results(self) -> list[dict]:
        rows = []
        for tid, c in sorted(self.counts.items(), key=lambda kv: self.first_seen[kv[0]]):
            if not c:
                continue
            final, status, agreement = verdict(c, self.cfg)
            rows.append({
                "bag_id": tid, "first_frame": self.first_seen[tid], "last_frame": self.last_seen[tid],
                "time_s": round(self.first_seen[tid] / self.fps, 2), "packet_count": final,
                "agreement": round(agreement, 2), "frames_counted": len(c), "status": status,
            })
        return rows


def draw(frame: np.ndarray, boxes: np.ndarray, bags, counter: BagCounter) -> np.ndarray:
    vis = frame.copy()
    H = vis.shape[0]
    for tid, g, (x1, y1, x2, y2), full in bags:
        col = PALETTE[tid % len(PALETTE)]
        for i in g:
            b = boxes[i].astype(int)
            cv2.rectangle(vis, (b[0], b[1]), (b[2], b[3]), col, 2)
        cv2.rectangle(vis, (int(x1) - 6, int(y1) - 6), (int(x2) + 6, int(y2) + 6), col, 3 if full else 1)
        text = counter.label(tid, len(g))
        ty = int(np.clip(y1 + 40, 40, H - 10))
        cv2.rectangle(vis, (10, ty - 32), (10 + 16 * len(text), ty + 8), (0, 0, 0), -1)
        cv2.putText(vis, text, (16, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.9, col, 2)
    return vis


def open_video(source: str):
    """Yield (fps, width, height, frame iterator).

    Files are decoded with ffmpeg when available: the sample is a 10-bit HDR phone video and
    OpenCV converts its colours differently from the frames the model was trained on.
    Cameras (an integer index) use OpenCV.
    """
    cam = source.isdigit()
    cap = cv2.VideoCapture(int(source) if cam else source)
    if not cap.isOpened():
        raise RuntimeError(f"cannot open video source {source}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if cam or not shutil.which("ffmpeg"):
        def frames():
            try:
                while True:
                    ok, f = cap.read()
                    if not ok:
                        break
                    yield f
            finally:
                cap.release()
        return fps, W, H, frames()
    cap.release()

    def ff_frames():
        proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", source, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                                stdout=subprocess.PIPE)
        size = W * H * 3
        try:
            while True:
                buf = proc.stdout.read(size)
                if len(buf) < size:
                    break
                yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        finally:
            proc.stdout.close()
            proc.kill()
            proc.wait()
    return fps, W, H, ff_frames()
