# Production qualification checklist (cumulative)

This is a cumulative checklist. Stage 1 and Stage 2 static-audit records are historical evidence; software baseline, video/model and hardware qualification are distinct acceptance activities. A checklist item is not authorization to execute restricted work. Obtain explicit approval before implementation, test execution, benchmarking, conversion, hardware access, deployment or production change.

## Stage 1 — repository discovery and as-is reconstruction

- [x] Record baseline commit, refs, initial status and available history.
- [x] Inventory all 60 tracked files by actual responsibility.
- [x] Inspect README, four requirements files, core application modules, UI, deployment files, model references, training/export tools and benchmark utilities.
- [x] Reconstruct PC, RK and UI execution flows and shared logic boundaries.
- [x] Compare PC and RK preprocessing, inference contracts, postprocessing, counting, options and outputs.
- [x] Record model identity evidence and gaps without parsing/executing the binary.
- [x] Record target/runtime/deployment differences and absent referenced assets.
- [x] Create unique preliminary findings and owner questions.
- [x] Verify application and dependency source files remain unchanged; verify documentation-only diff and `git diff --check`.
- [x] Do not run application entry points, benchmarks or existing tests.
- [x] Do not connect to or test physical hardware.

## Stage 1 verification and target inventory update

- [x] Recheck designated branch and local remote divergence before this work stage; record exact source commit.
- [x] Independently inspect RK, PC and benchmark YOLOX score expressions and training export tensor semantics.
- [x] Retain F-001 ID/history and mark the arithmetic claim `REJECTED_FALSE_POSITIVE` with algebraic evidence.
- [x] Close dependent F-009; do not preserve it as an active suspected defect.
- [x] Add owner-supplied board inventory and remove the unsupported Ubuntu-versus-Armbian base mismatch assertion.
- [x] Record actual system Python 3.12.3 while leaving effective service interpreter/packages/runtime open.
- [x] Add collaboration policy, local Python 3.12 PC runtime plan and developer handoff list.
- [x] Add separately supported F-010 for raw one/three-output and rectangular input limitations in the RK benchmark utility; production decoder source remains unchanged.
- [x] Do not access board, recreate the local environment, install packages, run application code, commit or push.

## Stage 2 carry-forward — owner requirements and evidence (open)

- [ ] Confirm product scope, expected count/geometry, operating envelope, acceptance metrics, uncertainty policy and safety behavior.
- [ ] Confirm authoritative source branch/tag and model release owner.
- [ ] Obtain owner-approved labels, sensor semantics, thresholds, failure policy, latency boundary and model provenance.
- [ ] Confirm concurrent developer active files before any future source remediation.
- [x] Obtain owner-supplied board identity, OS/kernel, architecture, system Python, service/listener and USB serial inventory.
- [ ] Obtain independently verified target driver/library/runtime versions, effective app interpreter, actual service/install configuration and deployed application commit.
- [ ] Obtain model provenance, exact artifact build record, tensor metadata and approved reference outputs.
- [ ] Obtain controlled labeled footage and expected per-frame/bag outcomes.
- [ ] Confirm serial adapter, wiring, polarity, pulse timing and failure handling.
- [ ] Confirm deployment network boundary, access policy, service identity, retention and rollback practices.

## Cross-stage technical evidence gaps (open)

- [x] Reconcile the disputed RK score expression algebraically with exported logits and the PC/benchmark probability product (F-001 rejected).
- [ ] Verify the production binary's actual tensor metadata and score/output parity with approved model fixtures.
- [ ] Validate `rknn_bench.py` against any one/three-output or rectangular model formats before accepting its metrics (F-010).
- [ ] Establish reproducible dependency manifests and native/system dependency inventory for each approved workflow.
- [ ] Establish model/data/checkpoint provenance and model contract sidecar.
- [ ] Review startup, shutdown, failure propagation, bounded queues, shared memory and process cleanup against approved operational scenarios.
- [ ] Review UI and upload/network security against owner-approved deployment boundary.
- [ ] Confirm report schema, CSV durability/retention and event semantics against requirements.
- [ ] Add findings and evidence without removing prior finding IDs.

## Stage 2 — static functional, reuse and production engineering audit (complete)

- [x] Verify branch, exact HEAD, worktree and local divergence before review; record `43f768ba86255f315b117c96c3c5fe4fe0db2cbb` and report owner sync checkpoint without fetching/integration.
- [x] Compare post-baseline source changes and assess impact on Stage 1 findings; source changes were limited to README/sample integration.
- [x] Record approved biscuit pre-pack/post-pack scope separately from unresolved operating and acceptance decisions.
- [x] Inspect grouping, tracking, vote/finalization and virtual trigger; distinguish algorithmic risk F-015 from a proven accuracy defect.
- [x] Inspect DCD mapping and serial output/reconnect/reporting paths; record F-011–F-013.
- [x] Inspect process/queue/shared-memory lifecycle and UI retention; record F-017/F-018.
- [x] Verify reference asset tracking, size and hashes; close F-002 and retain F-007/F-019 evidence gaps.
- [x] Prepare minimal common-runtime boundaries and ordered remediation proposal without source changes.

- [x] Close Stage 2 static audit findings classification and preserve F-001/F-002/F-009 historical dispositions.
- [x] Separate Stage 2 static completion from software, video/model and physical production acceptance.
- [x] Add future MQTT analytics publishing as deferred release scope; current application remains standalone.

## Stage 3A — hardware-independent software baseline (executed; baseline only)

- [x] Preserve and execute all 36 approved catalogue cases; record PASS/probe/blocked/future dispositions in `33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md`.
- [x] Reuse all three existing developer suites and add isolated deterministic qualification tests under `tests/qualification/`.
- [x] Independently test reader/post worker exits, SIGTERM and shared-memory cleanup against the actual orchestration with fake workers.
- [x] Independently test output intent vs operation, simulated retry/reconnect, counting and CLI behavior; retain electrical limitations.
- [x] Record exact runtime, commands, elapsed times, logs, assets and source checkpoint in reports 31–37 and machine-readable results.
- [x] Preserve F-015 as suspected; no counting algorithm was changed.
- [x] Identify U-001 as blocked by unsafe UI module import and P-008 as source-level bounded, dynamic probe blocked.
- [ ] Resolve F-011/F-012/F-017 and owner policy gaps in separately authorized source changes after concurrency checks.
- [ ] Do not treat software baseline as functional or production acceptance.

## Stage 3B — controlled video and model-based baseline (partially prepared; qualification blocked)

- [x] Reverify tracked video, RKNN model and recorded-box fixture hashes, sizes and available metadata.
- [x] Replay recorded detections through developer counting tests; no inference or model execution.
- [ ] Obtain pre-pack footage, physical unit IDs, expected counts and approved accuracy thresholds.
- [ ] Obtain matching PC model and RKNN provenance/tensor metadata; execute approved bounded PC inference only after availability and approval.
- [x] Stage 3B evidence gaps did not block Stage 3A software-only tests.

## Stage 3C — physical RK3566 baseline (not executed)

- [ ] Verify installed interpreter, RKNN runtime/NPU/MPP versions and deployed commit.
- [ ] Qualify hardware decoder, camera mapping, DCD sensor semantics, DTR/RTS electrical behavior, signaling latency and fault policy.
- [ ] Measure accuracy, throughput, resource/thermal behavior, restart and 24x7 soak using approved assets.
- [x] Stage 3C hardware gaps did not block Stage 3A software-only tests.

## Stage 4 — production release decision (open)

- [ ] Resolve or formally accept each finding with named owner and evidence.
- [ ] Verify production checklist against approved acceptance criteria.
- [ ] Confirm release artifact hashes, SBOM/licenses, install/update/rollback package and operational documentation.
- [ ] Obtain production owner sign-off before deployment.

## Audit Round 2 — independent integrated baseline (complete; not production acceptance)

- [x] Verify integrated HEAD `6f5e1ae77060d5751003431581180a2eed2f122c`, developer commit `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`, branch/ref state and clean initial worktree without Git integration.
- [x] Review actual developer diffs since `037d0e6`; retain checkpoints and prior test evidence.
- [x] Execute 20 developer scripted checks, 27 existing independent cases and four additional Round 2 characterization cases with the approved `.venv`; preserve logs and timing.
- [x] Reconcile all 36 original catalogue IDs; P-007 is `BASELINE_LIMITATION` based on child liveness before parent return. Other historical case dispositions remain as recorded.
- [x] Reproduce F-022 (plausible unit silently ignored) and confirm F-023 (unbounded serial queue/shutdown work); retain F-011/F-012 open and F-017 partially corrected.
- [x] Record D01–D05 as approved requirements; distinguish static audit/test completion from functional and production acceptance.
- [x] Assign every active finding to a primary developer work item in document 41 and the findings register; F-023 is W-02 primary with W-03 integration verification; F-015 is evidence-only under W-08 unless evidence supports a separate tracker change.
- [x] Assign F-005 reproducibility and F-010 benchmark disposition to W-08; unsupported benchmark metrics must not be relied on if the utility is retired.
- [ ] Developer to implement W-01 through W-08 on developer-owned branch, with itemized evidence; audit to independently verify pushed commits.
- [ ] Complete the mandatory Step 0 developer onboarding and selectively import only manifest documents from the pinned published handoff checkpoint; do not merge the audit branch or import independent tests.
- [ ] Obtain approved upload retention, fresh-evidence threshold, sensor semantics, per-installation output validity values and accuracy/latency criteria.
- [ ] Complete Stage 3B labeled video/model qualification and Stage 3C physical RK3566, NPU, media, electrical, performance and 24x7 qualification.
- [ ] Do not treat this Round 2 audit or passing software tests as release acceptance.
