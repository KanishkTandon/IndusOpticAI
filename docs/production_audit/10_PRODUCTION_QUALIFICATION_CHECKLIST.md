# Production qualification checklist (cumulative)

This is a cumulative checklist for subsequent audit and qualification stages. Stage 1 entries describe what was inspected now; later rows remain open. A checklist item is not an authorization to execute restricted work. Obtain explicit approval before remediation, runtime testing, benchmarking, conversion, hardware access, deployment or production change.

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

## Stage 2 — owner requirements and evidence collection (open)

- [ ] Confirm product scope, expected count/geometry, operating envelope, acceptance metrics, uncertainty policy and safety behavior.
- [ ] Confirm authoritative source branch/tag and model release owner.
- [x] Obtain owner-supplied board identity, OS/kernel, architecture, system Python, service/listener and USB serial inventory.
- [ ] Obtain independently verified target driver/library/runtime versions, effective app interpreter, actual service/install configuration and deployed application commit.
- [ ] Obtain model provenance, exact artifact build record, tensor metadata and approved reference outputs.
- [ ] Obtain controlled labeled footage and expected per-frame/bag outcomes.
- [ ] Confirm serial adapter, wiring, polarity, pulse timing and failure handling.
- [ ] Confirm deployment network boundary, access policy, service identity, retention and rollback practices.

## Stage 3 — static technical review closure (open)

- [x] Reconcile the disputed RK score expression algebraically with exported logits and the PC/benchmark probability product (F-001 rejected).
- [ ] Verify the production binary's actual tensor metadata and score/output parity with approved model fixtures.
- [ ] Validate `rknn_bench.py` against any one/three-output or rectangular model formats before accepting its metrics (F-010).
- [ ] Establish reproducible dependency manifests and native/system dependency inventory for each approved workflow.
- [ ] Establish model/data/checkpoint provenance and model contract sidecar.
- [ ] Review startup, shutdown, failure propagation, bounded queues, shared memory and process cleanup against approved operational scenarios.
- [ ] Review UI and upload/network security against owner-approved deployment boundary.
- [ ] Confirm report schema, CSV durability/retention and event semantics against requirements.
- [ ] Add findings and evidence without removing prior finding IDs.

## Stage 4 — controlled PC verification (open; approval required)

- [ ] Provision an approved, isolated PC environment only after dependency scope is agreed.
- [ ] Acquire approved reference models and dataset; record hashes.
- [ ] Run static/import validation and PC baseline on fixed, labeled input set.
- [ ] Capture detections, per-bag counts, confusion/error statistics, latency and resource usage.
- [ ] Compare outputs against approved expected records.

## Stage 5 — RK3566 hardware and integration qualification (open; hardware and approval required)

- [ ] Confirm exact target OS/kernel/runtime/driver ABI and device permissions.
- [ ] Validate RKNN model load, input/output tensor contract, quantization and deterministic reference frame detections.
- [ ] Validate PyAV/OpenCV acquisition for approved cameras, codecs, resolutions and network conditions.
- [ ] Validate full pipeline throughput, latency, queue pressure, thermal behavior, memory/storage and prolonged operation.
- [ ] Validate bag grouping/tracking/voting on controlled good/short/overlap/partial/occlusion cases.
- [ ] Validate RS232 idle levels, pulse widths, pin mapping, disconnect/reconnect, safe shutdown and output fault policy with approved electrical setup.
- [ ] Validate Node UI start/stop, uploads, SSE/MJPEG, CSV download, client disconnect and process recovery.
- [ ] Validate systemd startup/restart/logging and rollback on actual target.
- [ ] Record raw logs, artifacts, configuration, environment identity and operator approvals.

## Stage 6 — production release decision (open)

- [ ] Resolve or formally accept each finding with named owner and evidence.
- [ ] Verify production checklist against approved acceptance criteria.
- [ ] Confirm release artifact hashes, SBOM/licenses, install/update/rollback package and operational documentation.
- [ ] Obtain production owner sign-off before deployment.
