# Stage 3A hardware-independent software baseline test plan

**Original plan status:** proposed against Stage 2 checkpoint `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. **Execution status:** hardware-independent baseline completed against integrated source checkpoint `037d0e6d0fe88b3e7542e961031722e54f61276b`; see reports 31–37 and the catalogue result matrix. This plan is retained as planning history, with the updates below.

## Purpose and boundaries

Establish deterministic software behavior for downstream counting/tracking, serial intent/scheduling, process/queue lifecycle and current CLI/UI parameter mapping. No trained model, reference video, RK3566, camera, physical serial adapter, Docker or VM is required. Synthetic boxes bypass detector/inference. Tests using serial fakes establish software calls and state only; they do not establish electrical polarity, pulse timing at a load, USB adapter behavior or DCD reliability.

Stage 3A is independent of Stage 3B's missing labels/PC model and Stage 3C's missing hardware. It may reproduce software defects and qualify later fixes without changing the production counting algorithm absent evidence.

## Existing test infrastructure

At the original planning checkpoint, no conventional unit suite existed. The integrated baseline now includes developer scripts `tests/test_counter.py`, `tests/test_lag.py`, `tests/test_rs232.py`, fixture `tests/data/sample_boxes.npz` and independent unittest suite under `tests/qualification/`. Existing `board/usb_io_test.py`, training tools and speed-test scripts remain operational/training/benchmark scripts, not part of this executed baseline.

Minimum harness: add a small `tests/unit/` suite using Python `unittest`, `unittest.mock`, deterministic fixtures and bounded timeouts. `packet_counter/counter.py` imports NumPy and OpenCV at module import; use the existing project `.venv` packages (owner-reported Python 3.12.13, NumPy 2.5.5, OpenCV 5.1.0.95). Pure tracker/vote fixtures need no inference/model. The serial module imports pyserial eagerly; initially provide a small fake `serial` module/port through `sys.modules` and patch the clock. Do not add a runtime dependency or install pyserial just for tests. Use `multiprocessing`, `shared_memory`, `queue`, `threading`, `tempfile` and `resource`/platform equivalents from the standard library.

One UI-to-runner mapping case is proposed with Node's built-in `node:test` and fake child-process arguments. Node is an additional test runtime, not an npm package dependency; host availability is unverified. `ui/server.js` currently has import-time directory creation, interval, signal handlers and server listen side effects, so a narrow test seam/module extraction is required before safe unit testing. If Node is not available or owner defers that seam, keep the single UI case pending without blocking the Python Stage 3A baseline.

## Proposed baseline size and execution order

The approved catalogue contains **36 cases**: 14 counting/tracking, 8 serial, 8 pipeline lifecycle, 5 CLI/configuration and 1 UI mapping. Its original planning classification is preserved in `28_STAGE_3A_TEST_CATALOGUE.md`; integrated outcomes and revised expectations are in `33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md`. The F-017 reader/post hang did not reproduce because the integrated code detects those child exits; parent inference failure remains a baseline limitation. F-011 did reproduce. F-015 remains a risk probe and F-018's in-memory growth correction was verified at source. Missing pre-pack/DCD behavior remains future functionality, not regression.

1. Counting/grouping/tracking in deterministic single-process tests; no model or video.
2. Serial tests with fake port and controllable time; no hardware claim.
3. Pipeline tests with fake reader/detector/post workers and time-bounded isolation; exercise queue/lifecycle paths without NPU/model.
4. CLI/config tests that stop before source/model initialization; separately test Node argument mapping if its test seam/runtime is available.
5. Record source commit, environment versions, fixture content, per-test result, timeout, stderr and resource measurements. Completed evidence is retained under `tests/qualification/evidence/`.

## Defect reproduction and remediation sequencing

- **F-011:** Mock a successful enqueue followed by an injected port failure. Demonstrate that current synchronous row/report state can indicate the requested pulse before worker success/failure is known. Fix output acknowledgment separately from the business decision and verify correlation.
- **F-017:** In an isolated child harness, replace reader/detector/post workers with deterministic fakes and force one worker to exit before a sentinel. Assert the supervisor detects failure within a deadline and releases peers/shared memory. The unchanged baseline is expected to hang absent a timeout; the harness must terminate its own child in `finally` so the test suite cannot hang. A narrow dependency-injection seam in `rk_count.py` may be needed to exercise production orchestration without model loading.
- **F-015:** Synthetic track split/merge sequences characterize identity behavior. Preserve algorithm until labeled footage or requirement-driven deterministic cases demonstrate failure against acceptance criteria.
- **F-018:** UI state accumulation test observes boundedness only if the expected operational retention policy is approved. Current lack of bound is a source fact; user impact and remedy remain to be measured/decided.

## Likely source files and coordination

Tests and fixtures would be added under `tests/unit/`, `tests/fixtures/` and `tests/fakes/`; optional Node coverage under `ui/server.test.js`. To make cases deterministic, the smallest likely testability seams are in `packet_counter/counter.py` (prefer tests of current pure functions without edits), `packet_counter/rs232.py` (inject port/clock or fake imported pyserial), `rk_count.py` (inject reader/detector/post workers and supervise child liveness), CLI parser construction in `rk_count.py`, and `ui/server.js` (avoid import-time side effects and expose runner argument construction). These are test-enablement candidates, not authorized changes. `rk_count.py`, `packet_counter/counter.py`, `packet_counter/rs232.py`, `ui/server.js` and `board/*` are likely high-conflict files; obtain the active developer's file list and recheck refs/status immediately before any implementation.

## Exit criteria

All approved hardware-independent cases are repeatable on the project-local Python environment; no test depends on model/hardware/network; defect reproducers fail in a controlled and bounded way on baseline; repaired cases pass in a later source checkpoint; unrelated expected baseline behavior is recorded; no suspected item is promoted without evidence; test output and exact source/environment identity are retained. Stage 3B and Stage 3C remain independent qualification gates.
