# Stage 3A baseline execution report

## Qualification boundary

Audited and tested integrated source checkpoint `037d0e6d0fe88b3e7542e961031722e54f61276b` on branch `production-baseline-testing`. This is a hardware-independent software baseline, not product acceptance. The approved `.venv` was used; no application end-to-end entrypoint, model inference, physical device, production service or network was accessed. Existing developer tests were not modified.

## Runtime preflight

| Component | Observed |
|---|---|
| Python | `.venv/bin/python`, `/home/ketan/repos/IndusOpticAI/.venv/bin/python`, 3.12.13 |
| NumPy / OpenCV / OpenVINO | 2.5.5 / 5.1.0 / 2026.5.1 |
| PySerial | 3.5, imported from project `.venv` |
| Node.js | `/usr/bin/node`, v22.22.2 |
| FFmpeg / ffprobe | `/usr/bin/ffmpeg`, 8.0.1 |
| pytest / PyAV | Absent; not needed for the executed `unittest` fixtures. PyAV remains needed by the application’s PyAV decode path, not this recorded-detection suite. |

OpenVINO import emitted a telemetry-file permission warning under `/home/ketan`; device discovery was not required for this test plan. No dependency installation or environment modification occurred.

## Existing developer tests

| Exact command | Cases / result | Wall time | Notes |
|---|---:|---:|---|
| `timeout 120s .venv/bin/python tests/test_counter.py` | 9 cases, pass | 6.85 s | Recorded detections; includes every-second/every-third frame, hidden interval, split/touching bags, four close-camera variants and 20-loop state check. |
| `timeout 30s .venv/bin/python tests/test_lag.py` | 4 cases, pass | 0.31 s | Startup burst, offset fade, jitter and backlog. |
| `timeout 30s .venv/bin/python tests/test_rs232.py` | 4 cases, pass | 3.65 s | All serial objects are test doubles; exercises normal pulse, resend, watcher reopen and expiry. |

Each script printed `all passed`. The counter output reports nine repeated 30-packet sequences; this is fixture-based behavior, not model accuracy. Serial warnings in the log are expected simulated disconnects. Assertion counts are not exposed by these custom script runners. Reviewable logs and timing records are under `tests/qualification/evidence/`.

## Independent qualification suite

Command: `timeout 45s .venv/bin/python tests/qualification/test_independent.py` (timed via `/usr/bin/time`; log and timing are retained). Result: **26 unittest cases passed**, 3.764 s unittest time / 4.09 s wall time.

The suite uses deterministic detections, controlled clock/sleep, simulated PySerial objects and isolated subprocesses. Its pipeline helper substitutes only reader/post workers and the detector while executing the real `rk_count.main()` orchestration, queue helpers, shared-memory handling, signal handlers and exit-code branches. No production code was changed. See `tests/qualification/evidence/pipeline_lifecycle.json` for mode-by-mode PIDs, exit codes, elapsed times and shared-memory unlink results.

The tests establish source-level software behavior only. Simulated line writes are not electrical confirmation. The independent synthetic physical-unit key is kept separate from tracker IDs; it does not prove real-world unit identity.

## F-017 subprocess probes

| Injected condition | Application result | Cleanup evidence |
|---|---|---|
| Reader exits 17 | Exit 5 with reader name and exit code; 0.965 s | Shared memory unlinked; children dead after parent exit. Reader peer was alive until helper interpreter shutdown. |
| Postprocessor exits 23 | Exit 5 with post name and exit code; 0.944 s | Shared memory unlinked; children dead after parent exit. Peer was alive until helper interpreter shutdown. |
| Parent SIGTERM | Exit 0 with stopped event; 0.047 s | Shared memory unlinked; workers dead after parent exit. |
| Parent inference raises | Unhandled `RuntimeError`, helper exit 99 | `finally` unlinked shared memory; daemon child survived until helper interpreter shutdown; no structured `ChildDied` error event. |

This reproduces and verifies the a783f2d correction for reader/post child death and bounded termination. F-017 remains partially open for failures in the parent inference path and explicit peer join/termination guarantees.

## Limits and result classification

All 36 catalogue cases have an explicit disposition in `33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md`. Some PASS results mean a characterization assertion passed; they do not imply the product requirement is satisfied. In particular F-011’s defect reproducer passes by exposing the mismatch, while the result is classified `DEFECT_REPRODUCED`. UI mapping has no safe import seam, and full invalid-configuration validation is not implemented. Stage 3B assets and Stage 3C hardware do not block these completed Stage 3A probes.

No production fixes or source-level seams were introduced. No automated measurement of industrial accuracy, physical latency, target performance, restart identity or serial voltage was made.
