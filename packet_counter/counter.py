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
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field

import cv2
import numpy as np

PALETTE = [(255, 99, 71), (60, 179, 113), (30, 144, 255), (238, 130, 238), (255, 165, 0), (0, 206, 209)]


@dataclass
class CountConfig:
    expected: int = 30          # packets in a full bag
    conf: float = 0.45          # detector score threshold
    gap: float = 40             # min empty pixels between two bags
    gap_ratio: float = 0.42     # ... or this many packet heights, if more (40 px was 0.42 packets on the 720p camera)
    edge: float = 25            # bag must be this far from top/bottom edge to be "fully visible"
    min_packets: int = 6        # ignore groups smaller than this
    min_agreement: float = 0.6  # a majority with at least this vote share decides the bag
    flicker_agreement: float = 0.5  # ...or this share, if the majority is unique and nearly all votes are close:
    flicker_tolerance: int = 1      #    within this many packets of the majority
    flicker_share: float = 0.9      #    in at least this share of the frames
    exit_frames: int = 3        # live mode: a bag is decided this many frames after it was last fully visible
    min_frames: int = 3         # live mode: bags counted in fewer full frames than this are CHECK
    lost_s: float = 1.0         # a hidden bag keeps its id for this long (s)
    merge_ratio: float = 1.10   # groups that together fit in this x a normal bag's height are one bag
    split_ratio: float = 1.60   # a group taller than this x a normal bag's height is two bags touching
    full_height: float = 0.80   # near the edge bags come in from, "fully visible" also needs this x a normal bag's
    edge_zone: float = 0.25     # height (an entering part whose edge row is not detected can look complete); "near"
                                # = its leading edge within edge_zone x a normal bag's height of that frame edge
    unseen_check: float = 0.5   # a bag that passes without ever being fully visible gives a CHECK if it showed at
                                # least this x expected packets (it is never let through without a result)
    flip_s: float = 2.0         # the belt direction only changes after the speed has pointed the other way this long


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
    """IoU tracker with a motion prediction: bags only slide along the conveyor at a steady speed.

    A track that is not seen (e.g. a hand covers the bag) is predicted forward at the belt speed, so the bag
    keeps its id when it reappears up to `max_lost` frames later. Frame indices may skip (frames dropped to
    catch up with a live stream): prediction uses the real frame gap.
    """

    def __init__(self, min_iou=0.3, max_lost=15, first_id=1):
        self.min_iou, self.max_lost = min_iou, max_lost
        self.tracks: dict[int, dict] = {}   # tid -> {"box", "fi" (frame last seen)}
        self.next_id = first_id
        self.v = np.zeros(2, np.float32)    # belt speed (dx, dy) in pixels per frame, smoothed

    @staticmethod
    def _iou(a, b):
        ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        inter = ix * iy
        return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)

    def predict(self, tid: int, fi: int) -> np.ndarray:
        t = self.tracks[tid]
        dx, dy = self.v * (fi - t["fi"])
        return t["box"] + np.array([dx, dy, dx, dy], np.float32)

    def lost(self, tid: int, fi: int) -> int:
        return fi - self.tracks[tid]["fi"]

    def update(self, boxes: np.ndarray, fi: int) -> list[int]:
        pred = {tid: self.predict(tid, fi) for tid in self.tracks}
        pairs = sorted(((self._iou(pb, b), tid, j) for tid, pb in pred.items() for j, b in enumerate(boxes)),
                       reverse=True)
        ids, used, speeds = [None] * len(boxes), set(), []
        for score, tid, j in pairs:
            if score < self.min_iou:
                break
            if tid in used or ids[j] is not None:
                continue
            ids[j] = tid
            used.add(tid)
            old, new, dt = self.tracks[tid]["box"], boxes[j], fi - self.tracks[tid]["fi"]
            h_old, h_new = old[3] - old[1], new[3] - new[1]
            if dt > 0 and abs(h_new - h_old) < 0.05 * max(h_old, 1):  # whole bag in view: its centre moves at belt speed
                speeds.append(((new[0] + new[2] - old[0] - old[2]) / 2 / dt, (new[1] + new[3] - old[1] - old[3]) / 2 / dt))
        if speeds:
            self.v = 0.8 * self.v + 0.2 * np.median(np.array(speeds, np.float32), axis=0)
        for tid in list(self.tracks):
            if tid not in used and fi - self.tracks[tid]["fi"] > self.max_lost:
                del self.tracks[tid]
        for j, b in enumerate(boxes):
            if ids[j] is None:
                ids[j] = self.next_id
                self.next_id += 1
            self.tracks[ids[j]] = {"box": np.asarray(b, np.float32), "fi": fi}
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
    """Counts packets per bag.

    Live use: call update() for every frame, then finished() to get the bags decided at that frame. Once decided,
    a bag's per-frame data is dropped, so the cost per frame stays constant however long it runs (it used to grow
    with every bag ever counted). Offline use (results() at the end) keeps everything.

    Robustness:
      * a bag hidden for a moment (hand, glare) keeps its id: the track is predicted forward at belt speed for up
        to `lost_s` seconds, and the bag is not decided while it is hidden in mid-view
      * once a few normal bags have been seen, a bag split in two by an empty band (an arm across it) is joined
        again, and two bags touching each other are split at their largest gap
      * a short-lived group that disappears in mid-view without ever being counted properly is ignored instead of
        triggering a reject (it is reported in `ignored`)
      * a bag is never let through without a result: one that leaves without ever having been fully visible
        (camera moved, view blocked) is decided CHECK when its track ends, if it showed at least `unseen_check`
        of the expected packets (marked `unseen`)
      * close cameras, where a bag nearly fills the frame: a bag still entering the view (touching the edge it
        comes in from) is never decided and its earlier counts are dropped; once the normal bag height is known, a
        part near the entry edge shorter than `full_height` of it does not count as fully visible (in mid-view
        any height counts, so the learned height follows a camera that was moved). The belt direction is held
        steady: it only flips after `flip_s` seconds of the other direction. The end of a leaving bag (cut by one edge) and the
        start of the next (cut by the other) are never joined into one bag, nor are two parts when a tracked bag
        covers only one of them
    """
    cfg: CountConfig
    fps: float = 30.0
    first_id: int = 1
    counts: dict = field(default_factory=lambda: defaultdict(list))
    first_seen: dict = field(default_factory=dict)
    last_seen: dict = field(default_factory=dict)

    def __post_init__(self):
        self.tracker = BagTracker(max_lost=max(3, int(self.fps * self.cfg.lost_s)))
        self.next_number = self.first_id  # bags are numbered when decided, so the numbers have no gaps
        self.numbers: dict = {}        # tid -> bag number, while its track lives
        self.last_full: dict = {}
        self.was_full: dict = {}       # tid -> fully visible when last seen (False = leaving / entering)
        self.entering: dict = {}       # tid -> touching the edge it comes in from when last seen (more still to come)
        self.heights: dict = defaultdict(list)
        self.decided: dict = {}        # tid -> (packet_count, status), until its track is gone
        self.bag_heights: deque = deque(maxlen=15)
        self.ignored: list = []        # groups dropped as fragments (for the log)
        self.seen: dict = defaultdict(int)  # tid -> frames seen while undecided (fully visible or not)
        self.max_packets: dict = {}    # tid -> most packets seen in one frame while undecided
        self.min_seen = max(self.cfg.min_frames, int(self.fps * 0.3))
        # smallest group that is a bag: min_packets (6), but at most half a full bag, so small bags (e.g. 3 packets)
        # are counted too; a lone stray packet is still ignored unless a full bag is 1 or 2 packets
        self.min_group = min(self.cfg.min_packets, max(1, -(-self.cfg.expected // 2)))
        self.packet_h = None  # typical packet height (px): the gap between bags scales with it (high-res cameras)
        self.direction = 0             # +1 belt moves down the image, -1 up, 0 not known yet
        self._flip = 0

    def _update_direction(self, vy: float):
        s = 1 if vy > 0.5 else -1 if vy < -0.5 else 0
        if not s:
            return
        if self.direction == 0:
            self.direction = s
        elif s != self.direction:
            self._flip += 1
            if self._flip >= self.cfg.flip_s * self.fps:
                self.direction, self._flip = s, 0
        else:
            self._flip = 0

    # ---------------------------------------------------------------- normal bag height, learned from OK bags
    def bag_height(self) -> float | None:
        return float(np.median(self.bag_heights)) if len(self.bag_heights) >= 3 else None

    def _regroup(self, boxes: np.ndarray, groups: list[np.ndarray], frame_h: float = 1e9,
                 fi: int | None = None) -> list[np.ndarray]:
        hb = self.bag_height()
        if hb is None or len(boxes) == 0:
            return groups
        top = lambda g: boxes[g, 1].min()
        bot = lambda g: boxes[g, 3].max()
        preds = [self.tracker.predict(t, fi) for t in self.tracker.tracks] if fi is not None else []

        def covered(g, p):  # share of the group's height inside a tracked bag's predicted box
            return max(0.0, min(bot(g), p[3]) - max(top(g), p[1])) / max(bot(g) - top(g), 1.0)

        def two_bags(a, b):  # a tracked bag covers one part but not the other: they are different bags
            return any((covered(a, p) >= 0.5) != (covered(b, p) >= 0.5) for p in preds)

        merged = []
        for g in sorted(groups, key=top):  # an empty band across one bag: join the parts again
            # a part cut by the top edge and a part cut by the bottom edge are the start of one bag and the end of
            # the one before (close camera), not one bag with a band across it
            ends = top(merged[-1]) <= self.cfg.edge and bot(g) >= frame_h - self.cfg.edge if merged else False
            if (merged and not ends and bot(g) - top(merged[-1]) <= self.cfg.merge_ratio * hb
                    and min(len(g), len(merged[-1])) >= 3  # one or two stray boxes are noise, not part of a bag
                    and not two_bags(merged[-1], g)):
                merged[-1] = np.concatenate([merged[-1], g])
            else:
                merged.append(g)
        out = []
        for g in merged:  # two bags touching: split at the largest vertical gap
            if bot(g) - top(g) <= self.cfg.split_ratio * hb:
                out.append(g)
                continue
            order = g[np.argsort(boxes[g, 1])]
            best, cut, run_bot = None, None, boxes[order[0], 3]
            for k in range(1, len(order)):
                gap = boxes[order[k], 1] - run_bot
                if top(order[k:]) - top(order) >= 0.3 * hb and bot(order) - boxes[order[k], 1] >= 0.3 * hb:
                    if best is None or gap > best:
                        best, cut = gap, k
                run_bot = max(run_bot, boxes[order[k], 3])
            out += [order[:cut], order[cut:]] if cut else [g]
        return out

    # ---------------------------------------------------------------- per frame
    def update(self, fi: int, boxes: np.ndarray, frame_h: int):
        """Feed one frame's packet boxes. Returns [(track_id, packet_idx, bag_box, fully_visible), ...]."""
        if len(boxes):
            h = float(np.median(boxes[:, 3] - boxes[:, 1]))
            self.packet_h = h if self.packet_h is None else 0.98 * self.packet_h + 0.02 * h
        gap = max(self.cfg.gap, self.cfg.gap_ratio * self.packet_h) if self.packet_h else self.cfg.gap
        groups = self._regroup(boxes, group_into_bags(boxes, gap), frame_h, fi)
        groups = [g for g in groups if len(g) >= self.min_group]
        bag_boxes = np.array([[boxes[g, 0].min(), boxes[g, 1].min(), boxes[g, 2].max(), boxes[g, 3].max()]
                              for g in groups], np.float32).reshape(-1, 4)
        out = []
        ids = self.tracker.update(bag_boxes, fi)
        self._update_direction(float(self.tracker.v[1]))
        hb, dirn, e = self.bag_height(), self.direction, self.cfg.edge
        zone = e + self.cfg.edge_zone * hb if hb else 0
        for g, bb, tid in zip(groups, bag_boxes, ids):
            at_top, at_bottom = bb[1] <= e, bb[3] >= frame_h - e
            near_top, near_bottom = bb[1] < zone, bb[3] > frame_h - zone
            near_entry = near_top if dirn > 0 else near_bottom if dirn < 0 else (near_top or near_bottom)
            full = (not at_top and not at_bottom
                    and (hb is None or not near_entry or bb[3] - bb[1] >= self.cfg.full_height * hb))
            self.was_full[tid] = full
            # moving down (dirn > 0) a bag comes in at the top; moving up, at the bottom. Direction unknown: no rule
            self.entering[tid] = bool((dirn > 0 and at_top and not at_bottom) or (dirn < 0 and at_bottom and not at_top))
            if self.entering[tid] and tid not in self.decided:  # anything counted so far was only part of it
                for d in (self.counts, self.heights, self.last_full):
                    d.pop(tid, None)
            if tid not in self.decided:
                self.first_seen.setdefault(tid, fi)
                self.last_seen[tid] = fi
                self.seen[tid] += 1
                self.max_packets[tid] = max(self.max_packets.get(tid, 0), len(g))
                if full:
                    self.counts[tid].append(len(g))
                    self.heights[tid].append(float(bb[3] - bb[1]))
                    self.last_full[tid] = fi
            out.append((tid, g, bb, full))
        return out

    def finished(self, fi: int, flush: bool = False) -> list[dict]:
        """Live mode: bags decided at frame fi (each bag is returned exactly once).

        A bag is decided `exit_frames` frames after it was last fully visible, i.e. as soon as it starts to leave
        the view. A bag hidden in mid-view waits until it reappears or its track expires. flush=True decides every
        remaining bag (end of video).
        """
        rows = []
        for tid in list(self.counts):
            c = self.counts[tid]
            alive = tid in self.tracker.tracks
            hidden_mid_view = alive and self.tracker.lost(tid, fi) > 0 and self.was_full.get(tid, False)
            if not flush:
                if fi - self.last_full.get(tid, fi) < self.cfg.exit_frames or hidden_mid_view:
                    continue
                if alive and self.entering.get(tid, False):  # partly in view and still coming in: wait for the rest
                    continue
            final, status, agreement = verdict(c, self.cfg)
            vanished = not alive or self.tracker.lost(tid, fi) > 0
            if len(c) < self.cfg.min_frames:
                if vanished and self.was_full.get(tid, False):  # appeared and vanished in mid-view: a fragment
                    self.ignored.append({"track": tid, "frame": fi, "frames_counted": len(c), "packets": final})
                    self._forget(tid, keep=False)
                    continue
                status = "CHECK"
            if status != "CHECK" and self.heights[tid]:  # every clearly counted bag (OK, SHORT, OVER): the height
                self.bag_heights.append(float(np.median(self.heights[tid])))  # follows a camera that was moved
            rows.append({"bag_id": self._number(tid), "track": tid, "decided_frame": fi,
                         "time_s": round(self.first_seen[tid] / self.fps, 2),
                         "packet_count": final, "agreement": round(agreement, 2), "frames_counted": len(c),
                         "status": status})
            self.decided[tid] = (final, status)
            self._forget(tid, keep=alive)
        # tracks that ended without ever being fully visible: a CHECK if it was a bag, so nothing passes unjudged
        for tid in [t for t in self.seen if t not in self.tracker.tracks and t not in self.counts]:
            n, most = self.seen.pop(tid), self.max_packets.pop(tid, 0)
            if n >= self.min_seen and most >= self.cfg.unseen_check * self.cfg.expected and tid not in self.decided:
                rows.append({"bag_id": self._number(tid), "track": tid, "decided_frame": fi,
                             "time_s": round(self.first_seen.get(tid, fi) / self.fps, 2), "packet_count": most,
                             "agreement": 0.0, "frames_counted": 0, "status": "CHECK", "unseen": True})
            for d in (self.first_seen, self.last_seen):
                d.pop(tid, None)
        for tid in [t for t in self.decided if t not in self.tracker.tracks]:
            del self.decided[tid]
        for tid in [t for t in self.numbers if t not in self.tracker.tracks]:
            del self.numbers[tid]
        for tid in [t for t in self.was_full if t not in self.tracker.tracks and t not in self.counts]:
            del self.was_full[tid]
            self.entering.pop(tid, None)
        return rows

    def _number(self, tid: int) -> int:
        self.numbers[tid], self.next_number = self.next_number, self.next_number + 1
        return self.numbers[tid]

    def _forget(self, tid: int, keep: bool):
        for d in (self.counts, self.first_seen, self.last_seen, self.last_full, self.heights, self.seen,
                  self.max_packets):
            d.pop(tid, None)
        if not keep:
            self.was_full.pop(tid, None)
            self.entering.pop(tid, None)

    def display(self, tid: int):
        """(packet_count, status) for drawing: the decision once made, else the vote so far; None if no votes."""
        if tid in self.decided:
            return self.decided[tid]
        c = self.counts.get(tid)
        return verdict(c, self.cfg)[:2] if c else None

    def label(self, tid: int, visible: int) -> str:
        d = self.display(tid)
        return f"Bag {self.numbers.get(tid, '?')}: {d[0]} pkts [{d[1]}]" if d else f"Bag: {visible} visible (partial)"

    def results(self) -> list[dict]:
        """Offline mode: every bag seen (call without finished())."""
        rows = []
        for tid, c in sorted(self.counts.items(), key=lambda kv: self.first_seen[kv[0]]):
            if not c:
                continue
            final, status, agreement = verdict(c, self.cfg)
            rows.append({
                "bag_id": self.first_id + len(rows), "track": tid, "first_frame": self.first_seen[tid], "last_frame": self.last_seen[tid],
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
