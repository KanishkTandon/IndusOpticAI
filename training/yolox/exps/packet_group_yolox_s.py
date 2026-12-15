"""TEST: YOLOX-S with 2 classes (packet, group): the teacher that re-labels the tray frames. Not used in production."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from packet_group_yolox_nano import Exp as GroupNano  # noqa: E402  (2 classes, data, 400-label cap)


class Exp(GroupNano):
    def __init__(self):
        super().__init__()
        self.depth = 0.33
        self.width = 0.50
        self.input_size = (640, 640)
        self.test_size = (640, 640)
        self.random_size = (14, 26)
        self.mosaic_scale = (0.1, 2)
        self.mosaic_prob = 1.0
        self.exp_name = os.environ.get("PG_NAME", "packet_group_s_r1")

    def get_model(self, sublinear=False):  # standard (non-depthwise) YOLOX-S
        from yolox.exp import Exp as BaseExp
        return BaseExp.get_model(self)
