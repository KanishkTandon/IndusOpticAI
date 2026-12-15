"""Shared YOLOX settings for the packet dataset (1 class, 134 training frames, fine-tuned from COCO)."""
import os
from pathlib import Path

from yolox.exp import Exp as BaseExp

ROOT = Path(__file__).resolve().parents[3]


class PacketExp(BaseExp):
    def __init__(self):
        super().__init__()
        self.num_classes = 1
        self.data_dir = str(ROOT / "training" / "yolox_data")
        self.train_ann = "instances_train.json"
        self.val_ann = "instances_val.json"
        self.test_ann = "instances_test.json"
        self.output_dir = str(ROOT / "training" / "runs" / "yolox")

        # small dataset: shorter schedule than COCO's 300 epochs, evaluate often
        self.max_epoch = 150
        self.no_aug_epochs = 15       # last epochs without mosaic, as in YOLOX defaults
        self.warmup_epochs = 5
        self.eval_interval = 5
        self.print_interval = 10
        self.save_history_ckpt = False
        self.data_num_workers = 2     # Windows
        self.test_conf = 0.01         # for mAP; the counting pipeline uses its own threshold
        self.nmsthre = 0.65
