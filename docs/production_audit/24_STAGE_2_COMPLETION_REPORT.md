# Stage 2 completion report

## Audit checkpoint and limits

Static audit source checkpoint: `43f768ba86255f315b117c96c3c5fe4fe0db2cbb` on `production-readiness-audit`. Preflight worktree clean; local branch matched `origin/production-readiness-audit`, divergence from local `origin/main` was 2 ahead / 0 behind. Owner reported fetch/synchronization checkpoint complete. No fetch, integration or hardware access performed. Since original baseline, integrated upstream change added `sample/sample_h264.mp4` and README reference; no application source/dependency/model changes affecting earlier findings. Video is owner-confirmed post-pack. PC environment status is owner-reported, not independently inspected.

No application, dependency, model, test, benchmark or entry point was executed or changed. Findings are static, suspected, information-gap or hardware-validation evidence as explicitly classified.

## Principal conclusions

The application has separate PC and RK inference paths, with shared `packet_counter/counter.py` grouping/tracking/voting. RK uses reader and postprocessing processes around parent-process inference and shared frame slots. The existing product algorithm is post-pack bag counting with a virtual exit trigger. DCD is mapped in serial helper code but not consumed by the app; no pre-pack mode/profile exists. RS232 output acknowledgment is asynchronous and currently reported as intent; reconnect/fault semantics are incomplete. Process liveness is not supervised across queues. Configuration is split between CLI/UI options and hardcoded algorithm defaults.

The smallest architectural additions for owner review are: one validated installation configuration; explicit acquisition/inference/detection contracts while keeping backend decoding model-specific; a common normalized detection interface; separate post-pack and sensor-associated pre-pack processors; independent trigger and output result/health interfaces; and bounded lifecycle/health reporting. Retain current algorithms where controlled data validates them; no rewrite or general plugin framework is justified.

## Findings disposition

- F-001 remains `REJECTED_FALSE_POSITIVE`; F-009 remains `CLOSED`.
- F-002 is `CLOSED_RESOLVED_BY_ASSET_INTEGRATION`: tracked post-pack video now exists.
- Active findings: 16 total — 5 High, 10 Medium, 1 Low. IDs F-003–F-008, F-010–F-019.
- New Stage 2 findings: F-011–F-019 (9). Highest priority: F-013/F-014 required functionality, F-015 counting risk, F-017 confirmed pipeline reliability issue, and F-011 output status misreporting.

## Remaining evidence and owner input

Need pre-pack footage; labeled per-unit ground truth for both modes; PC model matching production checkpoint; production model provenance and tensor metadata; prior raw accuracy/performance results; deployed application commit, actual service and effective interpreter/runtime; sensor placement/event/polarity/debounce; safe signaling/degraded-mode policy; unit finalization after stoppage/restart; acceptance thresholds and latency boundary. See documents 16–23 and updated open questions.

## Stage 3 readiness

The audit is ready for owner review of requirements, evidence requests and remediation ordering. Implementation/remediation is not authorized by this report. Controlled PC qualification is blocked by missing matching PC model and labels; target qualification additionally requires board/hardware availability and explicit authorization. Concurrent developer activity must be confirmed before touching any source files. Findings and cumulative checklist were updated; final status/whitespace checks are recorded in the handoff response.
