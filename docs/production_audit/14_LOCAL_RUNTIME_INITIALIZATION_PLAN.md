# Local runtime initialization plan

This is a plan only. Stage 1 verification did not delete/recreate `.venv/`, install packages, run the app, or change dependency manifests.

## Scope

Prepare one isolated **Linux x86_64 / Python 3.12** environment for the PC application and future local functional checks. Keep it separate from YOLOX/RF-DETR training, RKNN conversion and the aarch64 board runtime. The owner has approved replacing the disposable Python 3.14.4 environment, but actual replacement is deferred until a later authorized work stage.

## Minimal PC runtime dependencies

`requirements-pc.txt` declares:

- `openvino==2026.5.1` — default PC inference backend.
- `numpy>=1.26` — arrays/preprocessing.
- `opencv-python==5.1.0.95` — frames, image operations, optional display and annotated video.

The application imports `cv2` and shared counter code imports `cv2`/NumPy; OpenVINO is imported when detector construction occurs. CSV, CLI, timing, paths and file operations use the standard library. No training, RKNN, PyTorch, Transformers or Node packages are required for the OpenVINO PC CLI. `ffmpeg` on `PATH` is optional per manifest/source and is used by `open_video()` for file decoding when present; OpenCV is the fallback. Camera checks additionally require an available Linux video device and permissions.

This is a manifest-based plan, not a promise that these exact package versions resolve for Python 3.12 on Linux x86_64. No package-index lookup, resolution or install was performed. Later setup should stop and record any resolver/native-wheel issue before changing versions; do not silently alter the manifest as part of initialization.

## Planned initialization sequence (future stage)

1. Recheck Git branch/status/divergence under [collaboration policy](12_GIT_COLLABORATION_POLICY.md), confirm no concurrent owner activity is using `.venv/`, and preserve the current audit documentation.
2. Confirm a Python 3.12 interpreter for Linux x86_64 is available. Do not rely on `setup_runtime.bat`: it is Windows-specific and its `uv` path selects Python 3.11.
3. Recreate the disposable `.venv/` using Python 3.12 (or use a separately named PC venv if concurrent work is using `.venv/`).
4. Install only the contents of `requirements-pc.txt` into that venv. Do not install training, conversion or board requirements into it.
5. Record interpreter path/version, OS/architecture, resolved package versions, install output and OpenVINO device list before any functional run. Runtime device availability is not established by the manifest.
6. For local functional execution, supply a matching PC OpenVINO model and sample/reference video, then run only after authorization for that later verification step. A camera test is optional and requires accessible camera hardware.

## Missing assets for functional execution

- **PC inference model:** `count_packets.py` defaults under `models/openvino/<precision>/`; its default is expected to find an OpenVINO XML model, e.g. `packet_rfdetr_s_int8.xml`. An RF-DETR export may use a `.rfdetr.json` sidecar; a YOLOX OpenVINO model requires the corresponding `.yolox.json` sidecar and decoded output contract. No PC XML/sidecar or PyTorch checkpoint is tracked.
- **Sample video:** Windows wrapper/PC benchmark expect `sample/sample.mp4`; that asset is not tracked. A controlled owner-approved video can be used instead.
- **Benchmark assets:** `benchmark.py` also expects `training/dataset/test` with COCO annotations. These are not tracked. Benchmarking is separate from an app smoke test.
- **Optional PyTorch route:** `--backend pytorch` needs the external RF-DETR package stack and `models/pytorch/packet_rfdetr_s.pth`; omit it from the minimal environment unless that path is specifically approved.

## Validation boundary

This plan does not claim Python 3.12 or the declared future-version pins are currently installable. It does not run an existing test suite; no tracked general PC test suite was identified in the Stage 1 inventory. Functional validation needs an actual compatible model, input video, expected results and a later explicit test authorization. Training, RKNN conversion and board/NPU runtime use their separate manifests and platform requirements.
