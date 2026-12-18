"""Export trained YOLOX models to ONNX and OpenVINO IR (FP32, FP16, INT8).

  python training/yolox/export_yolox.py --models nano tiny s

For each model writes
  models/onnx/packet_yolox_<m>.onnx                          (for RKNN / other runtimes)
  models/openvino_yolox_<m>/{fp32,fp16,int8}/packet_yolox_<m>_<p>.xml  (+ .xml.yolox.json sidecar)
The exported graph includes box decoding (cx, cy, w, h in input pixels, objectness, class score);
NMS runs in packet_counter.YOLOXDetector. INT8 = NNCF post-training quantization calibrated on
the training frames, letterboxed exactly as at inference.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "training" / "third_party" / "YOLOX"))
sys.path.insert(0, str(ROOT))

from yolox.exp import get_exp  # noqa: E402
from yolox.models.network_blocks import SiLU  # noqa: E402
from yolox.utils import replace_module  # noqa: E402

from packet_counter.detector import YOLOXDetector  # noqa: E402


def letterbox(bgr, S):
    h, w = bgr.shape[:2]
    r = min(S / h, S / w)
    canvas = np.full((S, S, 3), 114, np.uint8)
    canvas[: int(h * r), : int(w * r)] = cv2.resize(bgr, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
    return canvas.transpose(2, 0, 1)[None].astype(np.float32)


class SplitHead(torch.nn.Module):
    """YOLOX with 9 separate outputs for INT8 NPUs: per level (stride 8, 16, 32) the box offsets
    (1,4,h,w), objectness logits (1,1,h,w) and class logits (1,C,h,w). No sigmoid / concat / decode in
    the graph, so each output gets its own INT8 scale; sigmoid + decode + NMS run on the CPU."""

    def __init__(self, model):
        super().__init__()
        self.backbone, self.head = model.backbone, model.head

    def forward(self, x):
        outs = []
        h = self.head
        for k, f in enumerate(self.backbone(x)):
            f = h.stems[k](f)
            reg_feat = h.reg_convs[k](f)
            outs += [h.reg_preds[k](reg_feat), h.obj_preds[k](reg_feat), h.cls_preds[k](h.cls_convs[k](f))]
        return tuple(outs)


def load_trained(m):
    if m.startswith("group_"):  # TEST model: packet + group classes, bag + tray-line data (--models group_nano)
        exp = get_exp(str(ROOT / "training" / "yolox" / "exps" / f"packet_group_yolox_{m[6:]}.py"), None)
        ckpt = ROOT / "training" / "runs" / "yolox_group" / f"packet_group_{m[6:]}" / "best_ckpt.pth"
    else:
        exp = get_exp(str(ROOT / "training" / "yolox" / "exps" / f"packet_yolox_{m}.py"), None)
        ckpt = ROOT / "training" / "runs" / "yolox" / f"packet_yolox_{m}" / "best_ckpt.pth"
    model = exp.get_model()
    model.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=False)["model"])
    return exp, ckpt, replace_module(model, torch.nn.SiLU, SiLU).eval()  # export-friendly SiLU


class FocusAsConv(torch.nn.Module):
    """Same result as YOLOX's Focus layer (4 strided slices + concat), done as a fixed 2x2 stride-2
    convolution with one-hot weights. NPU compilers run this natively; the RKNN converter left the
    slices of a non-square input on the CPU (6 Slice ops, ~120 ms per frame on the RK3566)."""

    def __init__(self, focus, in_ch=3):
        super().__init__()
        self.conv = focus.conv
        w = torch.zeros(4 * in_ch, in_ch, 2, 2)
        # Focus channel order: top-left, bottom-left, top-right, bottom-right (ky, kx)
        for g, (ky, kx) in enumerate([(0, 0), (1, 0), (0, 1), (1, 1)]):
            for c in range(in_ch):
                w[g * in_ch + c, c, ky, kx] = 1.0
        self.register_buffer("weight", w)

    def forward(self, x):
        return self.conv(torch.nn.functional.conv2d(x, self.weight, stride=2))


class LevelHead(SplitHead):
    """3 outputs instead of 9: per level one (1, 4+1+C, h, w) tensor = box offsets, objectness logits,
    class logits stacked on channels. Fewer, wider outputs are much cheaper for the RKNN runtime to
    convert on the CPU (single-channel outputs are padded to 16 channels in the NPU's layout)."""

    def forward(self, x):
        o = super().forward(x)
        return tuple(torch.cat(o[3 * k: 3 * k + 3], 1) for k in range(3))


class OneHead(LevelHead):
    """1 output: the 3 levels flattened and joined, (1, 4+1+C, anchors), stride-8 anchors first, row-major."""

    def forward(self, x):
        return torch.cat([o.flatten(2) for o in super().forward(x)], 2)


def export_npu(m, H, W, outputs=9):
    """Split-output model for a rectangular input H x W (multiples of 32). YOLOX is fully convolutional,
    so the trained weights work at any input shape. For 16:9 video, 416 wide needs only 234 rows: a
    256x416 input skips most of the grey padding a square 416x416 input carries (38% less NPU work)."""
    assert H % 32 == 0 and W % 32 == 0, "input sides must be multiples of 32"
    _, _, model = load_trained(m)
    x = torch.rand(1, 3, H, W) * 255
    with torch.no_grad():
        ref = SplitHead(model)(x)
        model.backbone.backbone.stem = FocusAsConv(model.backbone.backbone.stem)
        new = SplitHead(model)(x)
    diff = max(float((a - b).abs().max()) for a, b in zip(ref, new))
    print(f"{m}: Focus -> conv, max output difference {diff:.2e}")
    assert diff < 1e-3, "FocusAsConv does not match Focus"
    if outputs == 1:
        path = ROOT / "models" / "onnx" / f"packet_yolox_{m}_{H}x{W}_one.onnx"
        head, names = OneHead(model), ["output"]
    elif outputs == 3:
        path = ROOT / "models" / "onnx" / f"packet_yolox_{m}_{H}x{W}_level.onnx"
        head, names = LevelHead(model), [f"out{s}" for s in (8, 16, 32)]
    else:
        path = ROOT / "models" / "onnx" / f"packet_yolox_{m}_{H}x{W}_split.onnx"
        head, names = SplitHead(model), [f"{t}{s}" for s in (8, 16, 32) for t in ("reg", "obj", "cls")]
    torch.onnx.export(head.eval(), torch.zeros(1, 3, H, W), str(path), input_names=["images"],
                      output_names=names, opset_version=11, dynamo=False)
    print(f"{m}: split onnx {H}x{W} -> {path.relative_to(ROOT)}")


def export(m, calib_dir, max_calib):
    import nncf
    import openvino as ov

    exp, ckpt, model = load_trained(m)
    S = exp.test_size[0]
    (ROOT / "models" / "onnx").mkdir(parents=True, exist_ok=True)

    # raw head outputs (box offsets, objectness, class score) for NPUs: decoding to pixels runs on the
    # CPU, so INT8 does not have to fit pixel coordinates and 0-1 scores into one tensor
    model.head.decode_in_inference = False
    raw_path = ROOT / "models" / "onnx" / f"packet_yolox_{m}_{S}_raw.onnx"
    torch.onnx.export(model, torch.zeros(1, 3, S, S), str(raw_path), input_names=["images"],
                      output_names=["output"], opset_version=11, dynamo=False)
    print(f"{m}: raw onnx -> {raw_path.relative_to(ROOT)}")
    split_path = ROOT / "models" / "onnx" / f"packet_yolox_{m}_{S}_split.onnx"
    names = [f"{t}{s}" for s in (8, 16, 32) for t in ("reg", "obj", "cls")]
    torch.onnx.export(SplitHead(model).eval(), torch.zeros(1, 3, S, S), str(split_path), input_names=["images"],
                      output_names=names, opset_version=11, dynamo=False)
    print(f"{m}: split onnx (for INT8 NPUs) -> {split_path.relative_to(ROOT)}")

    model.head.decode_in_inference = True
    onnx_path = ROOT / "models" / "onnx" / f"packet_yolox_{m}.onnx"
    torch.onnx.export(model, torch.zeros(1, 3, S, S), str(onnx_path), input_names=["images"],
                      output_names=["output"], opset_version=11, dynamo=False)
    print(f"{m}: onnx -> {onnx_path.relative_to(ROOT)}")

    meta = {"family": "yolox", "model": f"YOLOX-{m.upper() if m == 's' else m.title()} (Apache-2.0), "
            "fine-tuned on biscuit packets", "input_size": [S, S], "nms_iou": 0.5,
            "input": "BGR, letterboxed top-left, pad 114, float 0-255, NCHW",
            "checkpoint": str(ckpt.relative_to(ROOT))}
    ov_model = ov.convert_model(str(onnx_path))
    out_root = ROOT / "models" / f"openvino_yolox_{m}"
    calib = [letterbox(cv2.imread(str(p)), S) for p in sorted(Path(calib_dir).glob("*.jpg"))[:max_calib]]
    for p in ("fp32", "fp16", "int8"):
        d = out_root / p
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        xml = d / f"packet_yolox_{m}_{p}.xml"
        if p == "int8":
            q = nncf.quantize(ov.convert_model(str(onnx_path)), nncf.Dataset(calib),
                              preset=nncf.QuantizationPreset.MIXED, subset_size=len(calib))
            ov.save_model(q, str(xml), compress_to_fp16=False)
        else:
            ov.save_model(ov_model, str(xml), compress_to_fp16=(p == "fp16"))
        (d / (xml.name + ".yolox.json")).write_text(json.dumps(meta, indent=2))
        print(f"{m}: {p} -> {xml.relative_to(ROOT)}  ({xml.with_suffix('.bin').stat().st_size / 2**20:.1f} MiB)")

    # sanity check: OpenVINO FP32 output == PyTorch output
    x = calib[0]
    with torch.no_grad():
        ref = model(torch.from_numpy(x)).numpy()
    det = YOLOXDetector(out_root / "fp32" / f"packet_yolox_{m}_fp32.xml")
    det.request.infer({0: x})
    got = det.request.get_output_tensor(0).data
    print(f"{m}: max |openvino - pytorch| = {np.abs(got - ref).max():.4f} (boxes in pixels)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["nano", "tiny", "s"])
    ap.add_argument("--calib", default=str(ROOT / "training" / "dataset" / "train"))
    ap.add_argument("--max-calib", type=int, default=134)
    ap.add_argument("--npu-size", help="only export the split NPU model at HxW, e.g. 416x256")
    ap.add_argument("--npu-outputs", type=int, choices=[1, 3, 9], default=3,
                    help="1 = one tensor, 3 = one tensor per level (faster on RKNN), 9 = reg/obj/cls separately")
    args = ap.parse_args()
    for m in args.models:
        if args.npu_size:
            export_npu(m, *map(int, args.npu_size.lower().split("x")), outputs=args.npu_outputs)
        else:
            export(m, args.calib, args.max_calib)


if __name__ == "__main__":
    main()
