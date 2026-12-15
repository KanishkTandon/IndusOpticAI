"""Split an RF-DETR ONNX model into backbone (for the NPU) and transformer head (for the CPU).

Rockchip's RK3566 runtime has no GridSample, which RF-DETR's deformable-attention decoder needs.
The backbone (DINOv2 + projector) is nearly all the compute and has no GridSample, so it goes to the
NPU; the small transformer head (query selection + 2-3 decoder layers) runs on the CPU.

  python training/tools/split_onnx.py models/onnx/packet_rfdetr_n_384.onnx
  -> models/onnx/packet_rfdetr_n_384_backbone.onnx, models/onnx/packet_rfdetr_n_384_head.onnx
"""
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx.utils import Extractor


def split_point(model):
    """Output of the last projector node: the feature map everything after it is computed from."""
    last = [n for n in model.graph.node if "/projector/" in n.name][-1]
    return last.output[0]


def main():
    src = Path(sys.argv[1])
    model = onnx.shape_inference.infer_shapes(onnx.load(str(src)))  # Extractor needs every tensor's shape
    cut = split_point(model)
    inp = model.graph.input[0].name
    outs = [o.name for o in model.graph.output]
    ex = Extractor(model)
    back = ex.extract_model([inp], [cut])
    head = ex.extract_model([cut], outs)
    # the head must not reach back to the image input
    assert inp not in {i.name for i in head.graph.input}, "head still depends on the image input"
    for part, tag in ((back, "backbone"), (head, "head")):
        dst = src.with_name(f"{src.stem}_{tag}.onnx")
        onnx.save(part, str(dst))
        ops = {n.op_type for n in part.graph.node}
        print(f"{tag}: {dst.name}  nodes={len(part.graph.node)}  GridSample={'GridSample' in ops}  "
              f"inputs={[(i.name, [d.dim_value for d in i.type.tensor_type.shape.dim]) for i in part.graph.input]}")

    # check: backbone + head == full model
    import onnxruntime as ort
    size = model.graph.input[0].type.tensor_type.shape.dim[-1].dim_value
    x = np.random.default_rng(0).standard_normal((1, 3, size, size)).astype(np.float32)
    full = ort.InferenceSession(str(src)).run(None, {inp: x})
    feat = ort.InferenceSession(str(src.with_name(f"{src.stem}_backbone.onnx"))).run(None, {inp: x})[0]
    hs = ort.InferenceSession(str(src.with_name(f"{src.stem}_head.onnx")))
    two = hs.run(None, {hs.get_inputs()[0].name: feat})
    print("max difference vs full model:", [float(np.abs(a - b).max()) for a, b in zip(full, two)],
          "| feature map", feat.shape)


if __name__ == "__main__":
    main()
