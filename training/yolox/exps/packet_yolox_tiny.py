"""YOLOX-Tiny on packets: same settings as YOLOX's exps/default/yolox_tiny.py, 416 input."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from packet_base import PacketExp  # noqa: E402


class Exp(PacketExp):
    def __init__(self):
        super().__init__()
        self.depth = 0.33
        self.width = 0.375
        self.input_size = (416, 416)
        self.test_size = (416, 416)
        self.mosaic_scale = (0.5, 1.5)
        self.random_size = (10, 20)
        self.enable_mixup = False
        self.exp_name = os.path.split(os.path.realpath(__file__))[1].split(".")[0]
