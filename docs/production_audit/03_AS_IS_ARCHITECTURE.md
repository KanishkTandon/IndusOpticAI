# As-is architecture

## Component view

```mermaid
flowchart LR
  Inputs[Video file / camera / network stream] --> Reader[RK reader process\nPyAV or OpenCV]
  Reader -->|letterboxed BGR uint8\nshared-memory ring + queue| Infer[RK parent process\nRKNN Lite YOLOX inference]
  Infer -->|raw output + frame metadata| Post[Postprocess child]
  Post --> Decode[YOLOX decode + NMS]
  Decode --> Counter[Shared BagCounter\ngroup / IoU track / vote]
  Counter --> CSV[Per-run CSV]
  Counter --> Pulse[PulseOutput worker\nUSB serial RTS/DTR]
  Post -->|JPEG length framing on fd 3| Node[Node UI server]
  Node --> Browser[Browser page\nMJPEG + SSE]
  Node -->|spawn py.sh rk_count.py| Infer
  Node --> Upload[uploads/]
  Node --> Results[results/]

  PC[PC count_packets.py] --> PCInput[OpenCV/FFmpeg video reader]
  PCInput --> PCDet[OpenVINO or optional RF-DETR PyTorch]
  PCDet --> Counter
  Counter --> PCOutputs[CSV / annotated MP4 / display]
```

The PC and board are separate application runners. The shared logic boundary is principally `BagCounter`, `CountConfig`, `draw()`, and `open_video()` imported by `count_packets.py`, plus shared verdict/count classes used by board postprocess. The board uses a separate RK-specific reader and detector implementation.

## Entry points and flow

| Entry point | Flow |
|---|---|
| `count_packets.py` | Parse CLI → construct OpenVINO or optional RF-DETR PyTorch detector → open source via `packet_counter.counter.open_video()` → serial per-frame predict → shared counter update → optional drawing/window/video → write CSV and print summaries. |
| `rk_count.py` | Parse CLI and infer model H/W from filename → allocate six-slot shared-memory input ring and queues → start reader process → start postprocess/CSV/RS232 process → load RKNN Lite in parent → read slots and run inference serially → send outputs to post process → flush bags on EOS → collect worker summaries and release resources. |
| `ui/server.js` | Start HTTP server and create upload/results directories → accept one run request → resolve source → spawn `py.sh rk_count.py --events --view-fd 3` → read JSON stdout, stderr and framed JPEG fd → broadcast state/log/stat/bag SSE and MJPEG → stop subprocess on request/server signal. |
| `benchmark.py` | Load test annotations and PC detectors, compute greedy IoU metrics and timings, optionally run complete PC pipeline, write report. |
| `speed_test.py` | Model-only OpenVINO configurations and optional pipeline benchmarks; includes alternate/overlapped performance paths. |
| `rknn_bench.py` | Instantiate selected RKNN/ONNX/hybrid detectors; measure, score against COCO annotation folder, optional serial/threaded pipeline; write report. |
| Training/export scripts | Separate offline data prep, training, threshold tuning, ONNX/OpenVINO/RKNN conversion and experimental tray tooling. They do not run from production application startup. |

`rk_count.py` can run without the UI; the UI launches the same board entry point. The systemd unit starts Node only. Model runtime is created in the Python parent after the reader and postprocess workers start; postprocess has no RKNN dependency.

## RK pipeline and data flow

```mermaid
sequenceDiagram
  participant UI as Node UI (optional)
  participant R as Reader process
  participant M as Shared memory / queues
  participant N as RK parent / NPU
  participant P as Postprocess child
  participant S as Serial worker
  participant F as CSV
  UI->>N: spawn rk_count.py (events, view fd)
  N->>M: allocate 6 × H × W × 3 uint8 slots
  N->>R: start selected decoder
  R->>M: decode and letterbox into free slot
  R->>N: frame index, slot, original H/W, timestamp
  N->>N: RKNNLite inference (serial call)
  N->>M: return slot to reader; enqueue outputs
  N->>P: raw outputs, frame metadata, optional frame copy
  P->>P: decode heads, score, NMS, group, track, vote
  P->>S: queue OK or reject pulse when bag closes
  P->>F: append and flush bag record
  P-->>UI: JSON events on stdout
  P-->>UI: length-framed JPEGs on fd 3
```

The board `post_proc` assigns `CountConfig` defaults except expected/confidence supplied from CLI. `finished()` emits each bag once after the exit delay and end-of-stream flush. Serial pulses are sent on a dedicated daemon thread, not in the per-frame hot path. CSV is append-by-row within a newly opened/truncated file per run.

## Acquisition and preprocessing

- The RK PyAV path opens files, RTSP/HTTP URLs and `/dev/videoN` through FFmpeg/PyAV; RTSP uses TCP and network timeout options. It converts decoded frames to `yuv420p`, resizes I420 planes, then converts the resized image to BGR directly into a ring slot.
- Optional RK OpenCV path uses `VideoCapture` and BGR resizing. Numeric sources become camera indices in OpenCV; arbitrary path/URL sources are passed through.
- RK model dimensions are read from filename text. Letterbox preserves aspect ratio, anchors image top-left and fills remainder with BGR value 114. Model input is NHWC uint8 BGR.
- PC `open_video()` uses OpenCV for cameras and either OpenCV or an ffmpeg subprocess for files. Its PC RF-DETR path converts BGR→RGB, scales, square-resizes, normalizes mean/std, and sends NCHW float. Its PC YOLOX path letterboxes in BGR and sends NCHW float 0–255.

## Detection and counting contracts

The RK detector accepts raw one-, three- or nine-output YOLOX layouts and decodes grid/stride offsets before NMS. The model-side converter and RK decoder source document output logits per stride as expected for split export. PC YOLOX expects an already-decoded model output, whereas RF-DETR-style PC decoding expects normalized `cxcywh` and logits. See [model inventory](05_MODEL_AND_INFERENCE_INVENTORY.md) and [Stage 1 verification](13_STAGE_1_VERIFICATION_REPORT.md) for the score-expression review and remaining output-contract limits.

Both production candidates feed `[x1,y1,x2,y2]` boxes in source-frame pixels to `BagCounter`; confidence values are not used after filtering. Counter config is in-memory and there is no durable counter state.

## Threading, processes and resource ownership

- RK reader and postprocess are daemon `multiprocessing` children using `fork`; parent owns the RKNN Lite object and shared memory. Six fixed-size slots plus free/input/output/info queues coordinate buffers and outputs. The inference parent serializes `infer()` calls.
- Postprocess creates the serial helper, CSV handle, and optional view writer thread. `PulseOutput` owns a daemon pulse thread and opened `serial.Serial`; `ViewWriter` owns a daemon thread and inherited fd wrapper. Shared-memory owner is the parent, which closes/unlinks it in `finally`.
- Node owns HTTP/SSE/MJPEG client sets, child process, upload/result directories and only in-memory run state. It handles SIGTERM/SIGINT by stopping the current child.
- PC mode is one Python process and does not instantiate serial/hardware interfaces. Benchmarks can add threads for overlap; those are utilities, not normal PC application flow.

Source has normal-path cleanup for video capture, ffmpeg child process, CSV, serial and RKNN. Failure-path resource behavior and forced termination behavior have not been runtime-tested.

## Relationships among requested folders

- `count_packets.py` is the earlier desktop/OpenVINO-oriented app; it imports `packet_counter`.
- `rk_count.py` is the board production runner; it imports board detector, shared `counter.py`, and `rs232.py`.
- `packet_counter/` is shared support code, with separate PC detector and RKNN YOLOX implementations.
- `board/` holds service and launch support plus manual I/O test; the service launches `ui/server.js`, not `rk_count.py` directly.
- `ui/` controls a child board app and presents its events and video.
- `training/` contains RF-DETR remnants/general tools, YOLOX training/export/conversion and tray experiments. It is offline tooling, not imported by the deployed app.
- `models/` currently contains only the RKNN production artifact. PC models and intermediate conversion artifacts are absent.
