"""Fine-tune RF-DETR Small or Nano (Apache-2.0) on the packet dataset.

Defaults fit a 4 GB laptop GPU (RTX 3050): batch 2 x grad-accum 4 = effective batch 8.
Example (from the package root):
  python training\\train.py --epochs 40                 # Small, 512 input
  python training\\train.py --model nano --epochs 40    # Nano, 384 input
The best weights land in training\\runs\\rfdetr_<model>\\checkpoint_best_total.pth.
"""
import argparse
from pathlib import Path

from rfdetr import RFDETRNano, RFDETRSmall

HERE = Path(__file__).resolve().parent
MODELS = {"small": (RFDETRSmall, 512), "nano": (RFDETRNano, 384)}  # class, native input size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=MODELS, default="small")
    ap.add_argument("--dataset", default=str(HERE / "dataset"))
    ap.add_argument("--out", help="default: training/runs/rfdetr_<model>")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--resolution", type=int, help="default: the model's native size")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    cls, native = MODELS[args.model]
    args.out = args.out or str(HERE / "runs" / f"rfdetr_{args.model}")
    model = cls(resolution=args.resolution or native)
    model.train(
        dataset_dir=args.dataset,
        output_dir=args.out,
        epochs=args.epochs,
        batch_size=args.batch,
        grad_accum_steps=args.accum,
        lr=args.lr,
        num_workers=args.workers,
        early_stopping=True,
        early_stopping_patience=10,
        run_test=True,
    )


if __name__ == "__main__":  # required on Windows for dataloader workers
    main()
