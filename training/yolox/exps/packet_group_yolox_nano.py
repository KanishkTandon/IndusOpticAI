"""TEST: YOLOX-Nano with 2 classes (packet, group) on bag + tray-line data. Not used in production."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from packet_yolox_nano import Exp as NanoExp  # noqa: E402
from packet_base import ROOT  # noqa: E402

import yolox.data  # noqa: E402

_TrainTransform = yolox.data.TrainTransform


class ManyLabels(_TrainTransform):
    """Tray frames carry ~65 boxes (more after mosaic); YOLOX's 50/120 caps would silently drop some."""
    def __init__(self, max_labels=50, **kw):
        super().__init__(max_labels=400, **kw)


yolox.data.TrainTransform = ManyLabels  # the base Exp imports it from yolox.data at call time


class Exp(NanoExp):
    def __init__(self):
        super().__init__()
        self.num_classes = 2
        self.data_dir = str(ROOT / "training" / os.environ.get("PG_DATA", "yolox_data_v2"))
        self.test_ann = "instances_test.json"
        self.output_dir = str(ROOT / "training" / "runs" / "yolox_group")
        self.max_epoch = int(os.environ.get("PG_EPOCHS", 120))
        self.no_aug_epochs = 15
        self.eval_interval = 10
        self.data_num_workers = int(os.environ.get("PG_WORKERS", 2))
        self.exp_name = os.environ.get("PG_NAME", "packet_group_nano_r1")
