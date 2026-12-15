# As-is functional specification

This document separates README statements from behavior confirmed by source inspection. It is not an approved requirements specification. The READMEs describe a biscuit/bag conveyor use case; owner confirmation is required before treating operating assumptions, reject policy, wiring, or performance targets as requirements.

## Use case and user-visible behavior

**Documented:** count packets in each outer bag on a conveyor, compare against a configurable expected value (default 30), and signal green for OK or red for reject. The README also describes a tray line as experimental and not deployed.

**Source-confirmed:** the shared counter groups packet boxes into bags according to vertical gaps, tracks each group's bounding box over frames with greedy IoU, records counts only when the bag bounding box is inside top/bottom margins, and votes over those counts. `verdict()` yields `OK`, `SHORT`, or `OVER` if its agreement rule decides; otherwise `CHECK`. A too-short board observation is overridden to `CHECK`. The source does not model the stated 3-column by 10-row geometry; it counts detections, without column/row validation.

**Not established:** the production line's required bag geometry, speed, camera placement, allowed false reject/miss rate, expected count by product, and handling policy for unreadable/partial bags.

## Execution modes and inputs

| Mode | Source evidence and behavior | State |
|---|---|---|
| PC CLI | `count_packets.py --source` accepts a video path or numeric camera index through `open_video()`. Writes count CSV and optionally annotated MP4/display. | Implemented. |
| RK CLI | `rk_count.py --source` supports a default file, digit-index camera through OpenCV path, and PyAV file/network/device sources. Decoder option chooses PyAV or OpenCV. | Implemented in source; no input was exercised. |
| Browser UI | Upload video, choose an uploaded file, stream URL, or built-in sample; start/stop; stream annotations and events; download current run CSV. Upload routes accept known video extensions, up to the server's 4 GiB cap. | Implemented in source; sample asset absent from tracked files. |
| PC OpenVINO | `OpenVINODetector` supports RF-DETR-style IR; `YOLOXDetector` is selected if a `.yolox.json` sidecar exists. Model directories are external/absent. | Partially implemented, model assets absent. |
| PC PyTorch | Optional `TorchDetector` loads RF-DETR Small from checkpoint. | Partially implemented, package/checkpoint absent. |
| RKNN Lite | Board path uses `RKYOLOX` and `RKNNLite` only, with included RKNN default. | Implemented statically; runtime/NPU behavior unvalidated. |
| ONNX/RKNN benchmark alternatives | `rknn_bench.py` defines ONNX CPU, RKNN, and RF-DETR hybrid comparison paths. | Utility code exists; referenced ONNX/head/dataset assets absent. Not the production app backend. |

The PC command has `--expected`, `--conf`, `--gap`, `--edge`, `--min-agreement`; backend and device/model options. The board CLI exposes expected count, confidence, model, serial pins/pulses, decoder, CPU placement, frame cap, view/events and realtime options. The web UI exposes expected count, realtime playback and pulse enablement only; detector and counting parameters otherwise use board defaults.

## Detection, tracking and counting transitions

Source-confirmed in `packet_counter/counter.py`:

1. Sort detection boxes by top y coordinate; start a new group when the next top coordinate is more than `gap` pixels below the current group's maximum bottom. Discard groups smaller than `min_packets` (default 6).
2. Bound each group with one bag box. Match to existing tracks by descending IoU, greedily, at threshold 0.3; unmatched tracks age and are deleted after `max_lost` frames (half a second based on FPS at construction).
3. Mark a bag fully visible only when its box top/bottom are at least `edge` pixels from the frame edges (default 25). Count group cardinality on those frames only.
4. Select modal per-frame count; decide when modal share is at least 0.60, or when it is a unique mode with share at least 0.50 and at least 0.90 of observations within one packet. Compare modal count to expected value.
5. Board streaming mode decides after 3 frames since last fully visible; fewer than 3 full-view observations become `CHECK`. End-of-file flushes remaining observed bags. PC mode emits `results()` after reading input and does not use board pulse timing.

No independent persistent bag identity, encoder/belt position, cross-run reconciliation, operator correction, or count-reset command exists in the inspected application. Tracking IDs begin at 1 for each process run. Application state is in memory; CSV output is the run record.

## Hardware and communication

`PulseOutput` maps pin 7 to RTS/OK and pin 4 to DTR/reject, opens serial at 9600 baud, asynchronously queues pulses on a daemon worker thread, enforces a gap after each pulse, records sent pulses/errors in memory, and attempts to reopen the port on a later pulse after a send error. “auto” selects the first matching serial device path. `serial=none` is a dry run. PC app has no RS232 integration. A separate manual serial I/O tool is present. Actual adapter/relay/electrical behavior is not verified here.

## Persistence, reporting, logs and lifecycle

- The board postprocess worker opens the requested CSV, writes headers, flushes each bag row, and closes it after input completion. The UI names files with UTC timestamps under `results/`.
- PC mode writes `bag_counts.csv` and optionally `annotated.mp4` under its output directory.
- Board CLI prints frame/pipeline timings and bag/pulse summary; `--events` emits JSON lines for start/stats/bag/done/error/stopped. UI forwards process logs through SSE and retains a bounded in-memory log/state for the current process.
- UI controls one current/last run. Stop sends SIGTERM and escalates to SIGKILL after 8 seconds. RK app catches SIGTERM as `KeyboardInterrupt`, terminates child processes and releases NPU/shared memory in its stop path. Normal completion releases capture and detector resources in normal paths.
- No database, durable application state, rotation/retention policy, multi-user auth, audit trail, automatic network-stream reconnect, or persisted pulse error history is found in source. The README explicitly says a stopped stream ends the run and requires a manual restart.

## Evidence status summary

| Claim area | Documentation statement | Source-confirmed / partial / absent |
|---|---|---|
| Counting by expected packet count | README says configurable count and result classes. | Confirmed count-vote implementation; no product-shape validation. |
| Three overlapping pipeline stages and shared memory | README says stages overlap. | Confirmed process topology and fixed shared-memory ring in `rk_count.py`. |
| 61 fps / around 20 ms NPU / accuracy table | README reports measured values. | Not independently confirmed; benchmarks were not run and artifacts/test data are absent. |
| RS232 light control | README describes PL2303 and pins. | Pulse implementation found; real wiring, outputs and dropout behavior need hardware validation. |
| Browser UI | README lists routes/features. | Routes and front-end interactions found; no browser/server run. |
| PC same counting logic | README says same counting logic. | Shared `BagCounter` is used; inference, preprocessing, lifecycle and output differ. |
| Sample video | README calls it included/built-in. | Referenced but absent from tracked repository. |
| Automatic reconnect | README says stream failure ends a run. | Consistent with source: reader ends/errors; no reconnect loop. |
| Reset/persistence | Not specified. | New run starts a new in-memory counter; CSV per run; no cross-run count persistence/reset API. |
| External device protocol | RS232 control-line pulses only. | No higher-level serial protocol or input-controlled state machine found. |

See [findings register](08_AUDIT_FINDINGS_REGISTER.md) and [open questions](09_OPEN_QUESTIONS_AND_INFORMATION_GAPS.md).
