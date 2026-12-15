"""Turn a labels json ({frame: [[x1,y1,x2,y2,(score)], ...]}) into an RF-DETR COCO dataset.

Split is by time (not random) so near-duplicate consecutive frames don't leak into
validation: first 70% train, next 15% valid, last 15% test.
"""
import argparse
import json
import shutil
from pathlib import Path

from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True)
ap.add_argument("--labels", required=True)
ap.add_argument("--out", required=True)
args = ap.parse_args()

labels = json.loads(Path(args.labels).read_text())
names = sorted(labels)
n = len(names)
splits = {
    "train": names[: int(0.70 * n)],
    "valid": names[int(0.70 * n): int(0.85 * n)],
    "test": names[int(0.85 * n):],
}
out = Path(args.out)
if out.exists():
    shutil.rmtree(out)
for split, files in splits.items():
    d = out / split
    d.mkdir(parents=True)
    coco = {
        "info": {"description": "biscuit packets"},
        "categories": [{"id": 0, "name": "packets", "supercategory": "none"},
                       {"id": 1, "name": "packet", "supercategory": "packets"}],
        "images": [], "annotations": [],
    }
    aid = 0
    for iid, name in enumerate(files):
        src = Path(args.frames) / name
        shutil.copy(src, d / name)
        W, H = Image.open(src).size
        coco["images"].append({"id": iid, "file_name": name, "width": W, "height": H})
        for b in labels[name]:
            x1, y1, x2, y2 = b[:4]
            coco["annotations"].append({
                "id": aid, "image_id": iid, "category_id": 1,
                "bbox": [x1, y1, x2 - x1, y2 - y1], "area": (x2 - x1) * (y2 - y1), "iscrowd": 0,
            })
            aid += 1
    (d / "_annotations.coco.json").write_text(json.dumps(coco))
    print(split, len(files), "images,", aid, "boxes")
