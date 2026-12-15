"""Convert ONNX models to Rockchip RKNN (NPU) format. Runs on x86-64 Linux / WSL with rknn-toolkit2.

INT8 models are calibrated on training frames. Mean/std normalisation is built into the RKNN model,
so at runtime the board feeds plain RGB uint8 images (NHWC).
On RK3566 the full RF-DETR graph does not run (no GridSample), so convert the *_backbone.onnx
halves from split_onnx.py and run the *_head.onnx on the CPU.

  python convert_rknn.py --onnx-dir models/onnx --calib training/dataset/train --out models/rknn \
      --platform rk3566 --models packet_rfdetr_n_384_backbone --dtypes int8 fp16
"""
import argparse
import glob
import os
import re
import time

import cv2
from rknn.api import RKNN

MEAN = [[0.485 * 255, 0.456 * 255, 0.406 * 255]]
STD = [[0.229 * 255, 0.224 * 255, 0.225 * 255]]


def make_calib(calib_dir, size, n, work):
    """Resize calibration frames to the model input size (square, like training) and list them."""
    out_dir = os.path.join(work, f"calib_{size}")
    os.makedirs(out_dir, exist_ok=True)
    files = sorted(glob.glob(os.path.join(calib_dir, "*.jpg")))[:n]
    lst = os.path.join(work, f"calib_{size}.txt")
    with open(lst, "w") as f:
        for p in files:
            q = os.path.join(out_dir, os.path.basename(p))
            if not os.path.exists(q):
                cv2.imwrite(q, cv2.resize(cv2.imread(p), (size, size), interpolation=cv2.INTER_LINEAR))
            f.write(q + "\n")
    return lst, len(files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx-dir", required=True)
    ap.add_argument("--calib", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--platform", default="rk3566")
    ap.add_argument("--models", nargs="+", default=["packet_rfdetr_n_384", "packet_rfdetr_s_384", "packet_rfdetr_s_512"])
    ap.add_argument("--dtypes", nargs="+", default=["int8", "fp16"])
    ap.add_argument("--n-calib", type=int, default=100)
    ap.add_argument("--work", default=os.path.expanduser("~/rknn_work"))
    ap.add_argument("--flash-attention", action="store_true",
                    help="fuse MatMul-Softmax-MatMul attention into one NPU kernel (adds _fa to the file name)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)

    for name in args.models:
        size = int(re.search(r"_(\d{3,4})(_|$)", name).group(1))  # packet_rfdetr_n_384[_backbone]
        for dtype in args.dtypes:
            t0 = time.time()
            rknn = RKNN(verbose=False)
            rknn.config(mean_values=MEAN, std_values=STD, target_platform=args.platform,
                        optimization_level=3, quantized_algorithm="normal",
                        enable_flash_attention=args.flash_attention)
            assert rknn.load_onnx(model=os.path.join(args.onnx_dir, name + ".onnx")) == 0, "load_onnx failed"
            if dtype == "int8":
                lst, n = make_calib(args.calib, size, args.n_calib, args.work)
                ret = rknn.build(do_quantization=True, dataset=lst)
            else:
                ret = rknn.build(do_quantization=False)
            assert ret == 0, f"build failed for {name} {dtype}"
            fa = "_fa" if args.flash_attention else ""
            out = os.path.join(args.out, f"{name}_{dtype}{fa}_{args.platform}.rknn")
            assert rknn.export_rknn(out) == 0, "export failed"
            rknn.release()
            print(f"{name} {dtype} -> {out} ({os.path.getsize(out) / 2**20:.1f} MiB, {time.time() - t0:.0f} s)",
                  flush=True)


if __name__ == "__main__":
    main()
