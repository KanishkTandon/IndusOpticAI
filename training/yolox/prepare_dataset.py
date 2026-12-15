"""Turn the Roboflow-style COCO dataset (training/dataset/{train,valid,test}) into the layout YOLOX reads.

training/yolox_data/
  annotations/instances_{train,val,test}.json   single category {id: 1, name: packet}
  train2017/  val2017/  test2017/               the same images, same split as RF-DETR
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "training" / "dataset"
DST = ROOT / "training" / "yolox_data"
SPLITS = {"train": ("train", "train2017"), "valid": ("val", "val2017"), "test": ("test", "test2017")}


def main():
    (DST / "annotations").mkdir(parents=True, exist_ok=True)
    for split, (ann_name, img_dir) in SPLITS.items():
        coco = json.loads((SRC / split / "_annotations.coco.json").read_text())
        out_dir = DST / img_dir
        out_dir.mkdir(exist_ok=True)
        for im in coco["images"]:
            dst = out_dir / im["file_name"]
            if not dst.exists():
                shutil.copy2(SRC / split / im["file_name"], dst)
        anns = [dict(a, category_id=1, iscrowd=a.get("iscrowd", 0), area=a["bbox"][2] * a["bbox"][3])
                for a in coco["annotations"] if a["category_id"] == 1]
        coco = dict(info=coco.get("info", {}), licenses=coco.get("licenses", []), images=coco["images"],
                    annotations=anns, categories=[{"id": 1, "name": "packet", "supercategory": "none"}])
        (DST / "annotations" / f"instances_{ann_name}.json").write_text(json.dumps(coco))
        print(f"{split:5s} -> {img_dir}: {len(coco['images'])} images, {len(anns)} boxes")


if __name__ == "__main__":
    main()
