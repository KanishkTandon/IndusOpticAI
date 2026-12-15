"""YOLOX's tools/train.py with cuDNN autotuning switched off and the plain pycocotools evaluator.

YOLOX trains at a new input size every 10 iterations (multi-scale). With cudnn.benchmark on, every new
size triggers a cuDNN kernel search that takes ~50 s on an RTX 3050 laptop GPU (measured), which made
training ~20x slower. Without it each new size costs ~7 s once and a step takes ~0.3 s.
Same command-line arguments as YOLOX's tools/train.py.
"""
import sys
from pathlib import Path

YOLOX = Path(__file__).resolve().parents[1] / "third_party" / "YOLOX"
sys.path.insert(0, str(YOLOX / "tools"))
sys.path.insert(0, str(YOLOX))

import torch.backends.cudnn as cudnn  # noqa: E402
import torch  # noqa: E402

# Resuming reads our own full checkpoints (model + optimizer state). PyTorch >= 2.6 defaults torch.load to
# weights_only=True, which refuses them; these files are produced by this training script, so load them fully.
_torch_load = torch.load


def _load_own_checkpoint(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _torch_load(*args, **kwargs)


torch.load = _load_own_checkpoint
import yolox.layers  # noqa: E402
from pycocotools.cocoeval import COCOeval  # noqa: E402

# YOLOX's "fast" COCO evaluator compiles a C++ extension at first use (needs ninja + MSVC). Use the
# standard pycocotools evaluator instead: same numbers, a little slower, and only 29 val images.
yolox.layers.COCOeval_opt = COCOeval

import train as yolox_train  # noqa: E402  (YOLOX's tools/train.py)
from yolox.core import launch  # noqa: E402
from yolox.exp import check_exp_value, get_exp  # noqa: E402
from yolox.utils import configure_module, configure_nccl, configure_omp, get_num_devices  # noqa: E402


def main(exp, args):
    configure_nccl()
    configure_omp()
    cudnn.benchmark = False
    exp.get_trainer(args).train()


if __name__ == "__main__":
    configure_module()
    args = yolox_train.make_parser().parse_args()
    exp = get_exp(args.exp_file, args.name)
    exp.merge(args.opts)
    check_exp_value(exp)
    if not args.experiment_name:
        args.experiment_name = exp.exp_name
    num_gpu = get_num_devices() if args.devices is None else args.devices
    launch(main, num_gpu, args.num_machines, args.machine_rank, backend=args.dist_backend,
           dist_url="auto" if args.dist_url is None else args.dist_url, args=(exp, args))
