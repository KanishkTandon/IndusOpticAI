# Repository inventory

The inventory below covers the 60 Git-tracked files at baseline `6385765`. File responsibilities are classified from source contents and references, not names alone. Ignored data and generated files are listed separately.

## Tracked files by responsibility

| Area | Files | Actual responsibility |
|---|---|---|
| Project and ignore policy | `.gitattributes`, `.gitignore`, `README.md` | Text conventions, excluded local/model/data outputs, user and development documentation. The README includes operational, performance, license, and validation claims not revalidated here. |
| PC application | `count_packets.py` | CLI runner for video/camera input; OpenVINO or optional PyTorch detector; annotated video, display, CSV, summary. |
| Shared packet counter | `packet_counter/__init__.py`, `counter.py` | Public exports; grouping detections into bag boxes, greedy IoU tracking, per-frame vote, verdict, drawing, and OpenCV/FFmpeg video iteration. |
| PC detectors | `packet_counter/detector.py` | OpenVINO RF-DETR-style outputs and YOLOX outputs, optional RF-DETR PyTorch model, preprocessing and output decoding. |
| RK3566 detector | `packet_counter/rk_yolox.py` | Model-size parsing from filename, BGR letterbox helpers, raw YOLOX output decoding/NMS, RKNN Lite loading and release. |
| RK3566 application | `rk_count.py` | Pipeline orchestration, video readers, shared-memory slots, RKNN inference, postprocessing/counting, RS232, CSV, JSON event stream, annotated JPEG framing, CLI. |
| RS232 | `packet_counter/rs232.py`, `board/usb_io_test.py` | Asynchronous DTR/RTS pulse output and manual serial-line test utility. |
| Web interface | `ui/server.js`, `ui/public/index.html` | Node built-in HTTP server; video upload/source selection, run process control, SSE events, MJPEG relay, CSV; browser UI. |
| Board deployment | `board/README.txt`, `board/indusoptic-ui.service`, `board/py.sh` | Board notes, root systemd unit and Python launcher adding `/root/packetcounter/site` to `PYTHONPATH`. |
| Windows PC wrappers | `requirements-pc.txt`, `setup_runtime.bat`, `run_counter.bat` | OpenVINO/NumPy/OpenCV manifest and Windows virtual environment/setup and execution wrappers. |
| Board dependencies | `requirements-board.txt` | RKNN Lite, PyAV, NumPy, OpenCV headless, pyserial for a claimed Python 3.12 aarch64 board. |
| Conversion dependencies | `requirements-rknn.txt` | RKNN Toolkit 2, ONNX, NumPy, Torch and OpenCV for x86-64 Linux/WSL conversion. |
| Training dependencies | `requirements-training.txt` | YOLOX training/export support libraries for claimed Python 3.11 GPU workstation. |
| PC benchmark | `benchmark.py` | Detector accuracy, latency, optional full PC pipeline comparison; writes Markdown/JSON results. |
| PC speed utility | `speed_test.py` | OpenVINO model-only and full-pipeline measurements, including alternate/overlapped PC pipeline paths. |
| RK board benchmark | `rknn_bench.py` | RKNN and ONNX detector latency/accuracy and optional full/threaded pipeline; includes RF-DETR hybrid paths. |
| Included model | `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn` | Opaque tracked RKNN binary used as `rk_count.py` default. Size 2,341,454 bytes; SHA-256 `5a4f5fae3e86e7aecd2ae5089771ffb0cace86a0a100a09aef2b75e04ef70714`. |
| Generic RF-DETR tooling | `training/train.py`; `training/tools/{autolabel,build_dataset,convert_rknn,export_onnx,export_openvino,export_resolution,fuse_labels,short_bag_test,split_onnx}.py` | Earlier RF-DETR workflow: label generation/fusion, dataset packaging, training, export and RKNN conversion/experiments. Not a direct reproducible path to the included YOLOX model. |
| YOLOX tooling | `training/yolox/convert_rknn_yolox.py`, `export_yolox.py`, `prepare_dataset.py`, `train.ps1`, `train_yolox.py`, `tune_threshold.py`; `training/yolox/exps/{packet_base,packet_group_yolox_nano,packet_group_yolox_s,packet_yolox_nano,packet_yolox_s,packet_yolox_tiny}.py` | YOLOX experiment configuration, training wrapper, export, threshold tuning, dataset prep, and RKNN conversion; includes packet+group experimental models. |
| Tray experiments | `training/tray_test/{build_v2,check_old_groups,count_test,extract,groups,probe,raw_yolox,relabel,sheet,strip,torch_yolox,try_model}.py` | Experimental packet/group tray-video extraction, relabeling, visualization, and counting. Not wired into the production board app. |

All listed Python/PowerShell/HTML/JavaScript/configuration files were included in the static review. The long-tail training helpers were classified from docstrings, imports, argument/path references, and call relationships; no training script was run. Individual coding quality of every experimental helper is outside Stage 1's focus on reconstructing application behavior.

## Referenced but absent from tracked repository

The `.gitignore` excludes all `models/`, `sample/`, uploads, results, training datasets/runs, and `training/third_party/`; the production RKNN is force-tracked as an exception in practice. At baseline, these application references have no corresponding tracked files:

| Missing path/resource | Used or described by |
|---|---|
| `sample/sample_h264.mp4` | RK app default, web UI Sample source, board notes, README examples. |
| `sample/sample.mp4` | Windows wrapper and PC benchmark defaults. |
| PC OpenVINO XML models / sidecars under `models/openvino...` | `count_packets.py`, `packet_counter/detector.py`, benchmark/speed tools and export scripts. |
| PyTorch/RF-DETR checkpoints under `models/pytorch/` | PC optional backend and RF-DETR training/export tools. |
| ONNX models under `models/onnx/` | conversion, board benchmark, export utilities. |
| `training/third_party/YOLOX/` and COCO checkpoint files | YOLOX training/export imports and PowerShell wrapper. |
| Training datasets, calibration images, annotated labels, tray clips | Training and conversion workflows. |
| Board `site/` wheel tree and native `librknnrt.so` | board launcher and requirements comments. |
| `package.json`, lockfile, `node_modules/` | None required by the UI source; it uses Node built-ins. |

Absent paths may exist in an external deployment or ignored working tree; their presence on the target board cannot be established here.

## Generated and local artifacts

`results/`, `uploads/`, video/dataset/model patterns, Python caches, `node_modules/`, and `.venv/` are ignored. A local `.venv/` directory was present, but its package contents were not inspected or treated as validated runtime evidence. Application execution would generate CSVs, uploaded files, benchmark Markdown/JSON, model exports, training checkpoints, calibration images, and review datasets in paths described by the relevant utilities.

## Git history

The available history contains three commits, all dated 2026-12-15:

1. `1f7136a` — initial 57-file application, UI and training tools (with then-existing combined runtime manifest).
2. `8bddf7e` — split requirements into board, PC, RKNN conversion and training manifests; changed README and Windows setup references.
3. `6385765` — added the production RKNN file and updated README model claim.

The baseline is the current tip, tag and `main`/`origin/main` ref at inspection. No additional branches or older implementation versions were found in the available log.
