"""YOLOX-S on packets: same depth/width/augmentation as YOLOX's exps/default/yolox_s.py, 640 input."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from packet_base import PacketExp  # noqa: E402


class Exp(PacketExp):
    def __init__(self):
        super().__init__()
        self.depth = 0.33
        self.width = 0.50
        self.input_size = (640, 640)
        self.test_size = (640, 640)
        self.exp_name = os.path.split(os.path.realpath(__file__))[1].split(".")[0]
