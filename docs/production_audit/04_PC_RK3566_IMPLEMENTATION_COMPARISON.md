# PC and RK3566 implementation comparison

The README's “same counting logic” is true only at the shared bag-counter layer. It does not imply equal detector behavior, frame transformations, timing, signals, UI, or validated results.

| Area | PC path | RK3566 path | Functional consequence / evidence |
|---|---|---|---|
| Entry and UI | `count_packets.py`; command line and optional OpenCV display. | `rk_count.py`; CLI or child process launched by Node UI. | Different lifecycle and output channels. |
| Inputs | OpenCV video/camera; files may go through an ffmpeg subprocess if available. | PyAV default for file/network/video device; optional OpenCV path. UI permits file upload, sample and stream URL. | Different decoders, color conversion and error/timeout paths. No reconnect loop in either app. |
| Preprocessing: RF-DETR | BGR→RGB, float [0,1], square resize, mean/std normalization, NCHW. | Not supported by production board runner. | Different geometry and normalization contract. |
| Preprocessing: YOLOX | PC OpenVINO path letterboxes top-left with 114, BGR, float 0–255 NCHW. | BGR letterbox top-left with 114; uint8 NHWC via shared memory. PyAV path resizes I420 before BGR conversion. | Same nominal spatial convention but color/backend/input layout and rounding path differ. |
| Inference backend | OpenVINO IR; optional RF-DETR PyTorch backend. YOLOX OpenVINO is selected by sidecar. | RKNN Lite YOLOX on RK3566 NPU. | PC inference cannot establish RKNN graph execution, quantization, runtime/driver, or NPU performance. |
| Included model | None for PC; expected OpenVINO/PyTorch files are ignored/absent. | One tracked RKNN model is app default. | PC run is not immediately reproducible from tracked assets. |
| Output contracts | RF-DETR normalized cxcywh + logits; YOLOX OpenVINO decoded coordinates/objectness/class probability. | Raw YOLOX outputs; `YOLOXDecoder` handles 1/3/9 output forms, sigmoid-derived scores and NMS. | Model-family output contracts differ. The disputed RK class-score expression is mathematically equivalent to multiplying objectness and class sigmoid probabilities; see verification report. |
| Tracking/counting | Imports shared `BagCounter`, `CountConfig`. Final rows from `results()` at end. | Same counter in postprocess. Emits after `exit_frames` and flushes at end. | Grouping and vote code shared; timing/when result becomes externally visible differs. |
| Counting options | CLI allows gap, edge, agreement, expected, confidence. | CLI allows expected/confidence; counter gap/edge/vote defaults. | Board users cannot adjust most count policy via supported board CLI/UI. |
| External hardware | No serial output. | Asynchronous RTS/DTR pulses and serial error count. | PC outcome has no actuator evidence. Actual hardware must be validated. |
| Persistence | Per-run CSV; optional annotated MP4. | Per-run CSV; no video file output in app; UI streams annotated JPEG. | Output schemas differ; PC rows contain first/last frame, board CSV rows include decision/pulse/latency fields. |
| Error handling | Video open raises; no supervisory service in repo. | Reader child sends some source errors; parent controls workers/shared memory; UI maps process exit to state. | Different detection/recovery path. Requires failure-injection validation. |
| Platform assumptions | Windows PC wrapper, OpenVINO CPU, with optional GPU PyTorch path. | aarch64 Linux, RKNN Lite, native `librknnrt.so`, Node.js and device permissions. | Separate platform-specific environment and operations. |

## Confirmed implementation differences

1. **Different model output contracts and box decoding.** `packet_counter/detector.py`'s YOLOX OpenVINO path receives already-decoded boxes with probability-valued objectness/classes, while RK's decoder consumes box offsets and objectness/class logits, applies sigmoid, grid/stride decoding and NMS. For score calculation, `sigmoid(obj_logit) / (1 + exp(-class_logit))` is exactly `sigmoid(obj_logit) * sigmoid(class_logit)`; F-001 is rejected as a false positive. Binary tensor metadata remains unavailable, so actual production artifact parity is still unverified.
2. **Different inference tensor layouts/dtypes and runtime.** PC YOLOX produces float32 NCHW input to OpenVINO, while RK sends uint8 NHWC to RKNN Lite. Their common model-family name does not prove graph parity.
3. **Source acquisition differs.** PC files may use external ffmpeg; board defaults to PyAV with direct YUV plane resizing and has separate OpenCV fallback. Streams are a board/UI mode, not a tested PC equivalent.
4. **Actuator/UI behavior only exists on board.** PC has no UI process, RS232 output or streaming decision events.
5. **Different report schemas and decision delivery.** PC finalizes after full source and emits rows via `results()`. Board emits rows as tracks exit and pulses output then, with decision-frame and latency data.
6. **Configuration surface differs.** Board CLI and UI don't expose `gap`, `edge`, or vote policy, though shared counter supports them; PC CLI exposes them.

## What can and cannot be concluded

Static inspection supports the code-path comparison above. It cannot establish equivalence of model weights/exports, exact RKNN quantized graph I/O, scores/boxes on matching frames, count agreement, performance, dropped frame behavior, output timing, or actuation. The PC model files and test data are absent. No PC or board execution was performed by design. Hardware qualification must use the actual target software stack and known reference footage.
