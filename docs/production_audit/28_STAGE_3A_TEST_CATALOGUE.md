# Stage 3A software test catalogue

Proposed catalogue: **36 cases**: 27 current-behavior characterization cases, 3 expected confirmed-defect reproducers, 4 exploratory risk probes and 2 future-contract cases. No case was implemented or executed. Tests marked **B** characterize current implemented behavior; **R** are defect reproducers; **P** are probes; **F** cover future required behavior and are not regressions against current code. All tests are hardware-independent. `Model=No` throughout; no detector or model inference is involved.

Common harness: Python `unittest` under `tests/unit/`; deterministic NumPy arrays, fake clocks, fake serial ports, queues/processes with strict timeouts. For module-wide preconditions, Python 3.12.13 and existing NumPy 2.5.5/OpenCV 5.1.0.95 `.venv`; no inference model. Proposed fixture locations are under `tests/fixtures/` and contain source-generated synthetic data only. Serial fake belongs in `tests/fakes/fake_serial.py`. The UI case is in `ui/server.test.js` with Node built-in test runner after safe module seam.

## Counting and tracking — 14 cases

| ID / class | Requirement or finding; component | Preconditions and fixture | Expected result | Instrumentation | HW / model | Proposed location |
|---|---|---|---|---|---|---|
| C-001 B | Grouping; `group_into_bags` | Synthetic boxes sorted in shuffled input order; gap below/equal/above threshold | Stable vertical grouping; split only at `gap > threshold` | Group indices and bounds | No / No | `tests/unit/test_counter.py` |
| C-002 B | Packet association; grouping | Distinct packet boxes with overlapping vertical extents and separated rows | Each input detection appears once in expected group | Detection indices/group sizes | No / No | Same |
| C-003 B | Multiple units; `BagCounter.update` | Two separated box groups in one frame, meeting `min_packets` | Two groups/tracks returned in the same frame | Frame, group box, track ID | No / No | Same |
| C-004 B | Track creation/match; `BagTracker` | Same and translated boxes with IoU >= threshold across frames | Stable track ID; new unmatched box receives new ID | ID and IoU matrix | No / No | Same |
| C-005 B | Track expiry; tracker | Omit a track for `max_lost` then one more update | Retained at boundary and expired after threshold; reappearance gets a new ID | Lost counter, active IDs | No / No | Same |
| C-006 probe | F-015 split; tracker/counter | One synthetic unit, miss longer than expiry, then same unit reappears | Characterize whether two IDs/results occur; do not classify as defect absent approved identity criterion | IDs, results, frame sequence | No / No | Same |
| C-007 probe | F-015 merge/misassociation; tracker | Two moving boxes whose candidate IoUs cross/tie in deterministic sequence | Record greedy association and identity swaps; compare to fixture's physical IDs | IoU candidates, assigned IDs | No / No | Same |
| C-008 B | Correct count voting; `verdict` | Stable expected count repeated `min_frames` | `OK` with expected count and full agreement | Vote histogram, verdict tuple | No / No | Same |
| C-009 B | Incorrect count voting; verdict | Stable short and over counts | `SHORT` and `OVER` respectively | Vote histogram, verdict tuple | No / No | Same |
| C-010 B | Uncertainty; verdict | Too few votes, tie/low agreement, flicker boundary | `CHECK` where configured evidence rules require uncertainty; check exact thresholds | Vote count/share and verdict | No / No | Same |
| C-011 B | Exactly-once; `BagCounter.finished` | One qualifying track remains finished across repeated `finished()` calls | One result per track ID; repeated call yields no duplicate | Finalized IDs/result count | No / No | Same |
| C-012 B | Temporary stop; update/finalize | Repeat same fully visible box on successive frames, then resume motion/disappear | No premature finalization while evidence refreshes; final result follows configured exit condition | Last-full frame, finalization frame | No / No | Same |
| C-013 B | Partial visibility; counter | Unit intersects configured top/bottom edge or never reaches full region | Partial frames do not vote; insufficient evidence becomes uncertain on the existing finalization path | `full` flag, vote frames, verdict | No / No | Same |
| C-014 probe | Missing/duplicate detections; counter | Synthetic sequence omits a packet box on some frames and duplicates one on others | Characterize vote sensitivity and resulting verdict/count; no inference that detector has this defect | Per-frame counts, vote histogram | No / No | Same |

## Serial interface — 8 cases

| ID / class | Requirement or finding; component | Preconditions and fixture | Expected result | Instrumentation | HW / model | Proposed location |
|---|---|---|---|---|---|---|
| S-001 B | DTR/RTS output intent; `PulseOutput` | Fake `serial.Serial`, known pins/idle state, send OK/reject | Correct DTR/RTS active then idle calls and pin mapping | Ordered attribute writes, return/log | No / No | `tests/unit/test_rs232.py` |
| S-002 B | Pulse scheduling | Fake monotonic clock/sleep and two sequential pulses | Active duration and inter-pulse gap match configured software values | Timestamped fake writes/sleeps | No / No | Same |
| S-003 B | Concurrent requests | Two producer threads synchronized by barriers enqueue known requests | Worker serializes each accepted pulse without concurrent line writes | Queue order, lock/write trace | No / No | Same |
| S-004 B | Serial exception handling | Fake port raises `SerialException` during open and during line write | Error count/state updated, exception contained as implemented, worker remains bounded | Error count, last error, worker liveness | No / No | Same |
| S-005 B | Disconnect/reconnect; F-012 | First send raises/disconnects; fake device becomes available before later request | Characterize baseline error/drop and recovery on a subsequent request; F-012 is an enhancement, not a confirmed defect | Open attempts, sends, errors, queue | No / No | Same |
| S-006 B | Quiet-period rediscovery; F-012 | Port missing at init, then appears with no new pulse | Characterize no autonomous retry on baseline; no electrical/hardware claim | Port discovery call count over bounded fake time | No / No | Same |
| S-007 B | Shutdown/cleanup | Queue known pulses then `close`; fake port records calls | Sentinel/worker termination and idle/close actions follow implementation; no live worker remains | Thread join, queue, idle writes, close count | No / No | Same |
| S-008 R | Output acknowledgment; F-011 | Enqueue succeeds, fake worker later fails line operation | `send_result` returns intent before actual result; distinguish decision, enqueue and operation outcome | Return value vs fake write/error timeline | No / No | Same |

Mocks cannot establish USB reconnect timing, DTR/RTS voltage/polarity at load, pulse width at the physical connector, DCD behavior or relay/buzzer operation.

## Pipeline lifecycle — 8 cases

| ID / class | Requirement or finding; component | Preconditions and fixture | Expected result | Instrumentation | HW / model | Proposed location |
|---|---|---|---|---|---|---|
| P-001 B | Worker startup; `rk_count` orchestration | Fake source, detector, reader/post workers; minimal frame then sentinel | Roles start in documented order and shut down; no NPU/model construction | PIDs/events, startup order, exit codes | No / No | `tests/unit/test_pipeline_lifecycle.py` |
| P-002 R | Reader exit; F-017 | Fake reader exits before queue sentinel; run orchestration in isolated child with deadline | Baseline parent wait/hang is reproduced and harness force-cleans its child; regression should report unhealthy boundedly | Liveness, timeout, child exit, cleanup | No / No | Same |
| P-003 R | Post worker exit; F-017 | Fake post worker exits while parent attempts bounded `q_out` progression | Baseline can block on queue/no supervision; bounded test confirms and cleans up | Queue state, parent/worker liveness, elapsed bound | No / No | Same |
| P-004 B | Queue bounds/backpressure | Fill `q_out(maxsize=4)` and consume six-slot free pool under controlled consumer | `q_out` capacity is four; frame-slot inventory constrains in-flight frames; no unbounded slot leak | Queue sizes, slot IDs, timeout | No / No | Same |
| P-005 B | Shared-memory ownership | Allocate temporary shared block; fake reader writes slot, consumer reads/releases | Each slot has one owner at a time; release returns slot exactly once; cleanup unlinks block | Slot transition ledger, shared-memory existence | No / No | Same |
| P-006 F | Failure propagation/health | Inject reader, inference and postprocess exceptions at each boundary | Future supervisor contract surfaces unhealthy state, cancels peers and avoids false successful completion | Fault ID, status transitions, exit codes | No / No | Same |
| P-007 B | Shutdown and cleanup | Stop at idle, active frame, pending result and worker error with fake dependencies | Children join/terminate by deadline; shared memory/queues/threads cleaned; outstanding decision state explicit | Exit order, resource handles, deadline | No / No | Same |
| P-008 probe | UI retention; F-018 | Feed deterministic bag events into isolated UI state with approved retention expectation | Record state growth/response size; do not call a product defect until retention policy/impact is agreed | Count, heap/RSS or state size | No / No | `ui/server.test.js` or Python adapter harness |

## CLI/configuration and UI mapping — 6 cases

| ID / class | Requirement; component | Preconditions and fixture | Expected result | Instrumentation | HW / model | Proposed location |
|---|---|---|---|---|---|---|
| A-001 B | CLI defaults; `rk_count.py` | Invoke parser/help only or call an extracted parser factory; no `main` inference path | Defaults match documented source/model/expected/decoder and serial settings | Parsed namespace and argv | No / No | `tests/unit/test_cli_contract.py` |
| A-002 B | Expected count | Parse explicit supported values such as 24/30 and boundary-invalid values | Accepted/rejected behavior is recorded against approved input contract; no runtime starts | Parsed value/error | No / No | Same |
| A-003 B | Source and model path | Parse local video, camera index/URL and model override | Values reach intended source/model options without opening them | Parsed namespace | No / No | Same |
| A-004 B | Camera/source parameters | Exercise decoder, realtime, crop/input size-related CLI and serial options | Argument mapping/defaults are exact; invalid syntax fails before acquisition | Namespace/errors | No / No | Same |
| A-005 F | Invalid input validation | Missing path, unsupported source, malformed expected/confidence/settings | Approved config contract rejects invalid values before allocating shared memory or loading model | Validation exception/side-effect spies | No / No | Same; requires parser/validator seam if current code couples startup |
| U-001 B | UI-to-runner mapping | Node built-in test with `startRun` spawn fake and temporary directory/config; requires import-safe seam | Current selected source/expected/realtime/pulse options map to `py.sh rk_count.py` args as implemented | Captured spawn argv/state | No / No | `ui/server.test.js`; Node host needed |

## Future-functionality cases are deliberately excluded

No Stage 3A case asserts pre-packing DCD operation, MQTT publishing, installation profile selection, serial retry policy, or future mode/trigger combinations. Those are required enhancements and belong after their interface and owner policy are approved. Stage 3A only characterizes current supported behavior and reproduces identified software defects.
