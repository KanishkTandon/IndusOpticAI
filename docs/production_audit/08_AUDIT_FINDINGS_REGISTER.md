# Cumulative audit findings register

This register preserves Stage 1 IDs and disposition history. Stage 2 findings were initially inspected at source commit `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; Stage 3A reviewed `037d0e6d0fe88b3e7542e961031722e54f61276b`; round 2 reviewed integrated HEAD `6f5e1ae77060d5751003431581180a2eed2f122c` (developer `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`) on `production-baseline-testing`. “Severity” is preliminary impact, not a production risk acceptance.

## Disposition summary

| State | IDs | Count |
|---|---|---:|
| Active | F-003–F-008, F-010–F-017, F-019–F-023 | 19 |
| Closed/resolved | F-002, F-018 | 2 |
| Rejected false positive | F-001 | 1 |
| Closed | F-009 | 1 |

Active severity: 7 High (F-003, F-013, F-014, F-015, F-017, F-021, F-022), 11 Medium (F-004–F-006, F-008, F-010–F-012, F-016, F-019, F-020, F-023), and 1 Low (F-007).

## Round 2 primary work-item ownership

Document 41 is the authoritative developer implementation plan; this mapping preserves finding IDs and historical dispositions. F-023 has primary implementation ownership in W-02 and shutdown integration verification in W-03. F-015 is assigned to W-08 for evidence-based qualification only; no tracker rewrite is required absent supporting evidence and separate approval.

| Active finding | Primary work item | Scope / ownership note |
|---|---|---|
| F-003 | W-08 | Model provenance and tensor-contract evidence. |
| F-004 | W-08 | Deployed interpreter and runtime inventory. |
| F-005 | W-08 | Reproducibility for the workflows retained as supported. |
| F-006 | W-08 | Validate published performance/accuracy claims against controlled evidence. |
| F-007 | W-08 | Matching PC inference model and offline qualification. |
| F-008 | W-08 | Electrical qualification evidence. |
| F-010 | W-08 | Benchmark remains in supported qualification scope: correct and validate it; if retired, mark deferred and prohibit use of unsupported metrics. |
| F-011 | W-01 | Decision/output correlation and truthful status reporting. |
| F-012 | W-02 | Bounded queue, expiry, recovery and safe retry semantics. |
| F-013 | W-07 | DCD trigger support and event association. |
| F-014 | W-07 | Validated installation profile and pre/post mode. |
| F-015 | W-08 | Gather labeled identity evidence; no tracker rewrite without evidence and approval. |
| F-016 | W-08 | Measurement instrumentation and latency qualification. |
| F-017 | W-03 | Structured supervision, peer joins and cleanup. |
| F-019 | W-08 | Pre/post media and physical-unit ground truth. |
| F-020 | W-06 | D05 operational log/CSV retention. |
| F-021 | W-05 | New-session restart boundary and in-flight unit policy. |
| F-022 | W-04 | Insufficient-evidence classification. |
| F-023 | W-02 primary; W-03 integration verification | Bounded serial shutdown plus lifecycle integration acceptance. |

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
| F-011 | Bag CSV/UI report a requested pulse as though it were sent | Output reporting | Medium | `CONFIRMED_STATIC`; independently reproduced |
| F-012 | Serial recovery/retry delivery semantics and stale-pulse policy | Serial reliability | Medium | `REQUIRED_FUNCTIONAL_ENHANCEMENT`; partial reconnect correction verified |
| F-013 | Application does not monitor DCD for the pre-packing presence trigger | Trigger functionality | High | `REQUIRED_FUNCTIONAL_ENHANCEMENT` |
| F-014 | No validated per-installation application profile or pre/post mode configuration | Configuration / application separation | High | `REQUIRED_FUNCTIONAL_ENHANCEMENT` |
| F-015 | IoU-only tracking can split or merge inspection-unit identity under motion/occlusion | Counting correctness | High | `SUSPECTED_REQUIRES_VALIDATION` |
| F-016 | The <50 ms physical input-to-output target is not measured; current latency ends at queueing | Latency qualification | Medium | `INFORMATION_GAP` |
| F-017 | Runtime child-process failure can leave the pipeline blocked without supervision/restart | 24x7 reliability | High | `CORRECTION_PARTIALLY_VERIFIED`; active residual |
| F-018 | UI retains every bag row in memory for the lifetime of a live run | Long-run resource use | Medium | `CLOSED_CORRECTION_VERIFIED_SOURCE` |
| F-019 | Pre-packing footage and labeled unit-level ground truth are not in the integrated repository | Qualification data | Medium | `INFORMATION_GAP` |
| F-020 | Run CSV/log and upload storage has no retention or disk budget policy | Long-run storage | Medium | `REQUIRED_FUNCTIONAL_ENHANCEMENT` (D05) |
| F-021 | Service restart resumes stream without preserving unit identity or pending decision state | Restart / exactly-once classification | High | `SUSPECTED_REQUIRES_VALIDATION` |
| F-022 | Plausible unit with insufficient full-frame evidence is ignored instead of classified CHECK | Counting correctness | High | `CONFIRMED_STATIC`; independently reproduced |
| F-023 | Serial shutdown drains unbounded pending retry work without a bound | 24x7 reliability / output lifecycle | Medium | `CONFIRMED_STATIC` |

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
- **Round 2 ownership:** W-08 separates reproducibility work for supported workflows from model/target evidence; developer records which workflows remain supported.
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
- **Round 2 disposition:** Treat `rknn_bench.py` as a supported qualification utility for W-08 unless the developer explicitly retires it. While supported, correct and validate one/three-output raw YOLOX and rectangular-input behavior. If retired, mark it deferred and prohibit use of unsupported metrics; production decoder behavior is not implicated.
- **Hardware:** Not needed to establish source mismatch.

## F-011 — Bag report treats a queued request as a sent pulse

- **Severity/status:** Medium / `CONFIRMED_STATIC`.
- **Evidence:** `rk_count.py:246-257` stores `out.send_result()` as the row's `pulse`, flushes the CSV and emits the `bag` event immediately. `packet_counter/rs232.py:130-147` shows `send_result()` enqueues a kind and returns that kind; actual `_send()` and success/error recording occur later in the worker (`:110-138`).
- **Observed behavior:** CSV `pulse` and UI bag signal report `ok`/`reject` intent before physical send outcome is known. A missing/disconnected port can still produce a row/UI indication that looks successful; later `pulse_errors` is aggregate only.
- **Consequence:** Operators may believe an indicator/buzzer was actuated when the output failed.
- **Recommended resolution:** Represent decision, queued state, sent acknowledgment and failed state separately; associate asynchronous completion/error with decision ID. Keep vision count independent.
- **Qualification:** Simulate/measure successful output, port absent, disconnect during pulse and reconnect; assert CSV/UI distinguish outcomes.
- **Hardware:** Needed to validate physical actuation, not the source-level acknowledgment mismatch.

- **Integrated checkpoint verification:** `PulseOutput.send_result()` still queues the selected pulse and returns its kind before the worker reports success/failure (`packet_counter/rs232.py:195-202`). Postprocessing records/emits the result immediately (`rk_count.py:246-257`). Independent fake-serial failure-after-enqueue test reproduces F-011; no hardware is needed for the software acknowledgment defect.

## F-012 — Serial recovery is event-driven and does not recover or expire missed signals

- **Severity/status:** Medium / `REQUIRED_FUNCTIONAL_ENHANCEMENT`.
- **Evidence:** `packet_counter/rs232.py:53-59,110-138` opens at initialization, reopens only from `_send()` when a pulse is attempted, and uses an unbounded `queue.Queue`; a failed item increments errors and is discarded. `close()` queues a sentinel behind pending events (`:149-161`).
- **Observed behavior:** If no new bag result arrives after disconnect, the device is not periodically rediscovered. Failed output is not replayed. Queued events carry no decision ID/deadline, expiry or stale-event policy and can delay later pulses.
- **Consequence:** Output availability does not self-heal during quiet production; stale queued reject/OK signals can arrive late after recovery.
- **Recommended resolution:** Add explicit serial health/retry state, bounded pending semantics and configurable/owner-approved delivery policy. Do not assume replay, fallback or dropping policy without owner decision.
- **Qualification:** Inject unplug/quiet period/replug, burst errors, delayed reconnect and shutdown; prove vision continues and output health is visible.
- **Hardware:** Needed for electrical/device behavior; retry state can be unit-verified in a later approved implementation stage.

- **Integrated checkpoint update (`037d0e6`):** Background watcher polls for a missing/changed adapter and reopens it (`packet_counter/rs232.py:117-128`). Worker retries the current pulse until `retry_s` (default 3 s), then counts it as lost (`:172-193`). Existing and independent simulated tests verify quiet-period reopen, resend, expiry and queue ordering.
- **Current disposition:** Partially corrected; remains active pending policy and further behavior. Queue is unbounded and FIFO items retain their original enqueue time, but expiry is checked only after each item begins failing; an item delayed behind another can be attempted after its nominal retry window. An operation completion still lacks decision correlation (F-011). Owner must approve stale event handling for indicators and any future actuator.
- **Evidence:** `34_DEFECT_FIX_VERIFICATION_REPORT.md` and qualification output logs in `tests/qualification/evidence/`.
- **Round 2 verification at `6f5e1ae`:** Simulated recovery without a new inspection event and retransmission of a definitely-not-started request were observed. The current queue remains unlimited (`queue.Queue()`), expiry is checked only after an initial failed send, and a delayed queued request can therefore be attempted stale. A setter exception after a possible line transition is reported `not sent`, so retry may duplicate a partial actuation. D02 rejects those semantics. Retry/recovery correction is partial; W-02 must supply the approved bounded, deadline-aware contract.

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
- **Round 2 ownership:** W-08 owns labeled, evidence-based identity qualification only. Do not rewrite the tracker unless qualification evidence demonstrates a defect and a separate implementation change is approved.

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

- **Integrated checkpoint update (`037d0e6`):** Timed `qget`/`qput` and child liveness detection were exercised by independent isolated subprocess tests against actual `rk_count.main()`. Reader exit 17 and post exit 23 produced reported exit code 5 in under one second; SIGTERM completed in 0.047 s; shared memory was unlinked. The prior child-death hang is corrected for these paths.
- **Current disposition:** `CORRECTION_PARTIALLY_VERIFIED`; keep active. Injected parent inference failure propagated as an unhandled exception rather than structured error, and a peer daemon child remained alive until helper interpreter shutdown. Explicit peer shutdown/join across all failures is not established.
- **Evidence:** `34_DEFECT_FIX_VERIFICATION_REPORT.md`, `tests/qualification/results/pipeline_lifecycle.json`.

## F-018 — Live UI keeps every bag row in memory for the run lifetime (historical defect; closed)

- **Disposition history:** Medium / `SUSPECTED_REQUIRES_VALIDATION` at the earlier Stage 2 source; `CLOSED_CORRECTION_VERIFIED_SOURCE` at Stage 3A for the specific in-memory history bound. Long-run RSS and storage remain unqualified and storage retention is tracked separately in F-020.
- **Evidence:** `ui/server.js:30,48-54,154-156` stores and returns an ever-growing `run.bags` array; it is reset at new run (`:133-137`) but not bounded during a live run. Logs are bounded separately (`:41-45`).
- **Observed risk:** A continuous run at 20 bags/min adds 28,800 bag objects per day. On a 3.8 GiB target, memory growth and full-state response size over prolonged runs need measurement. CSV writes also accumulate on disk, with no retention policy in the app.
- **Consequence:** Long-lived UI/counter process may consume increasing memory and storage, affecting 24x7 stability.
- **Recommended resolution:** Keep bounded in-memory recent results and totals; keep any required full ledger in explicit storage/retention only if the owner approves it. Historical analytics are not required now.
- **Qualification:** Soak test for representative shifts/days with heap/RSS, response size and disk measurements.
- **Hardware:** Target soak needed for production resource sizing.

- **Integrated checkpoint update:** `ui/server.js:41,286-289` retains at most 200 bag rows. Dynamic UI testing was deferred because module initialization creates directories, timers and binds a server. The specific unbounded in-memory result-list defect is `CLOSED_CORRECTION_VERIFIED_SOURCE`; long-run RSS and disk retention are not validated. CSV/log storage is separately recorded as F-020.
- **Evidence:** `31_INTEGRATED_SOURCE_CHANGE_AND_FINDING_IMPACT_REPORT.md`.

## F-019 — Pre-packing qualification data and unit ground truth are not integrated

- **Severity/status:** Medium / `INFORMATION_GAP`.
- **Evidence:** Current tracked media inventory contains one post-packing sample. `.gitignore` excludes training datasets/labels. No pre-packing video or expected per-batch labels/identities are tracked; no PC model is tracked (F-007).
- **Observed gap:** Source can be inspected, but grouping/tracking reuse for tray/bar-separated pre-pack batches, sensor-to-batch association, product variants and printed wrapper occlusion cannot be established without footage and unit-level truth.
- **Consequence:** Threshold/algorithm changes or a pre-pack profile cannot be safely qualified from source alone.
- **Recommended resolution:** Obtain owner-approved controlled clips and a ground-truth table with batch/bag ID, expected quantity, trigger events and edge/occlusion conditions; keep data access-controlled if footage is sensitive.
- **Qualification:** Build repeatable offline cases before hardware integration; keep accuracy acceptance threshold owner-defined.
- **Hardware:** No for initial offline data review; yes for physical sensor alignment and final qualification.

## F-020 — Run CSV/log and upload storage has no retention or disk budget policy

- **Severity/status:** Medium / `REQUIRED_FUNCTIONAL_ENHANCEMENT` (D05; owner policy now supplied).
- **Evidence:** `ui/server.js:21,75-90,227-236` writes run-scoped CSV and log files under `results`; run logs append and minute health lines are recorded. Uploads persist under `uploads`. No rotation/deletion or maximum aggregate disk budget is evident. In-memory UI log and bag history are bounded, but persisted output is not.
- **Observed gap:** Approved logs/CSV policy is not implemented: seven-day retention, combined 500 MB budget, startup and periodic cleanup, active-file exclusion, and no deletion of reference videos/models. Upload retention remains separately undefined. Disk-full/cleanup health is not reported.
- **Consequence:** 24x7 operation can consume finite board storage over time; exact growth depends on throughput and logging.
- **Required follow-up:** Implement D05 exactly; keep upload retention out of scope pending separate policy. Test cleanup and concurrent active files in temporary directories, then soak on target.
- **Hardware:** Target soak/storage sizing required; policy and source review do not.

## F-021 — Service restart resumes stream without preserving unit identity or pending decision state

- **Severity/status:** High / `SUSPECTED_REQUIRES_VALIDATION`.
- **Evidence:** `ui/server.js:117-131,220-236,250-267,535-540`. `last_run.json` stores options/active state; a service restart starts a new run with a new timestamped CSV and `lastBagId: 0`. Only in-process reconnect uses append and a continuing bag ID. Tracker/evidence/pending output state is not persisted.
- **Observed risk:** A physical bag/batch spanning a service restart may be reconsidered as a new unit or omitted, potentially violating exactly-one classification. No controlled restart-with-unit fixture was supplied or executed.
- **Required follow-up:** Owner defines restart and in-flight unit policy. Qualify with labeled stream clips and injected service restart before changing persistence or counter logic.
- **Hardware:** Offline replay can start the investigation; real stream/reboot qualification requires target.

## F-022 — Plausible unit with insufficient full-frame evidence is ignored instead of classified CHECK

- **Severity/status:** High / `CONFIRMED_STATIC`; independently reproduced against integrated HEAD `6f5e1ae77060d5751003431581180a2eed2f122c`.
- **Evidence:** `packet_counter/counter.py:301-305` ignores a vanished, previously-full track when `len(counts) < min_frames`; the later insufficient-evidence CHECK path at `:315-323` excludes tracks already represented in `counts`.
- **Observed behavior:** A deterministic synthetic physical unit with 30 packet detections in one full frame, followed by track expiry, produces no final decision and an ignored-fragment record.
- **Consequence:** A plausible inspection unit with inadequate count evidence can be silently omitted instead of generating the required uncertain/reject outcome.
- **Required follow-up:** Distinguish a plausible unit from a non-unit fragment/noise, then finalize an insufficient-evidence unit exactly once as CHECK. Preserve supported noise filtering and do not classify every stray detection as a unit.
- **Qualification:** Keep the reproducer and a negative noise control; add partial visibility, missing/duplicate detection, multiple-unit and duplicate-finalization cases.
- **Hardware:** Not required to reproduce; production thresholds need labeled footage.

## F-023 — Serial shutdown drains unbounded pending retry work without a bound

- **Severity/status:** Medium / `CONFIRMED_STATIC`.
- **Evidence:** `packet_counter/rs232.py:72` uses `queue.Queue()` with no maximum; `close()` adds a sentinel behind existing work and joins the worker (`:220-225`). A pending pulse can retry until its configured deadline and gap (`:182-209`).
- **Observed behavior:** Shutdown latency scales with pending queue depth/retry work and has no declared upper bound; a queue-full condition cannot be reported because capacity is unlimited.
- **Consequence:** Long or indefinite shutdown and stale signaling are possible during serial failure, conflicting with bounded lifecycle and output handling.
- **Required follow-up:** Implement bounded admission, explicit expiry/cancellation, no transmission of expired requests, and a bounded shutdown policy consistent with D01-D03. Correlate cancellation/expiry with the inspection decision.
- **Qualification:** Simulate a full queue, repeated disconnect, pending pulse and shutdown under a controlled clock; assert bounded termination and no expired replay.
- **Hardware:** No to establish software behavior; physical output semantics remain hardware qualification.
- **Round 2 ownership:** W-02 is the primary implementation work item for bounded serial shutdown. W-03 verifies that serial shutdown/cancellation integrates with bounded process termination and cleanup.

## Stage 3A integrated test mapping

At integrated source checkpoint `6f5e1ae77060d5751003431581180a2eed2f122c` (developer `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`), the original 36 catalogue dispositions are preserved except P-007, now `BASELINE_LIMITATION` based on the actual-main shutdown probe. F-011 remains confirmed; F-012 is partially corrected but remains an enhancement; F-015 remains suspected; F-017 is partially corrected; F-020 is now required by D05; F-021 remains suspected; F-022 and F-023 are new confirmed findings. F-018 remains closed for the bounded UI memory defect only. F-001, F-002 and F-009 historical dispositions are unchanged.
