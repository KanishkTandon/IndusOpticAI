# Dependency and runtime assessment

This is a manifest/source comparison, not an installation or compatibility test. Four tracked requirements files are present.

## Manifest purpose and declared environments

| File | Declared purpose / versions | Native or platform-sensitive elements |
|---|---|---|
| `requirements-board.txt` | Python 3.12, aarch64, Ubuntu 24.04; `rknn-toolkit-lite2==2.5.0`, `av==19.1.0`, `numpy==2.2.6`, `opencv-python-headless==4.12.0.88`, `pyserial==3.5`. Comments require `librknnrt.so`, offline wheels unpacked into `site/`. | Rockchip binary runtime and vendor kernel/driver; aarch64 wheels; PyAV/FFmpeg native libraries; OpenCV native libraries. Node v24 is a separate system requirement. |
| `requirements-pc.txt` | Windows first-version path; `openvino==2026.5.1`, `numpy>=1.26`, `opencv-python==5.1.0.95`. Comments describe optional ffmpeg and optional RF-DETR package set. | OpenVINO binaries/device plugin, OpenCV, optional ffmpeg and Torch/CUDA stack. |
| `requirements-rknn.txt` | Python 3.12 x86-64 Linux/WSL conversion; `rknn-toolkit2==2.5.0`, `onnx==1.18.0`, `numpy==1.26.4`, `torch==2.4.0`, unpinned `opencv-python-headless`. | Rockchip compiler/toolkit host compatibility; CPU Torch wheel noted; platform is explicitly restricted. |
| `requirements-training.txt` | Python 3.11 with NVIDIA GPU; Torch 2.11.0 and torchvision 0.26.0 CUDA install is documented separately, not pinned as requirements lines. YOLOX checkout/weights are external. Declares NumPy 2.4.6, OpenCV 5.1.0.95, utility packages, pycocotools, ONNX 1.23.2, ONNX Runtime 1.32.0, PyAV 18.1.1 and SciPy 1.17.1. | CUDA Torch/torchvision, pycocotools native extension, OpenCV/NumPy and compiler/toolchain dependencies. |

## Source imports and undeclared dependencies

- Board source directly imports NumPy, OpenCV, PyAV, RKNN Lite and `serial` (provided by pyserial); these are declared in board manifest. Node UI imports only Node built-ins, as documented.
- PC source directly imports OpenCV/NumPy and lazily imports OpenVINO or `rfdetr`; base PC manifest covers the former two/OpenVINO. RF-DETR's package set is comments-only optional content. `TorchDetector` uses the RF-DETR package and Torch transitively; `training/train.py` imports `rfdetr` directly.
- YOLOX source requires the external `training/third_party/YOLOX` checkout and Torch/torchvision ecosystem. The training manifest describes Torch installation separately and does not pin it. `training/tools/build_dataset.py`, `autolabel.py`, and tray tools import `PIL`/Pillow, which is not listed directly in any of the four manifests. `autolabel.py` also imports torchvision/Transformers and the OWLv2 model stack; RF-DETR optional comments mention transformers but do not describe all scripts' requirements.
- RKNN conversion's `opencv-python-headless` is unpinned; no lock file, hashes, wheel inventory, or full native-library manifest is present.
- `rknn_bench.py` imports `onnxruntime`, absent from board requirements. This is acceptable only if the benchmark is provisioned separately; it must not be mistaken for production board runtime scope.
- PC `speed_test.py` imports OpenVINO eagerly. `benchmark.py` uses shared import paths and model artifacts absent from checkout.

These are static undeclared/externally supplied dependency observations, not a claim that imports necessarily fail in a particular environment.

## Version and environment risks

1. Stage 1 host inventory reported Python 3.14.4. The owner subsequently approved and reports initialization of the project-local Linux x86_64 Python 3.12.13 `.venv/` with NumPy 2.5.5, OpenCV 5.1.0.95, OpenVINO 2026.5.1 and FFmpeg 8.0.1; OpenVINO CPU/GPU discovery and dependency consistency passed. Stage 2 did not inspect or run that environment. This reported environment is aligned with the PC manifest's intended stack, but does not establish application functional compatibility. Windows setup chooses Python 3.11 when `uv` exists; training remains a separate Python 3.11 workflow.
2. The owner-supplied target inventory identifies Armbian-unofficial 25.11.0-trunk noble, whose base distribution is Ubuntu 24.04 LTS, on KICKPI QHZIW TX6S/RK3566 with kernel `6.1.115-vendor-rk35xx`. This is consistent with the README's Ubuntu 24.04 base userspace; no base-distribution mismatch is asserted. Armbian-specific compatibility with installed vendor RKNN runtime and kernel driver is not established. System Python 3.12.3 is known, but the service's effective interpreter and installed package versions are not.
3. Board `numpy==2.2.6` / OpenCV 4.12 and training `numpy==2.4.6` / OpenCV 5.1 are distinct stacks; conversion pins NumPy 1.26.4 and RKNN toolkit separately. README explicitly asks for separate conversion/training environments, consistent with conflicting pins, but no lock or wheel-provenance record exists.
4. Requirements comments use future release values relative to historical ecosystem assumptions only as of their stated audit baseline; no online package verification was performed. The audit's current date is supplied 2026-12-15, and version availability/support is not validated.
5. Native/system dependencies include `librknnrt.so`, NPU kernel driver/device integration, FFmpeg libraries (through PyAV and optional ffmpeg executable), video device access, serial device access, Node.js v24, and platform-appropriate OpenCV/OpenVINO binaries. They are not captured by Python requirements alone.

## Assessment

Manifests are purpose-separated but are not complete reproducible environment specifications. Stage 2 performed no install, package resolution, import check or runtime test. The owner-reported PC Python 3.12 environment is initialized but was not independently verified; PC model/labels are still missing. Board system Python 3.12.3 does not prove the app uses it; target runtime compatibility remains unvalidated. See F-004 and F-005 in the findings register and [the PC runtime record](14_LOCAL_RUNTIME_INITIALIZATION_PLAN.md).
