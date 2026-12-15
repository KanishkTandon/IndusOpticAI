# Stage 3A test results and coverage matrix

Source checkpoint: `037d0e6d0fe88b3e7542e961031722e54f61276b`. Original case IDs and intent are preserved from `28_STAGE_3A_TEST_CATALOGUE.md`. `PASS` describes the test assertion, not automatic production acceptance.

| ID | Result | Evidence / limitation |
|---|---|---|
| C-001 | PASS | Independent synthetic gap-boundary and grouping membership. |
| C-002 | PASS | Each synthetic detection assigned once to expected group. |
| C-003 | PASS | Two simultaneous groups returned in one frame. |
| C-004 | PASS | Prediction preserves track ID across controlled occlusion; developer recorded suite also passes. |
| C-005 | PASS | Loss boundary retained then expired; new ID on reappearance. |
| C-006 | PROBE_COMPLETED | Synthetic same-unit disappearance beyond expiry yielded a second tracker decision; no approved occlusion envelope, so F-015 stays suspected. |
| C-007 | PROBE_COMPLETED | Two separated boxes retain distinct tracker IDs when detection ordering is reversed. This does not exercise moving crossing/tie association; adversarial merge/crossing identity remains unqualified. |
| C-008 | PASS | Correct expected vote classification. |
| C-009 | PASS | Short and over classifications. |
| C-010 | PASS | Insufficient/disagreeing evidence yields uncertain/CHECK according to current thresholds. |
| C-011 | PASS | Repeated finish query does not repeat a finalized track result. Exactly once per physical unit is not established by tracker-ID uniqueness. |
| C-012 | PASS | Repeated detections during controlled stop do not mature exit finalization; resume sequence completes as expected. |
| C-013 | PASS | Partial-edge detections do not add full-visibility count evidence. |
| C-014 | PROBE_COMPLETED | Missing/duplicate synthetic detections characterize vote changes; no detector accuracy conclusion. |
| S-001 | PASS | Fake PySerial records requested DTR/RTS sequence; electrical behavior not tested. |
| S-002 | PASS | Controlled software pulse and gap timing. |
| S-003 | PASS | Concurrent requests are serialized by worker in tested ordering. |
| S-004 | PASS | Simulated open/write failures are caught and observable in aggregate counters. |
| S-005 | PASS | Simulated disconnect/reconnect resends pending pulse. |
| S-006 | PASS | Watcher reopens after simulated adapter return with no new pulse. |
| S-007 | PASS | Simulated shutdown completes and worker exits; hardware idle state remains unverified. |
| S-008 | DEFECT_REPRODUCED | `send_result()` returns queued intent before worker outcome; independent failure-after-enqueue probe confirms F-011. |
| P-001 | PASS | Actual orchestration runs fake reader/post workers for a frame and exits normally. |
| P-002 | PASS | Actual `main()` detects reader exit 17 and returns documented error exit 5 within bound. |
| P-003 | PASS | Actual `main()` detects post exit 23 and returns error exit 5 within bound. |
| P-004 | PASS | `q_out` bound of 4 and six-slot free pool observed in controlled actual-main run; dead consumer is bounded. |
| P-005 | PASS | Actual shared-memory path unlinks segment on tested normal and failure exits. |
| P-006 | BASELINE_LIMITATION | Parent inference exception propagates as unhandled RuntimeError; cleanup unlinks shared memory but peer worker lives until helper interpreter shutdown and no structured unhealthy event is emitted. |
| P-007 | BASELINE_LIMITATION | Round-2 actual-main probe: SIGTERM returns promptly and shared memory disappears after parent exit, but child workers remain alive immediately before parent/helper shutdown; F-017 requires explicit joins before return. |
| P-008 | PROBE_COMPLETED | Source confirms `KEEP_BAGS=200` and splice bound. Dynamic UI history probe deferred because module import has filesystem/server/timer side effects. F-018 closed only for memory list growth. |
| A-001 | PASS | Parser defaults match inspected CLI. |
| A-002 | PASS | Expected-count override parses; invalid typed value rejected before runtime startup. Business range validation remains absent. |
| A-003 | PASS | Source/model argument values reach parser namespace; no asset opened. |
| A-004 | PASS | Decoder, realtime and serial options parse/map; no acquisition started. |
| A-005 | DEFERRED_FUTURE | Broad validated configuration contract is not implemented; typed CLI rejection is only partial input protection and this is a required future enhancement, not an existing regression. |
| U-001 | BLOCKED | No safe import/export seam; loading `ui/server.js` creates directories/timers and binds service. Static argv construction was inspected but not treated as executable test evidence. |

## Automated result totals

| Result | Count |
|---|---:|
| PASS | 27 |
| DEFECT_REPRODUCED | 1 |
| PROBE_COMPLETED | 4 |
| BASELINE_LIMITATION | 2 |
| DEFERRED_FUTURE | 1 |
| BLOCKED | 1 |
| **Total catalogue cases** | **36** |

The controlled developer asset suite is nine physical bags and has no independent labeled ground-truth table. It cannot establish general classification accuracy. See `34_DEFECT_FIX_VERIFICATION_REPORT.md` and `35_STAGE_3B_ASSET_AND_REPLAY_QUALIFICATION_REPORT.md` for interpretation and limitations.

## Round 2 delta

Original case IDs and their history remain intact. P-007 is reclassified from PASS to BASELINE_LIMITATION based on the integrated source checkpoint `6f5e1ae77060d5751003431581180a2eed2f122c`; no other original catalogue status changed. Round-2 independent probes are additive and are recorded separately in `39_AUDIT_ROUND_2_QUALIFICATION_RESULTS.md`.
