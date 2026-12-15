import sys, json, cv2, numpy as np
sys.path.insert(0, sys.argv[2])
from groups import group_boxes
T, S = sys.argv[1], sys.argv[3]
stats, tiles = [], []
for split in ("train", "valid", "test"):
    d = json.load(open(f"{T}/dataset/{split}/_annotations.coco.json"))
    by = {}
    for a in d["annotations"]:
        if a["category_id"] == 1:
            x, y, w, h = a["bbox"]; by.setdefault(a["image_id"], []).append([x, y, x + w, y + h])
    for k, im in enumerate(d["images"]):
        gs = group_boxes(by.get(im["id"], []), gap=120, W=im["width"], H=im["height"])
        stats.append([n for _, n in gs])
        if split == "train" and k % 27 == 5:
            img = cv2.imread(f"{T}/dataset/{split}/{im['file_name']}")
            for p in by.get(im["id"], []):
                cv2.rectangle(img, tuple(map(int, p[:2])), tuple(map(int, p[2:])), (0, 200, 0), 1)
            for g, n in gs:
                cv2.rectangle(img, tuple(map(int, g[:2])), tuple(map(int, g[2:])), (255, 0, 255), 4)
                cv2.putText(img, str(n), (int(g[0]) + 5, int(g[1]) + 40), 0, 1.4, (255, 0, 255), 3)
            tiles.append(cv2.resize(img, (360, 640)))
cv2.imwrite(f"{S}/old_groups.jpg", np.hstack(tiles))
from collections import Counter
print("groups per image:", Counter(len(s) for s in stats))
print("packets per group:", sorted(Counter(n for s in stats for n in s).items()))
