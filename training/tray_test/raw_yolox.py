"""Raw packet detections (low threshold) from the current YOLOX-S for every frame of one folder."""
import sys, glob, json, os, cv2, time
sys.path.insert(0, sys.argv[1])
from packet_counter.detector import open_detector
det = open_detector(glob.glob(sys.argv[1] + "/models/openvino_yolox_s/fp32/*.xml")[0])
folder, out = sys.argv[2], sys.argv[3]
res, t0 = {}, time.time()
names = sorted(os.listdir(folder))
for i, n in enumerate(names):
    b, s = det.predict(cv2.imread(f"{folder}/{n}"), 0.12)
    res[n] = [[round(float(v), 1) for v in bb] + [round(float(sc), 3)] for bb, sc in zip(b, s)]
json.dump(res, open(out, "w"))
print(folder.rsplit('/', 1)[-1], len(res), "frames", round(time.time() - t0), "s", flush=True)
