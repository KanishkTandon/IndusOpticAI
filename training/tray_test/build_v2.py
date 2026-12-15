"""packet + group dataset for YOLOX (category 1 packet, 2 group).

old bag images: same train/val/test split as before; group = tight box around each bag's packets (gap 40 px).
tray line: fused auto-labels; video 142507 is held out as test, 142121 train, 142614 first 80% train / last 20% val.
Old training images are listed twice so the new frames don't swamp the bag line."""
import sys, json, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from groups import group_boxes

T, S, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
TRAY_GAP, STEP = float(sys.argv[4]), int(sys.argv[5])      # group gap in tray frames, keep every STEP-th labelled frame
CATS = [{"id": 1, "name": "packet"}, {"id": 2, "name": "group"}]
sets = {k: {"images": [], "annotations": []} for k in ("train", "val", "test")}
ids = {"img": 0, "ann": 0}

def add(split, file_name, src, w, h, packets, gap, copies=1):
    dst = OUT / f"{split}2017" / file_name
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        shutil.copy2(src, dst)
    for _ in range(copies):
        ids["img"] += 1
        sets[split]["images"].append({"id": ids["img"], "file_name": file_name, "width": w, "height": h})
        boxes = [(p, 1) for p in packets] + [(g, 2) for g, _ in group_boxes(packets, gap, W=w, H=h)]
        for (x1, y1, x2, y2), c in boxes:
            ids["ann"] += 1
            sets[split]["annotations"].append({"id": ids["ann"], "image_id": ids["img"], "category_id": c,
                "bbox": [x1, y1, x2 - x1, y2 - y1], "area": (x2 - x1) * (y2 - y1), "iscrowd": 0})

for split, dst in (("train", "train"), ("valid", "val"), ("test", "test")):
    d = json.load(open(T / "dataset" / split / "_annotations.coco.json"))
    by = {}
    for a in d["annotations"]:
        if a["category_id"] == 1:
            x, y, w, h = a["bbox"]; by.setdefault(a["image_id"], []).append([x, y, x + w, y + h])
    for im in d["images"]:
        add(dst, im["file_name"], T / "dataset" / split / im["file_name"], im["width"], im["height"],
            by.get(im["id"], []), 40, copies=2 if dst == "train" else 1)

for tag in ("142121", "142507", "142614"):
    lab = json.load(open(S / f"fused_{tag}.json"))
    names = sorted(lab)[::STEP]
    for i, n in enumerate(names):
        split = "test" if tag == "142507" else ("val" if tag == "142614" and i >= 0.8 * len(names) else "train")
        add(split, n, S / "dense" / tag / n, 470, 1296, lab[n], TRAY_GAP)

(OUT / "annotations").mkdir(parents=True, exist_ok=True)
for k, v in sets.items():
    json.dump(dict(v, categories=CATS), open(OUT / "annotations" / f"instances_{k}.json", "w"))
    np_ = sum(a["category_id"] == 1 for a in v["annotations"]); ng = len(v["annotations"]) - np_
    print(f"{k:5s}: {len(v['images'])} images, {np_} packet boxes, {ng} group boxes")
