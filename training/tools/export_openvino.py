"""Export the trained RF-DETR Small checkpoint to OpenVINO IR in FP32, FP16 and INT8.

FP32 / FP16 differ only in how weights are stored (FP16 = half the file size).
INT8 is post-training static quantization with NNCF, calibrated on training frames
so activation ranges match the real conveyor images.

Example:
  python training/tools/export_openvino.py --weights models/pytorch/packet_rfdetr_s.pth \
      --calib training/dataset/train --out models/openvino
"""
import argparse
import json
import shutil
from pathlib import Path

from rfdetr import RFDETRNano, RFDETRSmall

MODELS = {"small": (RFDETRSmall, "packet_rfdetr_s"), "nano": (RFDETRNano, "packet_rfdetr_n")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=MODELS, default="small")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--calib", required=True, help="folder of representative images for INT8 calibration")
    ap.add_argument("--out", default="models/openvino")
    ap.add_argument("--max-calib", type=int, default=134)
    args = ap.parse_args()

    out = Path(args.out)
    cls, prefix = MODELS[args.model]
    model = cls.from_checkpoint(args.weights, trust_checkpoint=True)
    variants = {
        "fp32": dict(openvino_precision="float32"),
        "fp16": dict(openvino_precision="float16"),
        "int8": dict(quantization="int8", calibration_data=args.calib, max_images=args.max_calib),
    }
    for name, kw in variants.items():
        d = out / name
        if d.exists():
            shutil.rmtree(d)
        path = model.export(output_dir=str(d), format="openvino", openvino_static_shape=True,
                            output_name=f"{prefix}_{name}", verbose=False, **kw)
        print(name, "->", path)

    # metadata the standalone pipeline needs (no rfdetr/torch at runtime)
    meta = {
        "model": f"RF-DETR {args.model.title()} (Apache-2.0), fine-tuned on biscuit packets",
        "resolution": model.model_config.resolution,
        "means": list(model.means),
        "stds": list(model.stds),
        "class_names": model.class_names,
    }
    (out / "model_info.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
