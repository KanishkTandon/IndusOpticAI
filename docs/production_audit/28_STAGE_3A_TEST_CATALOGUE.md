# Stage 3A software test catalogue

Original approved catalogue: **36 cases**. The descriptions below record its planning baseline. The catalogue was executed/reconciled against integrated source checkpoint `037d0e6d0fe88b3e7542e961031722e54f61276b`; disposition and coverage are in `33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md`. Tests marked **B** characterize current behavior; **R** are defect reproducers; **P** are probes; **F** cover future requirements, not baseline regressions. Cases use no physical hardware or detector/model inference.

## Integrated-source execution changes

- C-004/C-005/C-006 now use the motion-predicted tracker and time-based lost-track expiry (`lost_s`), not the older frame-only/no-prediction behavior described when the catalogue was drafted.
- C-007 is only partially exercised by reordered synthetic detections for separated units. A moving crossing/tie fixture was not established; no identity claim is made for that case.
- S-005/S-006 expectations were updated by the integrated background watcher/reconnect/retry behavior. Tests assert simulated recovery without a new inspection request; they do not claim electrical availability.
- P-002/P-003 no longer expect a blocking hang. The current implementation is expected to detect reader/post exits, report the child exit code and terminate with code 5 within the test deadline.
- P-006 records the current parent inference exception limitation (unstructured exception and peer cleanup on interpreter exit), not a future supervisor contract pass.
- P-008 confirms the source-level 200-row UI cap; dynamic state testing is blocked by module initialization side effects.
- A-002 covers typed parsing of expected quantity, not a validated product/range configuration contract. A-005 remains deferred future functionality.
- U-001 remains blocked because Node.js availability does not make importing the side-effectful server safe for an isolated test.

The test run and evidence copies are described in `32_STAGE_3A_BASELINE_EXECUTION_REPORT.md` and retained in `tests/qualification/evidence/`.

Common harness: Python `unittest` under `tests/unit/`; deterministic NumPy arrays, fake clocks, fake serial ports, queues/processes with strict timeouts. For module-wide preconditions, Python 3.12.13 and existing NumPy 2.5.5/OpenCV 5.1.0.95 `.venv`; no inference model. Proposed fixture locations are under `tests/fixtures/` and contain source-generated synthetic data only. Serial fake belongs in `tests/fakes/fake_serial.py`. The UI case is in `ui/server.test.js` with Node built-in test runner after safe module seam.

## Counting and tracking — 14 cases

| ID / class | Requirement or finding; component | Preconditions and fixture | Expected result | Instrumentation | HW / model | Proposed location |
|---|---|---|---|---|---|---|
| C-001 B | Grouping; `group_into_bags` | Synthetic boxes sorted in shuffled input order; gap below/equal/above threshold | Stable vertical grouping; split only at `gap > threshold` | Group indices and bounds | No / No | `tests/unit/test_counter.py` |
| C-002 B | Packet association; grouping | Distinct packet boxes with overlapping vertical extents and separated rows | Each input detection appears once in expected group | Detection indices/group sizes | No / No | Same |
| C-003 B | Multiple units; `BagCounter.update` | Two separated box groups in one frame, meeting `min_packets` | Two groups/tracks returned in the same frame | Frame, group box, track ID | No / No | Same |
| C-004 B | Track creation/match; `BagTracker` | Same and translated boxes across frames, including short occlusion | Characterize motion-predicted track stability and new unmatched ID | ID, frame index, predicted box | No / No | Independent suite and developer fixture suite |
| C-005 B | Track expiry; tracker | Omit track around configured `lost_s` interval | Retained before expiry and a new ID after expiry | Lost time, active IDs | No / No | Independent suite |
| C-006 probe | F-015 split; tracker/counter | One synthetic unit, miss longer than `lost_s`, then same unit reappears | Characterize multiple track decisions; do not classify as defect absent approved identity criterion | IDs, results, frame sequence | No / No | Independent suite |
| C-007 probe | F-015 merge/misassociation; tracker | Reordered detections for two separated units | Confirm tested ordering does not merge units; moving crossing/tie remains untested | Detection order, assigned IDs | No / No | Independent suite; controlled fixture still needed |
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
| S-005 B | Disconnect/reconnect; F-012 | Current queued send fails; fake device becomes available before configured expiry | Verify worker retry and eventual simulated send; identify lateness/expiry | Open attempts, sends, errors, queue | No / No | Developer and independent simulated serial suites |
| S-006 B | Quiet-period rediscovery; F-012 | Port missing at init, then appears with no new pulse | Verify background watcher reopens simulated port without a new pulse request | Port discovery count and fake state | No / No | Developer and independent simulated serial suites |
| S-007 B | Shutdown/cleanup | Queue known pulses then `close`; fake port records calls | Sentinel/worker termination and idle/close actions follow implementation; no live worker remains | Thread join, queue, idle writes, close count | No / No | Same |
| S-008 R | Output acknowledgment; F-011 | Enqueue succeeds, fake worker later fails line operation | `send_result` returns intent before actual result; distinguish decision, enqueue and operation outcome | Return value vs fake write/error timeline | No / No | Same |

Mocks cannot establish USB reconnect timing, DTR/RTS voltage/polarity at load, pulse width at the physical connector, DCD behavior or relay/buzzer operation.

## Pipeline lifecycle — 8 cases

| ID / class | Requirement or finding; component | Preconditions and fixture | Expected result | Instrumentation | HW / model | Proposed location |
|---|---|---|---|---|---|---|
| P-001 B | Worker startup; `rk_count` orchestration | Fake source, detector, reader/post workers; minimal frame then sentinel | Roles start in documented order and shut down; no NPU/model construction | PIDs/events, startup order, exit codes | No / No | `tests/unit/test_pipeline_lifecycle.py` |
| P-002 R | Reader exit; F-017 | Fake reader exits before queue sentinel; actual orchestration in isolated child with deadline | Current implementation reports reader exit and returns code 5 within bound; assert shared-memory cleanup | Liveness, timeout, child exit, cleanup | No / No | Independent isolated subprocess suite |
| P-003 R | Post worker exit; F-017 | Fake post worker exits while parent attempts bounded `q_out` progression | Current implementation reports post exit and returns code 5 within bound; assert shared-memory cleanup | Queue state, liveness, elapsed bound | No / No | Independent isolated subprocess suite |
| P-004 B | Queue bounds/backpressure | Fill `q_out(maxsize=4)` and consume six-slot free pool under controlled consumer | `q_out` capacity is four; frame-slot inventory constrains in-flight frames; no unbounded slot leak | Queue sizes, slot IDs, timeout | No / No | Same |
| P-005 B | Shared-memory ownership | Allocate temporary shared block; fake reader writes slot, consumer reads/releases | Each slot has one owner at a time; release returns slot exactly once; cleanup unlinks block | Slot transition ledger, shared-memory existence | No / No | Same |
| P-006 F | Failure propagation/health | Inject parent inference exception through actual orchestration | Characterize current unstructured exception, nonzero result and resource cleanup; structured health propagation remains required | Fault, exit status, worker liveness, shared memory | No / No | Independent isolated subprocess suite |
| P-007 B | Shutdown and cleanup | Stop at idle, active frame, pending result and worker error with fake dependencies | Children join/terminate by deadline; shared memory/queues/threads cleaned; outstanding decision state explicit | Exit order, resource handles, deadline | No / No | Same |
| P-008 probe | UI retention; F-018 | Inspect integrated 200-row cap; dynamic probe would need isolated UI state | Source cap confirmed; runtime state/heap/response-size behavior remains unmeasured | Retained row bound; no dynamic heap measure | No / No | Dynamic test blocked pending safe module seam |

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
