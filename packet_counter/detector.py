"""Packet detectors.

OpenVINODetector  - runs the exported RF-DETR IR (FP32 / FP16 / INT8). Needs only openvino, numpy, opencv.
TorchDetector     - runs the PyTorch checkpoint through the rfdetr package (training machine / GPU).

Both return (xyxy boxes in pixels, scores) for one BGR frame.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

PRECISIONS = ("fp32", "fp16", "int8")


def model_path_for(precision: str, models_dir: str | Path) -> Path:
    """models/openvino/<precision>/packet_rfdetr_s_<precision>.xml, or the only .xml in that folder
    (e.g. models/openvino_nano/int8/packet_rfdetr_n_int8.xml)."""
    folder = Path(models_dir) / precision
    path = folder / f"packet_rfdetr_s_{precision}.xml"
    if not path.exists():
        found = sorted(folder.glob("*.xml"))
        if len(found) == 1:
            return found[0]
    return path


class OpenVINODetector:
    def __init__(self, xml_path: str | Path, device: str = "CPU", threads: int | None = None,
                 cache_dir: str | None = None):
        import openvino as ov

        xml_path = Path(xml_path)
        if not xml_path.exists():
            raise FileNotFoundError(xml_path)
        meta_file = xml_path.with_name(xml_path.name + ".rfdetr.json")  # written by rfdetr export
        meta = json.loads(meta_file.read_text())["metadata"] if meta_file.exists() else {}
        self.res = int(meta.get("input_shape", [1, 3, 512, 512])[-1])
        self.mean = np.array(meta.get("means", [0.485, 0.456, 0.406]), np.float32)
        self.std = np.array(meta.get("stds", [0.229, 0.224, 0.225]), np.float32)
        outs = meta.get("outputs", {"pred_boxes": 0, "pred_logits": 1})
        self.i_boxes, self.i_logits = outs["pred_boxes"], outs["pred_logits"]

        core = ov.Core()
        if cache_dir:
            core.set_property({"CACHE_DIR": cache_dir})
        cfg = {"PERFORMANCE_HINT": "LATENCY"}
        # RF-DETR's scores collapse when computed in fp16/bf16, so ask for f32 compute.
        # (FP16/INT8 IR still saves size; INT8 layers still run as INT8.) NPUs reject the f32 hint.
        if "NPU" not in device.upper():
            cfg["INFERENCE_PRECISION_HINT"] = "f32"
        if threads:
            cfg["INFERENCE_NUM_THREADS"] = int(threads)
        self.compiled = core.compile_model(core.read_model(xml_path), device, cfg)
        self.request = self.compiled.create_infer_request()
        self.name = f"openvino:{xml_path.stem}@{device}"

    def preprocess(self, bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        rgb = cv2.resize(rgb, (self.res, self.res), interpolation=cv2.INTER_LINEAR)  # square resize, like training
        rgb = (rgb - self.mean) / self.std
        return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])

    def predict(self, bgr: np.ndarray, threshold: float = 0.45) -> tuple[np.ndarray, np.ndarray]:
        H, W = bgr.shape[:2]
        self.request.infer({0: self.preprocess(bgr)})
        boxes = self.request.get_output_tensor(self.i_boxes).data[0].astype(np.float32)   # (Q,4) cxcywh, 0-1
        logits = self.request.get_output_tensor(self.i_logits).data[0].astype(np.float32)  # (Q,C)
        # single-class model: one score per query (sigmoid of its best class slot)
        scores = 1.0 / (1.0 + np.exp(-np.clip(logits.max(axis=1), -88, 88)))
        keep = scores > threshold
        cx, cy, bw, bh = boxes[keep].T
        xyxy = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1) * [W, H, W, H]
        xyxy = np.clip(xyxy, 0, [W, H, W, H]).astype(np.float32)
        order = np.argsort(-scores[keep])
        return xyxy[order], scores[keep][order]


class YOLOXDetector:
    """YOLOX (Apache-2.0) exported to OpenVINO with decoding built in.

    Input: BGR image letterboxed into SxS (top-left, padded with 114), float 0-255, no normalisation.
    Output: (1, anchors, 5 + classes) = cx, cy, w, h in input pixels, objectness, class scores (sigmoid).
    """

    def __init__(self, xml_path: str | Path, device: str = "CPU", threads: int | None = None,
                 nms_iou: float = 0.5, throughput: bool = False):
        import openvino as ov

        xml_path = Path(xml_path)
        meta = json.loads(xml_path.with_name(xml_path.name + ".yolox.json").read_text())
        self.res = int(meta["input_size"][0])
        self.nms_iou = float(meta.get("nms_iou", nms_iou))
        cfg = {"PERFORMANCE_HINT": "THROUGHPUT" if throughput else "LATENCY"}
        if threads:
            cfg["INFERENCE_NUM_THREADS"] = int(threads)
        self.compiled = ov.Core().compile_model(str(xml_path), device, cfg)
        self.request = self.compiled.create_infer_request()
        self.name = f"openvino:{xml_path.stem}@{device}"

    def preprocess(self, bgr: np.ndarray):
        h, w = bgr.shape[:2]
        r = min(self.res / h, self.res / w)
        nh, nw = int(h * r), int(w * r)
        canvas = np.full((self.res, self.res, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        return np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32), r

    def postprocess(self, out: np.ndarray, r: float, W: int, H: int, threshold: float):
        out = out[0]
        scores = out[:, 4] * out[:, 5:].max(axis=1)
        keep = scores > threshold
        b, s = out[keep, :4], scores[keep]
        if not len(s):
            return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
        xywh = np.stack([b[:, 0] - b[:, 2] / 2, b[:, 1] - b[:, 3] / 2, b[:, 2], b[:, 3]], 1) / r
        idx = cv2.dnn.NMSBoxes(xywh.tolist(), s.tolist(), threshold, self.nms_iou)
        idx = np.array(idx).reshape(-1)
        xyxy = np.concatenate([xywh[idx, :2], xywh[idx, :2] + xywh[idx, 2:]], 1)
        xyxy = np.clip(xyxy, 0, [W, H, W, H]).astype(np.float32)
        order = np.argsort(-s[idx])
        return xyxy[order], s[idx][order]

    def predict(self, bgr: np.ndarray, threshold: float = 0.45) -> tuple[np.ndarray, np.ndarray]:
        x, r = self.preprocess(bgr)
        self.request.infer({0: x})
        return self.postprocess(self.request.get_output_tensor(0).data, r, bgr.shape[1], bgr.shape[0], threshold)


def open_detector(xml_path: str | Path, device: str = "CPU", threads: int | None = None):
    """OpenVINO model of either family: YOLOX if it has a .yolox.json sidecar, else RF-DETR."""
    xml_path = Path(xml_path)
    if xml_path.with_name(xml_path.name + ".yolox.json").exists():
        return YOLOXDetector(xml_path, device, threads)
    return OpenVINODetector(xml_path, device, threads)


class TorchDetector:
    def __init__(self, weights: str | Path):
        from rfdetr import RFDETRSmall  # heavy import only when used

        model = RFDETRSmall.from_checkpoint(str(weights), trust_checkpoint=True)  # our own checkpoint
        self.model = model.inference(compile=False)
        self.name = f"pytorch:{Path(weights).name}"

    def predict(self, bgr: np.ndarray, threshold: float = 0.45) -> tuple[np.ndarray, np.ndarray]:
        d = self.model.predict(bgr[:, :, ::-1].copy(), threshold=threshold)
        return d.xyxy.astype(np.float32), d.confidence.astype(np.float32)
