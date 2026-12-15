# Prioritized remediation and enhancement plan

This is a proposal for owner review, not implementation authorization. The integrated Stage 3A baseline was executed at `037d0e6d0fe88b3e7542e961031722e54f61276b`; results and updated packages are in `37_REMAINING_REMEDIATION_AND_QUALIFICATION_PLAN.md`. Stage 3A software-only reproducibility is independent of Stage 3B model/footage and Stage 3C hardware evidence. Preserve small independently reviewable changes and recheck collaboration state before each package. Keep the existing counting algorithm unless controlled evidence justifies a change.

| Order | Work package | Basis / intended result | Likely files | Dependency and qualification | Concurrency risk |
|---|---|---|---|---|---|
| 0 | Requirements and release evidence | Resolve F-003/006/007/019 and owner decisions: unit labels, accuracy/uncertain policy, trigger semantics, latency boundary, serial fault behavior, deployed version. | Audit docs first; then config/model metadata only with approval | Required before algorithm acceptance; artifacts hashes and reviewed acceptance criteria | Low source overlap; coordinate owner/developer artifacts |
| 1 | Runtime health and decision/output state | Resolve F-011/017 and expose serial/camera/worker fault state without stopping vision unnecessarily; distinguish decision from output acknowledgment; bounded recovery policy. | `rk_count.py`, `packet_counter/rs232.py`, `ui/server.js`, service unit | Fault-injection and electrical HIL; owner must decide drop/retry/fault policy | High: active pipeline/UI/serial files; inspect developer work immediately before edits |
| 2 | Configuration contract and minimal processor/trigger seams | Address F-013/014; validated per-install profile; preserve current virtual-line path; sensor trigger interface; isolate pre-pack and post-pack decision processors only where behavior differs. | `rk_count.py`, `packet_counter/counter.py`, new small config/processing modules, `packet_counter/rs232.py`, `ui/server.js`, deployment files | Depends on approved profile matrix, DCD semantics and unit association; schema and scenario verification | High: core runtime and UI likely concurrently edited |
| 3 | Counting correctness | Resolve F-015; qualify current grouping/tracking first; change only when labeled misses/duplicates show need. Add mode-specific batch evidence accumulation without arbitrary stream segmentation. | `packet_counter/counter.py`, mode processor modules, detector adapter as evidence warrants | Depends on labeled videos and accepted thresholds; offline unit and sequence fixtures | High: counter likely shared development area |
| 4 | Latency, long-run and deployment qualification | Resolve F-016/018 and F-004/F-008; instrument target path, memory/queues, reproducible runtime and install/service health. | `rk_count.py`, `packet_counter/rs232.py`, `ui/server.js`, `board/*`, config/deployment docs | Requires target access and approved electrical setup; 24x7 soak and HIL | High: deployment/UI/serial overlap |
| 5 | Benchmark utility correction | F-010 is isolated from production decoder; update only if benchmark remains a supported qualification tool. | `rknn_bench.py` | Controlled 1/3/9-output and rectangular fixtures; target benchmark authorization | Medium; separate from runtime changes |

## Historical Stage 3A plan (completed against the integrated baseline)

1. Establish deterministic standard-library tests around pure grouping, tracker, vote and decision behavior using synthetic boxes; no detector/model is involved.
2. Add fake-serial tests around intent, scheduling, failure and queue completion, isolating pyserial and wall-clock operations. These tests establish software behavior only.
3. Reproduce F-017 with controlled reader/post worker exits and bounded test timeouts. Introduce only the narrow injection/supervision seam needed for deterministic testing, then fix and retest in a separate source change.
4. Test CLI parsing and current UI-to-runner argument contract without starting inference; separate Node tests may use Node's built-in test runner if a suitable host Node runtime is available.
5. Record baseline failures before fixes. Treat F-015/F-018 as risks to examine, not defects until evidence confirms impact. Keep Stage 3B video/model and Stage 3C hardware tests gated separately.

The approved Stage 3A catalogue contains 36 cases: 14 counting/tracking, 8 serial, 8 pipeline lifecycle, 5 CLI/configuration and 1 UI-to-runner mapping case. Dispositions are in `33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md`; the UI mapping case is blocked and several cases are probes/limitations, so catalogue completion does not mean all product requirements pass.

## Current remaining package order

Use the updated dependency and concurrency table in `37_REMAINING_REMEDIATION_AND_QUALIFICATION_PLAN.md`. Recommended first source package is F-011 output intent/operation reporting. Then obtain owner pulse-delivery policy before changing retries (F-012), complete the residual F-017 failure path, and resolve F-021 restart semantics. F-020 requires retention and disk-budget decisions. Asset/model/accuracy and physical target work remain separate Stage 3B/3C gates. No source changes are authorized by this plan.

Before each package: inspect branch, exact HEAD, status and local divergence; ask other developer which listed files are active; compare new upstream source to the finding evidence; keep audit docs and source changes separately reviewable. Do not merge/rebase/commit/push automatically.
