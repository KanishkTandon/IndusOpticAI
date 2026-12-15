"""Export trained checkpoints to static-shape ONNX (input for Rockchip rknn-toolkit2 and other NPU compilers).

  python training/tools/export_onnx.py          # small@512, small@384, nano@384 -> models/onnx/
"""
import argparse
import shutil
from pathlib import Path

from rfdetr import RFDETRNano, RFDETRSmall

ROOT = Path(__file__).resolve().parents[2]
MODELS = {"small": (RFDETRSmall, ROOT / "models/pytorch/packet_rfdetr_s.pth", "packet_rfdetr_s"),
          "nano": (RFDETRNano, ROOT / "models/pytorch/packet_rfdetr_n.pth", "packet_rfdetr_n")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=["small:512", "small:384", "nano:384"])
    ap.add_argument("--out", default=str(ROOT / "models" / "onnx"))
    args = ap.parse_args()
    out = Path(args.out)
    for v in args.variants:
        name, size = v.split(":")
        cls, weights, prefix = MODELS[name]
        model = cls.from_checkpoint(str(weights), trust_checkpoint=True)
        tmp = out / f"_{name}_{size}"
        if tmp.exists():
            shutil.rmtree(tmp)
        path = model.export(output_dir=str(tmp), format="onnx", shape=(int(size), int(size)),
                            output_name=f"{prefix}_{size}", verbose=False)
        for f in Path(path).parent.iterdir():  # keep the .onnx and its metadata sidecar
            shutil.move(str(f), out / f.name)
        shutil.rmtree(tmp)
        print(v, "->", out / Path(path).name, flush=True)


if __name__ == "__main__":
    main()
