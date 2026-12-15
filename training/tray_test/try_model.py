import sys, glob, cv2, numpy as np
sys.path.insert(0, sys.argv[1])
from packet_counter.detector import open_detector
det = open_detector(glob.glob(sys.argv[1] + "/models/openvino_yolox_s/fp32/*.xml")[0])
names = sys.argv[3:]
tiles = []
for n in names:
    im = cv2.imread(f"{sys.argv[2]}/frames/{n}")
    b, s = det.predict(im, 0.3)
    for (x1, y1, x2, y2), sc in zip(b.astype(int), s):
        cv2.rectangle(im, (x1, y1), (x2, y2), (0, 255, 0) if sc > 0.45 else (0, 0, 255), 2)
    cv2.putText(im, f"{(s > 0.45).sum()} (+{((s > 0.3) & (s <= 0.45)).sum()})", (5, 30), 0, 1, (0, 0, 255), 2)
    tiles.append(im)
cv2.imwrite(f"{sys.argv[2]}/try_s.jpg", cv2.resize(np.hstack(tiles), None, fx=0.6, fy=0.6))
