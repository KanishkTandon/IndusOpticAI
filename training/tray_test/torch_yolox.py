"""Run a trained YOLOX checkpoint (2 classes: packet, group) in PyTorch on the GPU."""
import os, sys, numpy as np, torch, cv2
ROOT = os.environ["PC_ROOT"]
sys.path.insert(0, ROOT + "/training/third_party/YOLOX")
sys.path.insert(0, ROOT + "/training/yolox/exps")
from yolox.exp import get_exp
from yolox.utils import postprocess


class TorchYOLOX:
    def __init__(self, exp_file, ckpt, size=None, conf=0.1, nms=0.5):
        exp = get_exp(exp_file)
        self.size = size or exp.test_size            # (H, W)
        self.model = exp.get_model().eval().cuda().half()
        sd = torch.load(ckpt, map_location="cpu", weights_only=False)  # our own checkpoint
        self.model.load_state_dict(sd["model"])
        self.nc, self.conf, self.nms = exp.num_classes, conf, nms

    @torch.no_grad()
    def __call__(self, bgr):
        H, W = self.size
        r = min(H / bgr.shape[0], W / bgr.shape[1])
        nh, nw = int(bgr.shape[0] * r), int(bgr.shape[1] * r)
        canvas = np.full((H, W, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x = torch.from_numpy(canvas.transpose(2, 0, 1)[None].copy()).cuda().half()
        out = postprocess(self.model(x).float(), self.nc, self.conf, self.nms, class_agnostic=False)[0]
        if out is None:
            return np.zeros((0, 6), np.float32)
        o = out.cpu().numpy()
        boxes = o[:, :4] / r
        boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, bgr.shape[1]); boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, bgr.shape[0])
        return np.concatenate([boxes, (o[:, 4] * o[:, 5])[:, None], o[:, 6:7]], 1)  # x1 y1 x2 y2 score cls
