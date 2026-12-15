# Audit round 2 — qualification results

## Execution identity

- Integrated source: 6f5e1ae77060d5751003431581180a2eed2f122c
- Developer source: 057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae
- Previous qualification: source 037d0e6d0fe88b3e7542e961031722e54f61276b, 17 developer cases, 26 independent cases, 36 catalogue dispositions.
- Environment: Linux x86_64, .venv/bin/python at /home/ketan/repos/IndusOpticAI/.venv/bin/python, Python 3.12.13, NumPy 2.5.5, OpenCV 5.1.0.95, OpenVINO 2026.5.1, PySerial 3.5; Node.js 22.22.2; FFmpeg 8.0.1. No install/upgrade occurred.
- Test safety: developer suites use recorded NPZ detection data or local fake serial; independent suite uses deterministic arrays, simulated devices and isolated subprocesses with fake reader/post/detector; no camera, physical serial, production service or external network is opened.

## Final test runs

All commands used bounded timeouts. Logs and wall times are retained in tests/qualification/evidence_round2/.

| Suite / exact command | Result | Wall time |
|---|---:|---:|
| timeout 180s .venv/bin/python tests/test_counter.py | Pass; 10 top-level scripted checks including dropped-frame, close-camera, moved-camera scales, direction glitch, unseen-unit and memory-loop coverage | 10.80 s |
| timeout 30s .venv/bin/python tests/test_lag.py | Pass; 4 checks | 0.35 s |
| timeout 60s .venv/bin/python tests/test_rs232.py | Pass; 6 checks, including partial pulse and retry-off behavior | 6.82 s |
| timeout 90s .venv/bin/python tests/qualification/test_independent.py | Pass; 27 unittest cases | 4.37 s |
| timeout 30s .venv/bin/python tests/qualification/test_round2.py | Pass; 4 characterization tests | 0.35 s |
| node --check ui/server.js | Pass; syntax only | <1 s |

The developer scripts now contain 20 top-level checks, compared with the 17 reported at the previous checkpoint. The independent suite contains 27 cases plus four new round-2 probes (31 total), compared with 26 before. Combined this is 51 reported scripted/unittest checks; these counts are runner cases, not assertion counts. The scripts do not expose assertion totals.

The first independent run against the new checkpoint had four harness failures: three serial fakes used the old boolean _send result and list comparison against the new deque, and the fake reader summary still had three rather than four fields. The test helper—not developer tests or production code—was updated to the integrated contracts. The final run passed. A first decoder-error harness attempt timed out because its fake post worker did not consume the decoder-error mode; the helper was corrected, then the actual production orchestration test passed with code 6. These harness corrections are documented in 38_AUDIT_ROUND_2_SOURCE_CHANGE_REVIEW.md.

## Priority independent evidence

- Counting: recorded test remains nine bags; moved-camera scenarios at 0.7, 0.85 and 1.3 scale and 20-frame direction glitch passed. A synthetic physical unit with 30 packet detections in one full frame then track loss for expiry produced no decision and one ignored-fragment record. F-022 reproduced; this is not general accuracy evidence.
- Serial: watcher/reopen, resend when definitely not switched on, cut-short no-retry and retry_s=0 all passed in simulated serial. The independent queue-wait probe confirms an expired queued pulse is still attempted after an earlier request blocks the worker. Queue is unbounded (maxsize=0). A cut pulse is counted in sent/log as well as cut; a setter exception after a simulated line change is classified not sent. F-011/F-012 remain open.
- Pipeline: actual rk_count.main() with controlled child substitutes returned reader/post exit 5 and decoder error exit 6 with JSON errors and SHM unlink. Decoder error test completed in 0.22 s. SIGTERM completed in about 0.04 s with SHM unlinked. In reader/post/parent inference failure and SIGTERM probes, peer PIDs were alive immediately before helper interpreter shutdown, although dead after parent exit. F-017 remains partially corrected.
- UI: syntax passes, but no runtime UI test was attempted; module import creates folders, timers and an all-interface listener. The 200-row cap is statically present. Output correlation and retention are not implemented.

Original catalogue IDs C-001…U-001 remain preserved in 28_STAGE_3A_TEST_CATALOGUE.md. The prior result matrix remains available; P-007 is reclassified from PASS to BASELINE_LIMITATION because testing confirms children are not joined before the parent returns. This reflects D03's explicit join contract.

## Assets and hardware boundary

No model/video assets changed between 037d0e6 and this integrated HEAD. The prior recorded detection fixture remains available; no matching PC model or pre-pack clip was added. No PC inference, RKNN execution, board access, physical serial test, performance benchmark or hardware decoder run occurred. Stage 3B/3C evidence remains outstanding as documented in reports 35/36 and the checklist.

No dependencies, developer-owned regression tests, source files or model assets were modified. Audit-owned tests and evidence were added under tests/qualification/ only.
