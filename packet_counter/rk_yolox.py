"""YOLOX packet detector on a Rockchip NPU (RKNN Lite), tuned for the RK3566.

Model: the split-output YOLOX export (9 outputs: box offsets, objectness logits, class logits for
strides 8/16/32), e.g. packet_yolox_nano_256x416_split_int8_mmse_rk3566.rknn. The input size is read
from the file name (HxW, or a single number for a square input).

Three independent parts, so a pipeline can run them in separate processes:
  Letterbox     frame -> model input (only needs the input size)
  YOLOXDecoder  9 raw outputs -> boxes in frame pixels (numpy + OpenCV)
  RKYOLOX       the NPU runtime (+ both of the above, for simple one-call use)

Speed-ups over a straightforward version:
  * rectangular input (256x416 for 16:9 video): no NPU time spent on grey padding
  * letterbox writes straight into preallocated buffers; the padding is filled once
  * objectness prefilter: sigmoid / decode only for the few anchors that can pass the threshold
"""
from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

STRIDES = (8, 16, 32)
PAD = 114


def input_size_from_name(path) -> tuple[int, int]:
    stem = Path(path).stem
    m = re.search(r"_(\d{3,4})x(\d{3,4})_", stem)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"_(\d{3,4})_", stem)
    if m:
        return int(m.group(1)), int(m.group(1))
    raise ValueError(f"cannot read the input size from {stem}")


def letterbox_ratio(frame_hw, input_hw) -> float:
    return min(input_hw[0] / frame_hw[0], input_hw[1] / frame_hw[1])


class Letterbox:
    """Resize keeping the aspect ratio into the top-left of an HxW canvas padded with 114 (BGR uint8).

    `buffers` is an array (n, H, W, 3), e.g. a view on shared memory; buffer k is written by into(frame, k).
    """

    def __init__(self, H, W, buffers: np.ndarray | None = None, n: int = 8):
        self.H, self.W = H, W
        self.buffers = buffers if buffers is not None else np.empty((n, H, W, 3), np.uint8)
        self.buffers.fill(PAD)
        self.frame_hw = None

    def into(self, bgr: np.ndarray, k: int) -> np.ndarray:
        h, w = bgr.shape[:2]
        if (h, w) != self.frame_hw:  # padding is constant for a fixed frame size
            self.frame_hw = (h, w)
            r = letterbox_ratio((h, w), (self.H, self.W))
            self.nh, self.nw = int(round(h * r)), int(round(w * r))
            self.buffers.fill(PAD)
        view = self.buffers[k, : self.nh, : self.nw]
        if view.flags.c_contiguous:  # full-width rows (e.g. 16:9 into 256x416): resize straight into the buffer
            cv2.resize(bgr, (self.nw, self.nh), dst=view, interpolation=cv2.INTER_LINEAR)
        else:
            view[...] = cv2.resize(bgr, (self.nw, self.nh), interpolation=cv2.INTER_LINEAR)
        return self.buffers[k: k + 1]

    def into_i420(self, yuv: np.ndarray, h: int, w: int, k: int) -> np.ndarray:
        """Same as into(), from a decoded I420/yuv420p frame ((h*3/2, w) array, as PyAV returns it).
        Shrinks the three planes first and converts only the small image to BGR: about 3x less work than
        converting the full frame to BGR and then resizing."""
        if (h, w) != self.frame_hw:
            self.frame_hw = (h, w)
            r = letterbox_ratio((h, w), (self.H, self.W))
            self.nh, self.nw = int(h * r) // 4 * 4, int(w * r) // 2 * 2  # I420 needs nh % 4, nw % 2
            self.tmp = np.empty((self.nh * 3 // 2, self.nw), np.uint8)
            self.buffers.fill(PAD)
        nh, nw, tmp = self.nh, self.nw, self.tmp
        cv2.resize(yuv[:h], (nw, nh), dst=tmp[:nh], interpolation=cv2.INTER_LINEAR)
        for j, start in enumerate((h, h + h // 4)):  # U then V planes, each (h/2, w/2)
            plane = yuv[start: start + h // 4].reshape(h // 2, w // 2)
            tmp[nh + j * nh // 4: nh + (j + 1) * nh // 4] = cv2.resize(
                plane, (nw // 2, nh // 2), interpolation=cv2.INTER_LINEAR).reshape(nh // 4, nw)
        view = self.buffers[k, :nh, :nw]
        if view.flags.c_contiguous:
            cv2.cvtColor(tmp, cv2.COLOR_YUV2BGR_I420, dst=view)
        else:
            view[...] = cv2.cvtColor(tmp, cv2.COLOR_YUV2BGR_I420)
        return self.buffers[k: k + 1]


class YOLOXDecoder:
    """Raw YOLOX outputs -> (boxes xyxy in frame pixels, scores), with NMS.

    Accepts the three NPU export layouts: 1 output (1, 4+1+C, anchors), 3 outputs (one (1, 4+1+C, h, w)
    per stride) or 9 outputs (reg / obj / cls per stride). Anchors are ordered stride 8, 16, 32, row-major.
    """

    def __init__(self, H, W, nms_iou: float = 0.5):
        self.H, self.W, self.nms_iou = H, W, nms_iou
        gx, gy, st = [], [], []
        for s in STRIDES:
            yy, xx = np.divmod(np.arange((H // s) * (W // s)), W // s)
            gx.append(xx); gy.append(yy); st.append(np.full(len(xx), s))
        self.gx, self.gy, self.st = (np.concatenate(a).astype(np.float32) for a in (gx, gy, st))

    @staticmethod
    def _chw(o):
        o = np.asarray(o)
        if o.ndim == 4 and o.shape[1] > 16 and o.shape[-1] <= 16:  # NHWC -> NCHW
            o = o.transpose(0, 3, 1, 2)
        return o.reshape(o.shape[1], -1)

    def rows(self, outs) -> np.ndarray:
        """(4+1+C, anchors) array: box offsets, objectness logit, class logits."""
        if len(outs) == 1:
            return np.asarray(outs[0]).reshape(np.asarray(outs[0]).shape[1], -1)
        if len(outs) == 3:
            return np.concatenate([self._chw(o) for o in outs], 1)
        return np.concatenate([np.concatenate([self._chw(o) for o in outs[3 * k: 3 * k + 3]], 0)
                               for k in range(3)], 1)

    def __call__(self, outs, frame_hw, threshold: float):
        rows = self.rows(outs)
        idx = np.flatnonzero(rows[4] > np.log(threshold / (1 - threshold)))  # score <= sigmoid(objectness)
        if len(idx) and rows.shape[0] > 6:  # packet + group model (test): count packet boxes (class 0) only
            sel = rows[:, idx].astype(np.float32)
            packet = sel[5] >= sel[6:].max(axis=0)
            idx, sel = idx[packet], sel[:, packet]
        if len(idx):
            sel = rows[:, idx].astype(np.float32)
            s = 1 / (1 + np.exp(-sel[4])) / (1 + np.exp(-sel[5]))
            keep = s > threshold
            idx, sel, s = idx[keep], sel[:, keep], s[keep]
        if not len(idx):
            return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
        st = self.st[idx]
        cx, cy = (sel[0] + self.gx[idx]) * st, (sel[1] + self.gy[idx]) * st
        bw, bh = np.exp(np.clip(sel[2], -10, 10)) * st, np.exp(np.clip(sel[3], -10, 10)) * st
        xywh = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], 1) / letterbox_ratio(frame_hw, (self.H, self.W))
        keep = np.array(cv2.dnn.NMSBoxes(xywh.tolist(), s.tolist(), threshold, self.nms_iou)).reshape(-1)
        h, w = frame_hw
        xyxy = np.concatenate([xywh[keep, :2], xywh[keep, :2] + xywh[keep, 2:]], 1)
        xyxy = np.clip(xyxy, 0, [w, h, w, h]).astype(np.float32)
        order = np.argsort(-s[keep])
        return xyxy[order], s[keep][order]

class RKYOLOX:
    """The NPU model. infer() takes a (1, H, W, 3) BGR uint8 array; detect() does everything for one frame."""

    def __init__(self, model_path, nms_iou: float = 0.5):
        from rknnlite.api import RKNNLite

        self.H, self.W = input_size_from_name(model_path)
        self.rk = RKNNLite(verbose=False)
        assert self.rk.load_rknn(str(model_path)) == 0, f"load_rknn failed: {model_path}"
        assert self.rk.init_runtime() == 0, "init_runtime failed (NPU driver / librknnrt.so?)"
        self.name = Path(model_path).stem
        self.letterbox = Letterbox(self.H, self.W, n=2)
        self.decode = YOLOXDecoder(self.H, self.W, nms_iou)
        self._k = 0

    def infer(self, x: np.ndarray):
        return self.rk.inference(inputs=[x], data_format="nhwc")

    def detect(self, bgr: np.ndarray, threshold: float = 0.45):
        self._k ^= 1
        return self.decode(self.infer(self.letterbox.into(bgr, self._k)), bgr.shape[:2], threshold)

    def release(self):
        self.rk.release()
