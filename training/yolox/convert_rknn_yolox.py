"""Convert YOLOX raw-output ONNX models (export_yolox.py) to Rockchip RKNN. Runs on x86-64 Linux / WSL
with rknn-toolkit2.

The model takes BGR 0-255 directly (no mean/std), so at runtime the board feeds the letterboxed BGR
uint8 frame (NHWC). INT8 is calibrated on training frames letterboxed exactly as at inference.

  python convert_rknn_yolox.py --onnx-dir models/onnx --calib training/dataset/train --out models/rknn \
      --models packet_yolox_nano_416_raw --dtypes int8 fp16
"""
import argparse
import glob
import os
import re
import time

import cv2
import numpy as np
from rknn.api import RKNN


def letterbox(bgr, S, SW=None):
    """Resize keeping aspect ratio into an S x SW canvas (SW defaults to S), top-left, pad 114."""
    SW = SW or S
    h, w = bgr.shape[:2]
    r = min(S / h, SW / w)
    canvas = np.full((S, SW, 3), 114, np.uint8)
    canvas[: int(h * r), : int(w * r)] = cv2.resize(bgr, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
    return canvas


def make_calib(calib_dir, S, n, work, SW=None):
    tag = f"{S}x{SW}" if SW else f"{S}"
    out_dir = os.path.join(work, f"calib_yolox_{tag}")
    os.makedirs(out_dir, exist_ok=True)
    lst = os.path.join(work, f"calib_yolox_{tag}.txt")
    with open(lst, "w") as f:
        for p in sorted(glob.glob(os.path.join(calib_dir, "*.jpg")))[:n]:
            q = os.path.join(out_dir, os.path.basename(p).rsplit(".", 1)[0] + ".png")  # lossless
            if not os.path.exists(q):
                cv2.imwrite(q, letterbox(cv2.imread(p), S, SW))
            f.write(q + "\n")
    return lst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx-dir", required=True)
    ap.add_argument("--calib", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--platform", default="rk3566")
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--dtypes", nargs="+", default=["int8", "fp16"])
    ap.add_argument("--n-calib", type=int, default=100)
    ap.add_argument("--algo", default="normal", choices=["normal", "mmse", "kl_divergence"],
                    help="INT8 calibration; mmse is slower but keeps depthwise models (YOLOX-Nano) accurate")
    ap.add_argument("--work", default=os.path.expanduser("~/rknn_work"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)

    for name in args.models:
        m = re.search(r"_(\d{3,4})(?:x(\d{3,4}))?_(raw|split|level|one)$", name)  # _416_raw / _416_split / _416x256_level
        S, SW = int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
        for dtype in args.dtypes:
            t0 = time.time()
            rknn = RKNN(verbose=False)
            # calibration images are read as RGB; the model wants BGR like OpenCV frames
            rknn.config(mean_values=[[0, 0, 0]], std_values=[[1, 1, 1]], quant_img_RGB2BGR=True,
                        target_platform=args.platform, optimization_level=3, quantized_algorithm=args.algo)
            assert rknn.load_onnx(model=os.path.join(args.onnx_dir, name + ".onnx")) == 0, "load_onnx failed"
            if dtype == "int8":
                ret = rknn.build(do_quantization=True, dataset=make_calib(args.calib, S, args.n_calib, args.work, SW))
            else:
                ret = rknn.build(do_quantization=False)
            assert ret == 0, f"build failed for {name} {dtype}"
            stem = name[:-4] if m.group(3) == "raw" else name  # split / level models keep the suffix
            algo = f"_{args.algo}" if dtype == "int8" and args.algo != "normal" else ""
            out = os.path.join(args.out, f"{stem}_{dtype}{algo}_{args.platform}.rknn")
            assert rknn.export_rknn(out) == 0, "export failed"
            rknn.release()
            print(f"{name} {dtype} -> {out} ({os.path.getsize(out) / 2**20:.1f} MiB, {time.time() - t0:.0f} s)",
                  flush=True)


if __name__ == "__main__":
    main()
