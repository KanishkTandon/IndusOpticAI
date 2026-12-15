# Cumulative audit findings register

This register preserves Stage 1 IDs and dispositions. Stage 2 findings were inspected against source commit `43f768ba86255f315b117c96c3c5fe4fe0db2cbb` on `production-readiness-audit`. New findings start at F-011. “Severity” is preliminary impact, not a production risk acceptance.

## Disposition summary

| State | IDs | Count |
|---|---|---:|
| Active | F-003–F-008, F-010–F-019 | 16 |
| Closed/resolved | F-002 | 1 |
| Rejected false positive | F-001 | 1 |
| Closed | F-009 | 1 |

Active severity: 5 High (F-003, F-013, F-014, F-015, F-017), 10 Medium (F-004–F-006, F-008, F-010–F-012, F-016, F-018, F-019), and 1 Low (F-007).

| ID | Title | Category | Severity | Evidence classification / disposition |
|---|---|---|---|---|
| F-001 | RK YOLOX class confidence/objectness expression | Inference correctness | High (initial) | `REJECTED_FALSE_POSITIVE` |
| F-002 | Default/sample input asset absent from tracked repo | Packaging / startup | Medium (initial) | `CLOSED_RESOLVED_BY_ASSET_INTEGRATION` |
| F-003 | Production RKNN model lacks reproducible conversion and tensor metadata | Model provenance | High | `INFORMATION_GAP` |
| F-004 | Effective application interpreter and installed RKNN/runtime stack unverified | Runtime compatibility | Medium | `INFORMATION_GAP` |
| F-005 | Dependency manifests omit direct imports or rely on external environment content | Dependencies / reproducibility | Medium | `CONFIRMED_STATIC` |
| F-006 | README performance, accuracy and RS232 claims are not tied to current target evidence | Operations / evidence | Medium | `INFORMATION_GAP` |
| F-007 | PC execution path lacks its inference model | PC/RK qualification | Low | `CONFIRMED_STATIC` |
| F-008 | RS232 electrical behavior is not qualified on production wiring | Hardware integration | Medium | `HARDWARE_VALIDATION_REQUIRED` |
| F-009 | Field effect of RK score expression discrepancy | Inference qualification | High (initial) | `CLOSED` |
| F-010 | RK benchmark mishandles exported one/three-output raw YOLOX layouts and rectangular model names | Qualification utility | Medium | `CONFIRMED_STATIC` |
| F-011 | Bag CSV/UI report a requested pulse as though it were sent | Output reporting | Medium | `CONFIRMED_STATIC` |
| F-012 | Serial reconnection depends on a later pulse event; failed signals are not recovered or expired | Serial reliability | Medium | `REQUIRED_FUNCTIONAL_ENHANCEMENT` |
| F-013 | Application does not monitor DCD for the pre-packing presence trigger | Trigger functionality | High | `REQUIRED_FUNCTIONAL_ENHANCEMENT` |
| F-014 | No validated per-installation application profile or pre/post mode configuration | Configuration / application separation | High | `REQUIRED_FUNCTIONAL_ENHANCEMENT` |
| F-015 | IoU-only tracking can split or merge inspection-unit identity under motion/occlusion | Counting correctness | High | `SUSPECTED_REQUIRES_VALIDATION` |
| F-016 | The <50 ms physical input-to-output target is not measured; current latency ends at queueing | Latency qualification | Medium | `INFORMATION_GAP` |
| F-017 | Runtime child-process failure can leave the pipeline blocked without supervision/restart | 24x7 reliability | High | `CONFIRMED_STATIC` |
| F-018 | UI retains every bag row in memory for the lifetime of a live run | Long-run resource use | Medium | `SUSPECTED_REQUIRES_VALIDATION` |
| F-019 | Pre-packing footage and labeled unit-level ground truth are not in the integrated repository | Qualification data | Medium | `INFORMATION_GAP` |

## F-001 — RK YOLOX class confidence/objectness expression

- **Disposition history:** Initially reported High / `CONFIRMED_STATIC`; Stage 1 verification marked `REJECTED_FALSE_POSITIVE`.
- **Evidence:** `packet_counter/rk_yolox.py:125-132`; raw logits are described in `training/yolox/export_yolox.py:41-57,87-101`.
- **Resolution:** `sigmoid(o)/(1+exp(-c)) = sigmoid(o)*sigmoid(c)`. Max-logit reduction commutes with sigmoid. No defect is supported. See `13_STAGE_1_VERIFICATION_REPORT.md`.

## F-002 — Default/sample input asset absent from tracked repo

- **Disposition history:** `CONFIRMED_STATIC` at source baseline `6385765`; closed after upstream asset integration at `f88246f`, merged in source commit `43f768b`.
- **Evidence:** `sample/sample_h264.mp4` is tracked at current HEAD, 32,326,337 bytes, SHA-256 `7ef3d6ff57b5bd4fe2e25f1bf11972b6164f3a22b04eb55738e6855d374dd94d`. README was updated in `43f768b`.
- **Resolution:** The board/UI default sample path now exists in the integrated repository. This does not provide labeled ground truth or validate sample results.

## F-003 — Production RKNN model lacks reproducible conversion and tensor metadata

- **Severity/status:** High / `INFORMATION_GAP`.
- **Evidence:** Tracked model `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn`; `training/yolox/export_yolox.py`; `training/yolox/convert_rknn_yolox.py`; ignored source checkpoints/datasets under `.gitignore`.
- **Observed gap:** No matching source checkpoint/hash, calibration manifest, conversion record/tool version, RKNN tensor metadata or approved model fixture is associated with the binary. Its size/hash are in `22_REFERENCE_ASSET_INVENTORY.md`.
- **Consequence:** Independent rebuild and output-contract regression cannot yet be reproduced.
- **Recommended resolution/qualification:** Obtain the model handoff artifacts in `15_DEVELOPER_HANDOFF_REQUIREMENTS.md`; record input/output names, layout, dtype and quantization metadata; compare to controlled tensors on the approved target.
- **Hardware:** Required for runtime/NPU qualification, not to gather provenance.

## F-004 — Effective application interpreter and installed runtime stack unverified

- **Severity/status:** Medium / `INFORMATION_GAP`.
- **Evidence:** Board `requirements-board.txt:1-8`; `board/py.sh:1-3`; service `board/indusoptic-ui.service:8-15`; supplied inventory says system Python 3.12.3 and the UI service is active.
- **Observed gap:** Launcher calls `python3`, but actual service filesystem, `PYTHONPATH`, interpreter target, installed package versions, RKNN Lite, `librknnrt.so` and driver pairing have not been inspected. Owner's runtime inventory is not a package/runtime dump.
- **Consequence:** Startup and NPU/media compatibility remain unknown.
- **Recommended resolution/qualification:** Obtain exact installation procedure and runtime inventory for the deployed application revision; test only in a later hardware stage.
- **Hardware:** Yes for target NPU compatibility.

## F-005 — Dependency manifests omit direct imports or rely on external environment content

- **Severity/status:** Medium / `CONFIRMED_STATIC`.
- **Evidence:** `training/tools/build_dataset.py:11`, `training/tools/autolabel.py:10-14` and `training/tray_test/strip.py:2` import PIL/Pillow; no requirements file directly declares Pillow. `requirements-training.txt:2-6` delegates Torch/torchvision and YOLOX checkout/weights; RF-DETR is comments-only optional content in `requirements-pc.txt:5-7`.
- **Consequence:** Requirements-file-only environments are not complete for all documented offline tools.
- **Recommended resolution/qualification:** Keep PC runtime, training, conversion and board manifests isolated; produce complete locks/SBOM for whichever offline workflows remain supported.
- **Hardware:** No.

## F-006 — README performance, accuracy and RS232 claims lack current target evidence

- **Severity/status:** Medium / `INFORMATION_GAP`.
- **Evidence:** README `:25-26,44-55,124-133`; supplied board inventory; no raw benchmark/accuracy results or electrical capture in repository.
- **Consequence:** Published 61 fps, model latency, accuracy and actuator statements cannot be accepted as current qualification results.
- **Recommended resolution/qualification:** Obtain source evidence and later repeat controlled measurements against the model/video hashes.
- **Hardware:** Yes for performance, camera and serial behavior.

## F-007 — PC execution path lacks its inference model

- **Severity/status:** Low / `CONFIRMED_STATIC`.
- **Evidence:** `count_packets.py:26-30,78-85`; `packet_counter/detector.py:31-45,82-100`; no PC OpenVINO XML/metadata or PyTorch checkpoint is tracked. The Python 3.12 PC environment is reported initialized, but runtime packages alone cannot instantiate the missing model.
- **Consequence:** The PC application cannot run an approved model for local functional comparison from this integrated checkout.
- **Recommended resolution/qualification:** Obtain compatible PC model from matching checkpoint and verify its output/preprocessing contract before PC functional qualification.
- **Hardware:** No for PC model qualification.

## F-008 — RS232 electrical behavior is not qualified on production wiring

- **Severity/status:** Medium / `HARDWARE_VALIDATION_REQUIRED`.
- **Evidence:** `packet_counter/rs232.py:37-58,66-88,109-161`; supplied PL2303 device inventory. Code configures DTR/RTS, but no electrical capture or output test is available.
- **Consequence:** Polarity, pulse-at-load timing, safe state and relay/buzzer behavior remain unknown.
- **Recommended resolution/qualification:** On approved isolated setup, measure idle/active states, durations, gap, DCD interaction, unplug/reconnect and shutdown on actual wiring.
- **Hardware:** Yes.

## F-009 — Field effect of RK score expression discrepancy

- **Disposition history:** High / `SUSPECTED_REQUIRES_VALIDATION`; closed when F-001 was rejected as a mathematical false positive.
- **Resolution:** No independent suspected defect remains under this ID.

## F-010 — RK benchmark mishandles exported one/three-output and rectangular YOLOX formats

- **Severity/status:** Medium / `CONFIRMED_STATIC`.
- **Evidence:** `rknn_bench.py:36-40,105-121,134-163`; exporter `training/yolox/export_yolox.py:41-57,87-101,118-126`; converter `training/yolox/convert_rknn_yolox.py:61-79`.
- **Consequence:** The benchmark's non-nine-output path assumes a combined probability tensor and uses only `outs[0]`; the exporter creates raw-logit 1/3-output formats. The benchmark also parses a scalar/square resolution while the production artifact name is rectangular. Its metrics for these formats may fail or be invalid.
- **Scope:** Qualification utility only; production `rk_count.py` decoder is separate.
- **Recommended resolution/qualification:** Do not accept metrics from unsupported formats until validated against a controlled export. Any later change belongs in a separate application/utility change set.
- **Hardware:** Not needed to establish source mismatch.

## F-011 — Bag report treats a queued request as a sent pulse

- **Severity/status:** Medium / `CONFIRMED_STATIC`.
- **Evidence:** `rk_count.py:246-257` stores `out.send_result()` as the row's `pulse`, flushes the CSV and emits the `bag` event immediately. `packet_counter/rs232.py:130-147` shows `send_result()` enqueues a kind and returns that kind; actual `_send()` and success/error recording occur later in the worker (`:110-138`).
- **Observed behavior:** CSV `pulse` and UI bag signal report `ok`/`reject` intent before physical send outcome is known. A missing/disconnected port can still produce a row/UI indication that looks successful; later `pulse_errors` is aggregate only.
- **Consequence:** Operators may believe an indicator/buzzer was actuated when the output failed.
- **Recommended resolution:** Represent decision, queued state, sent acknowledgment and failed state separately; associate asynchronous completion/error with decision ID. Keep vision count independent.
- **Qualification:** Simulate/measure successful output, port absent, disconnect during pulse and reconnect; assert CSV/UI distinguish outcomes.
- **Hardware:** Needed to validate physical actuation, not the source-level acknowledgment mismatch.

## F-012 — Serial recovery is event-driven and does not recover or expire missed signals

- **Severity/status:** Medium / `REQUIRED_FUNCTIONAL_ENHANCEMENT`.
- **Evidence:** `packet_counter/rs232.py:53-59,110-138` opens at initialization, reopens only from `_send()` when a pulse is attempted, and uses an unbounded `queue.Queue`; a failed item increments errors and is discarded. `close()` queues a sentinel behind pending events (`:149-161`).
- **Observed behavior:** If no new bag result arrives after disconnect, the device is not periodically rediscovered. Failed output is not replayed. Queued events carry no decision ID/deadline, expiry or stale-event policy and can delay later pulses.
- **Consequence:** Output availability does not self-heal during quiet production; stale queued reject/OK signals can arrive late after recovery.
- **Recommended resolution:** Add explicit serial health/retry state, bounded pending semantics and configurable/owner-approved delivery policy. Do not assume replay, fallback or dropping policy without owner decision.
- **Qualification:** Inject unplug/quiet period/replug, burst errors, delayed reconnect and shutdown; prove vision continues and output health is visible.
- **Hardware:** Needed for electrical/device behavior; retry state can be unit-verified in a later approved implementation stage.

## F-013 — Application does not monitor DCD for the pre-packing trigger

- **Severity/status:** High / `REQUIRED_FUNCTIONAL_ENHANCEMENT`.
- **Evidence:** `packet_counter/rs232.py:27-29,93-107` maps pin 1 to DCD and exposes `inputs()`. `rk_count.py:221-286` constructs `PulseOutput` and calls `send_result()` but never polls `inputs()` or reads DCD. No trigger selection or trigger event path exists in `rk_count.py`/UI.
- **Consequence:** Owner-required pre-packing physical presence trigger cannot currently initiate/finalize a batch decision. The presence of an `inputs()` helper is not a production trigger implementation.
- **Recommended resolution:** Add a separately selected trigger interface with debounced/timestamped sensor events and explicit event-to-inspection-unit association. Avoid assuming one beam interruption equals one complete batch.
- **Qualification:** First agree sensor placement, electrical polarity, event semantics and batch association; then validate beam patterns against video on hardware.
- **Hardware:** Yes for sensor polarity/pattern/timing.

## F-014 — No per-installation profile or explicit pre/post inspection mode

- **Severity/status:** High / `REQUIRED_FUNCTIONAL_ENHANCEMENT`.
- **Evidence:** `rk_count.py:304-333` exposes source/model/confidence/expected count and low-level serial settings only; `CountConfig` in `packet_counter/counter.py:23-35` hardcodes grouping/evidence defaults; `ui/server.js:121-137` passes only expected count, source, real-time and pulse flag. No configuration file, profile, product, inspection-mode or trigger selection is present.
- **Observed behavior:** A single bag-count path is selected by entry point. There is no validated choice between the existing post-pack spatial bag logic and the required pre-pack mechanically separated batch/sensor flow. Model selection is CLI path only; there is no installation configuration validation.
- **Consequence:** Rapid repeatable deployment across products/modes cannot be achieved through configuration alone; installers must change CLI conventions or code, and invalid parameter combinations cannot be rejected centrally.
- **Recommended resolution:** Introduce a small validated installation profile (for example TOML parsed by Python 3.12 stdlib), one model/backend, camera, mode, expected quantity, trigger, output and mode-specific parameters. Keep algorithm selection explicit; no universal rule language or dynamic plugin loader.
- **Qualification:** Schema tests and approved profile matrix; reject unsupported mode/trigger/model combinations before runtime starts.
- **Hardware:** No for configuration; yes for supported combinations involving physical interfaces.

## F-015 — IoU-only tracker may split or merge unit identity

- **Severity/status:** High / `SUSPECTED_REQUIRES_VALIDATION`.
- **Evidence:** `packet_counter/counter.py:55-91` performs greedy IoU-only association at 0.3 without motion prediction, appearance or event gating; lost tracks expire after `max_lost=int(fps//2)` (`:117-120`). New unmatched groups always receive a new ID. Grouping is vertical-gap based (`:38-52,143-156`).
- **Observed risk:** A detection gap longer than the lost window followed by reappearance can create a second track/decision for one physical unit. Closely spaced or overlapping bounding boxes can be greedily mismatched or grouped together. Multiple groups are supported when association remains stable; code does not establish identity correctness under product motion, reversal, stalls or occlusion.
- **Consequence:** Duplicate, merged or misattributed final counts violate exactly-one classification per inspection unit.
- **Recommended resolution:** Use labeled pre/post footage to measure identity continuity and boundary cases first. Add only evidence-supported association/zone logic; retain the current algorithm where it passes approved conditions.
- **Qualification:** Unit-level identity labels and expected final result per batch/bag across entry, full view, exit, temporary stop, dropped frames, near-boundary gaps and allowed overlap.
- **Hardware:** Reference footage is required; actual speed/camera geometry benefits from target validation.

## F-016 — Physical input-to-output latency target is not instrumented

- **Severity/status:** Medium / `INFORMATION_GAP`.
- **Evidence:** `rk_count.py:120` timestamps a frame after read/preprocessing; `:246-250` records `latency_ms` through enqueueing a pulse. `packet_counter/rs232.py:130-147` performs the physical operation asynchronously. `BagCounter.finished()` waits `exit_frames=3` (`counter.py:34,122-140`).
- **Observed behavior:** The current metric excludes sensor detection, evidence age, output queue wait and electrical assertion. In live video, three subsequent frame indices are required after the last full observation before the existing finalization path can emit; this is not a 50 ms measurement.
- **Consequence:** The owner target (<50 ms) cannot be confirmed or rejected from current logs; README model latency is not end-to-end trigger latency.
- **Recommended resolution:** Confirm measurement boundary, then instrument monotonic timestamps for acquisition, inference, postprocess, evidence age, trigger edge, decision, queued output, output-thread start and electrical transition.
- **Qualification:** Hardware-in-loop capture with synchronized input edge and output line; report percentile and worst-case latency under simultaneous units/queue load.
- **Hardware:** Yes for the physical boundary.

## F-017 — Child-process failure can leave runtime blocked without supervision

- **Severity/status:** High / `CONFIRMED_STATIC`.
- **Evidence:** `rk_count.py:347-380` starts reader/post children and blocks on `q_in.get()` / `q_out.put()` without checking child liveness. The post queue is bounded at four items (`:347`); reader failures are only reported for selected open/decode exceptions (`:95-123,135-154`). `board/indusoptic-ui.service` supervises Node, not the Python counter child. `ui/server.js:166-174` records a child exit as error but does not restart a run.
- **Observed behavior:** Unexpected child termination before sentinel/summary can leave the parent blocked on a queue or blocked trying to enqueue to a dead post worker. UI/systemd may remain active while counting has stopped.
- **Consequence:** 24x7 operation can silently stop processing until operator intervention; abrupt termination also skips pending classification/output cleanup.
- **Recommended resolution:** Add bounded liveness/heartbeat checks, coordinated cancellation and cleanup, explicit run health state, and a policy for restart versus safe fault. Do not automatically resume decisions until unit/trigger/output state is reconciled.
- **Qualification:** Fault-inject reader, inference and postprocess exits/stalls; verify bounded time to unhealthy state and no duplicate decisions after restart.
- **Hardware:** No for process supervision; board load tests later.

## F-018 — Live UI keeps every bag row in memory for the run lifetime

- **Severity/status:** Medium / `SUSPECTED_REQUIRES_VALIDATION`.
- **Evidence:** `ui/server.js:30,48-54,154-156` stores and returns an ever-growing `run.bags` array; it is reset at new run (`:133-137`) but not bounded during a live run. Logs are bounded separately (`:41-45`).
- **Observed risk:** A continuous run at 20 bags/min adds 28,800 bag objects per day. On a 3.8 GiB target, memory growth and full-state response size over prolonged runs need measurement. CSV writes also accumulate on disk, with no retention policy in the app.
- **Consequence:** Long-lived UI/counter process may consume increasing memory and storage, affecting 24x7 stability.
- **Recommended resolution:** Keep bounded in-memory recent results and totals; keep any required full ledger in explicit storage/retention only if the owner approves it. Historical analytics are not required now.
- **Qualification:** Soak test for representative shifts/days with heap/RSS, response size and disk measurements.
- **Hardware:** Target soak needed for production resource sizing.

## F-019 — Pre-packing qualification data and unit ground truth are not integrated

- **Severity/status:** Medium / `INFORMATION_GAP`.
- **Evidence:** Current tracked media inventory contains one post-packing sample. `.gitignore` excludes training datasets/labels. No pre-packing video or expected per-batch labels/identities are tracked; no PC model is tracked (F-007).
- **Observed gap:** Source can be inspected, but grouping/tracking reuse for tray/bar-separated pre-pack batches, sensor-to-batch association, product variants and printed wrapper occlusion cannot be established without footage and unit-level truth.
- **Consequence:** Threshold/algorithm changes or a pre-pack profile cannot be safely qualified from source alone.
- **Recommended resolution:** Obtain owner-approved controlled clips and a ground-truth table with batch/bag ID, expected quantity, trigger events and edge/occlusion conditions; keep data access-controlled if footage is sensitive.
- **Qualification:** Build repeatable offline cases before hardware integration; keep accuracy acceptance threshold owner-defined.
- **Hardware:** No for initial offline data review; yes for physical sensor alignment and final qualification.

## Stage 3A test mapping (no finding disposition changes)

The proposed software-only baseline includes explicit defect reproducers for F-011 (queued intent reported before send result) and F-017 (worker termination can block the pipeline). Tests of F-015 (track split/merge) and F-018 (live UI retention) are characterization/risk probes; they do not promote either suspected item to a confirmed defect without controlled results. F-013/F-014 are future required functionality and are not treated as regressions in current code. All 16 active findings and historical dispositions above remain unchanged.
