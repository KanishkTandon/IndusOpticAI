import sys, json, cv2, numpy as np
sys.path.insert(0, sys.argv[1] + "/tools")
from groups import group_boxes
S, gap, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
names = sys.argv[4:]
tiles = []
for n in names:
    t = n[1:7]
    lab = json.load(open(f"{S}/fused_{t}.json"))
    im = cv2.imread(f"{S}/dense/{t}/{n}")
    for p in lab[n]:
        cv2.rectangle(im, tuple(map(int, p[:2])), tuple(map(int, p[2:])), (0, 220, 0), 2)
    for g, k in group_boxes(lab[n], gap, W=470, H=1296):
        cv2.rectangle(im, tuple(map(int, g[:2])), tuple(map(int, g[2:])), (255, 0, 255), 4)
        cv2.putText(im, str(k), (int(g[0]) + 8, int(g[1]) + 45), 0, 1.5, (255, 0, 255), 4)
    cv2.putText(im, n[1:-4], (5, 1285), 0, 0.8, (0, 0, 255), 2)
    tiles.append(im)
cv2.imwrite(out, cv2.resize(np.hstack(tiles), None, fx=0.5, fy=0.5))
