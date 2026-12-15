# Model and inference inventory

## Models physically present

| Artifact | Available evidence | Limits |
|---|---|---|
| `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn` | Tracked binary; 2,341,454 bytes; SHA-256 `5a4f5fae3e86e7aecd2ae5089771ffb0cace86a0a100a09aef2b75e04ef70714`. Git commit subject and README call it YOLOX-Nano, 416×256, INT8, MMSE, RK3566. Filename parser returns `(416,256)` as H×W. `rk_count.py` uses this exact path by default. | `file` reports generic data. Internal graph, tensor metadata, actual quantization, compiler/runtime compatibility, output details, and source checkpoint were not independently extracted. No sidecar manifest or embedded provenance was inspected/found. |

No ONNX, OpenVINO IR, PyTorch checkpoint, calibration set, training dataset, evaluation set or label set is tracked. Models are excluded by `.gitignore` generally, while this one binary was explicitly committed.

## Referenced model families and backends

| Family / format | Inference source | Expected contract from source | Status |
|---|---|---|---|
| YOLOX-Nano RKNN INT8 MMSE | `RKYOLOX` + RKNN Lite in `rk_count.py` | BGR 114-letterbox; uint8 NHWC; model outputs raw YOLOX logits in one, three, or nine layouts; stride/grid decode, sigmoid, NMS on CPU. | Only deployed app backend in source; binary is present but static contract remains unverified. |
| YOLOX OpenVINO IR | `YOLOXDetector` in `packet_counter/detector.py` | Sidecar `.yolox.json`; input BGR letterbox, float32 NCHW 0–255; decoded `[cx,cy,w,h,obj,classes]`; PC code multiplies objectness and class score then NMS. | Implemented, but no IR/sidecars tracked. |
| RF-DETR OpenVINO IR | `OpenVINODetector` | Optional `.rfdetr.json` metadata; RGB square resize, normalized NCHW float; outputs `pred_boxes` normalized cxcywh and `pred_logits`; sigmoid-derived threshold. | Implemented as earlier PC backend; no IR/metadata tracked. |
| RF-DETR PyTorch checkpoint | `TorchDetector` | `RFDETRSmall.from_checkpoint`; returns boxes/scores. | Optional, dependency/checkpoint not tracked. |
| RF-DETR RKNN / ONNX hybrid and CPU ONNX | `rknn_bench.py` only | RF-DETR backbone on NPU plus transformer head on CPU; or ONNX Runtime CPU. | Benchmark-only paths; all corresponding artifacts absent. Not board production flow. |
| YOLOX Tiny/S and two-class packet+group | training experiments and benchmarks | YOLOX single-class packet experiments; group experiments for tray classification. | Training/experiment code references them; no corresponding trained/exported models tracked. |

README also mentions comparison models RF-DETR Nano, YOLOX-Tiny/S and a tray packet+group model, but those are results/development claims rather than present deployable artifacts.

## Production model reproducibility evidence

The repository contains code that could participate in a YOLOX workflow:

- `training/yolox/exps/packet_yolox_nano.py` defines an experiment; `train_yolox.py` and `train.ps1` call an external YOLOX checkout with external COCO weights.
- `export_yolox.py` loads `training/runs/yolox/packet_yolox_<model>/best_ckpt.pth`, exports ONNX variants and specifies raw split heads.
- `convert_rknn_yolox.py` accepts named ONNX artifacts and calibration JPGs, uses RKNN Toolkit 2, chooses quantization algorithm including `mmse`, and exports `.rknn`.
- At runtime, `rk_yolox.py` obtains input dimensions from filename rather than model metadata and assumes the output layouts and stride order it decodes.

The current checkout lacks the exact source checkpoint, ONNX input, calibration image manifest, labels/data versions, exact command and package/tool versions used for this artifact beyond commit-level/requirements comments, RKNN conversion log/version report, output contract sidecar, and reference output fixture. Therefore the production model does not have sufficient repository-associated metadata to reproduce or independently qualify it. The generic name `one` in the file does not establish the actual output contract; source parser supports one/three/nine output layouts, but binary output tensors have not been inspected.

## Pre/postprocessing details established from source

- Production board filename string resolves to 416 high by 256 wide. Board preprocessor preserves aspect ratio, places pixels at top-left and pads BGR with 114; input contract is `NHWC` uint8. `RKYOLOX` calls `RKNNLite.load_rknn()` and `init_runtime()`.
- Conversion source describes raw box/objectness/class logits per strides 8, 16, 32 in split mode. Board decoder constructs grids from input dimensions and supports one, three and nine output tensors.
- PC YOLOX exporter also states BGR 0–255 and letterbox with pad 114, but its OpenVINO head includes decoding and the PC applies its own NMS.
- Quantization is described as INT8 MMSE by filename and Git/README claims; only actual model metadata or RKNN tooling on a controlled compatible environment can validate that.

## Qualification artifacts required later

Before production approval, associate the binary with its source commit/checkpoint digest, data/calibration identity, conversion command and toolkit version, full input/output tensor names/shapes/layout/dtype/quantization details, preprocessing spec, approved output fixture, and target runtime/driver compatibility evidence. Do not infer these from filename or README values alone.
