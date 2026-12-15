# Local runtime initialization plan

This is a plan and owner-reported environment record. The owner reports that the authorized project-local `.venv/` is already initialized and validated; Stage 2 did not inspect, modify, or execute it.

## Scope

Use one isolated **Linux x86_64 / Python 3.12** environment for the PC application and future local functional checks. Keep it separate from YOLOX/RF-DETR training, RKNN conversion and the aarch64 board runtime. The former Python 3.14.4 environment was declared disposable and Python 3.12 approved. The owner reports the project-local `.venv/` is now initialized and validated: Python 3.12.13, NumPy 2.5.5, OpenCV 5.1.0.95, OpenVINO 2026.5.1 and FFmpeg 8.0.1; Linux x86_64; OpenVINO CPU and GPU devices discovered; dependency consistency passed. These are owner-supplied results, not independently reproduced in Stage 2.

## Minimal PC runtime dependencies

`requirements-pc.txt` declares:

- `openvino==2026.5.1` — default PC inference backend.
- `numpy>=1.26` — arrays/preprocessing.
- `opencv-python==5.1.0.95` — frames, image operations, optional display and annotated video.

The application imports `cv2` and shared counter code imports `cv2`/NumPy; OpenVINO is imported when detector construction occurs. CSV, CLI, timing, paths and file operations use the standard library. No training, RKNN, PyTorch, Transformers or Node packages are required for the OpenVINO PC CLI. `ffmpeg` on `PATH` is optional per manifest/source and is used by `open_video()` for file decoding when present; OpenCV is the fallback. Camera checks additionally require an available Linux video device and permissions.

The reported environment corresponds to the intended PC-runtime separation. It does not establish that future manifest resolution is reproducible or validate application execution. No package installation or application execution was performed during Stage 2.

## Planned initialization sequence (future stage)

1. Before any later test, recheck Git branch/status/divergence under [collaboration policy](12_GIT_COLLABORATION_POLICY.md) and coordinate access to `.venv/` with the concurrent developer.
2. Preserve the owner-reported environment versions above; verify them only if a later stage explicitly needs reproducibility evidence.
3. Keep training, conversion and board runtime in separate environments and manifests.
4. For local functional execution, obtain a matching PC inference model and approved labeled video/expected results; execute only when that stage is authorized. Camera testing is optional and requires accessible camera hardware.

## Missing assets for functional execution

- **PC inference model:** `count_packets.py` defaults under `models/openvino/<precision>/`; its default is expected to find an OpenVINO XML model, e.g. `packet_rfdetr_s_int8.xml`. An RF-DETR export may use a `.rfdetr.json` sidecar; a YOLOX OpenVINO model requires the corresponding `.yolox.json` sidecar and decoded output contract. No PC XML/sidecar or PyTorch checkpoint is tracked.
- **Sample video:** Windows wrapper/PC benchmark expect `sample/sample.mp4`; that asset is not tracked. A controlled owner-approved video can be used instead.
- **Benchmark assets:** `benchmark.py` also expects `training/dataset/test` with COCO annotations. These are not tracked. Benchmarking is separate from an app smoke test.
- **Optional PyTorch route:** `--backend pytorch` needs the external RF-DETR package stack and `models/pytorch/packet_rfdetr_s.pth`; omit it from the minimal environment unless that path is specifically approved.

## Validation boundary

This plan does not claim Python 3.12 or the declared future-version pins are currently installable. It does not run an existing test suite; no tracked general PC test suite was identified in the Stage 1 inventory. Functional validation needs an actual compatible model, input video, expected results and a later explicit test authorization. Training, RKNN conversion and board/NPU runtime use their separate manifests and platform requirements.
