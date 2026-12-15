"""Export the trained checkpoint at a smaller input size (fewer image patches = faster inference).

No retraining: RF-DETR resamples its position embeddings to the export shape. Check accuracy with
benchmark.py --models-dir models/openvino_<size> before using a smaller model.

  python training/tools/export_resolution.py --size 384 448
"""
import argparse
import shutil
from pathlib import Path

from rfdetr import RFDETRSmall

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, nargs="+", default=[384, 448])
    ap.add_argument("--weights", default=str(ROOT / "models" / "pytorch" / "packet_rfdetr_s.pth"))
    ap.add_argument("--calib", default=str(ROOT / "training" / "dataset" / "train"))
    ap.add_argument("--precisions", nargs="+", default=["fp32", "fp16", "int8"])
    args = ap.parse_args()

    model = RFDETRSmall.from_checkpoint(args.weights, trust_checkpoint=True)
    variants = {
        "fp32": dict(openvino_precision="float32"),
        "fp16": dict(openvino_precision="float16"),
        "int8": dict(quantization="int8", calibration_data=args.calib, max_images=134),
    }
    for size in args.size:
        for name in args.precisions:
            d = ROOT / "models" / f"openvino_{size}" / name
            if d.exists():
                shutil.rmtree(d)
            path = model.export(output_dir=str(d), format="openvino", openvino_static_shape=True,
                                shape=(size, size), output_name=f"packet_rfdetr_s_{name}", verbose=False,
                                **variants[name])
            print(size, name, "->", path, flush=True)


if __name__ == "__main__":
    main()
