"""Teacher detections (packets only, low threshold) for every dense frame -> raw_<tag>.json for fuse_labels.py."""
import os, sys, json, cv2
sys.path.insert(0, os.path.dirname(__file__))
from torch_yolox import TorchYOLOX
exp, ckpt, folder, out = sys.argv[1:5]
det = TorchYOLOX(exp, ckpt, size=(1280, 480), conf=0.12)   # tray frames are 470x1296: run near native size
res = {}
for n in sorted(os.listdir(folder)):
    d = det(cv2.imread(f"{folder}/{n}"))
    res[n] = [[round(float(v), 1) for v in r[:4]] + [round(float(r[4]), 3)] for r in d if r[5] == 0]
json.dump(res, open(out, "w"))
print(folder.rsplit("/", 1)[-1], len(res), "frames")
