# Integrated source change and finding impact report

## Checkpoint and scope

- Branch: `production-baseline-testing`
- Source checkpoint audited: `037d0e6d0fe88b3e7542e961031722e54f61276b`
- Developer checkpoint: `add408d`; Stage 2 audit checkpoint: `6534df1`.
- Worktree was clean before qualification artifacts were created. Local `origin/production-baseline-testing` matched HEAD; divergence from local `origin/dev` was 4 ahead / 0 behind. No fetch or Git integration was performed.
- Compared the five incoming changes identified in the authorization against source, tests and fixtures. No unexpected application source change was found.

## Change review

| Commit | Previous behavior, integrated change and intended correction | Existing and independent evidence | Remaining limitation / finding |
|---|---|---|---|
| `5e18e90` | Prior tracker had simpler association/finalization, live lag handling and UI persistence. Integrated source adds motion prediction/group split/merge handling, lag catch-up/restart outcomes, health/run logging, persisted active stream options and a 200-row in-memory cap. Intended to improve robustness and state/resource behavior. | Developer recorded-detection and lag suites pass; independent lifecycle/CLI probes pass. | Stream restart does not restore per-unit evidence; identity continuity is unproven (F-021). Persisted CSV/log/upload files have no retention policy (F-020). |
| `a783f2d` | Prior blocking queue operations did not reliably report dead reader/post workers. Timed `qget`/`qput` now check liveness; `ChildDied` emits error and exits 5; SIGTERM uses orderly path. Intended to bound worker-failure response. | Independent subprocesses execute actual `rk_count.main()` with controlled reader/post workers. Reader exit 17 and post exit 23 each yield application exit 5 in under 1 s; shared memory is unlinked. | Parent inference exception is not converted into the same structured failure path; daemon peer remains alive immediately before helper interpreter shutdown. F-017 is only partially resolved. |
| `c0a6e2f` | Prior decode choices were software-oriented. Integrated code adds MPP decoder selection, GStreamer subprocess pipe and fallback paths. Intended to use RK3566 hardware video decoding when available. | Static source review only. | Not executed on x86_64; PyAV is absent locally and Rockchip MPP/GStreamer are target-specific. Decoder scaling, timestamps and coordinate mapping remain Stage 3C. |
| `d4a47fe` | Prior serial recovery lacked autonomous reopen/retry. Integrated code adds watcher/reopen, symlink target change detection, queued pulse retry with 3 s expiry, output initialization and counters. Intended to recover without another bag event. | Existing fake-serial tests and independent simulated clock/device tests pass. | No per-decision operation acknowledgement; `send_result()` returns queued intent. A pulse already waiting in FIFO can be sent stale after its retry interval. F-011 remains confirmed; F-012 is partially corrected and needs owner policy. |
| `add408d` | Prior edge visibility and association could finalize partial entries or lose tracks. Integrated code adds prediction, visibility gating and split/merge adjustments for edge/close-camera footage. Intended to reduce premature classification. | Developer nine-bag fixture suite passes including four close-camera cases; independent synthetic cases exercise identity, expiry and evidence. | Tracker IDs are not physical inspection-unit IDs. A synthetic loss beyond expiry can produce a second tracker decision for the same test identity; this is a risk probe, not general accuracy evidence. F-015 remains suspected. |

The detailed test evidence and source line references are in `32_STAGE_3A_BASELINE_EXECUTION_REPORT.md`, `33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md` and `34_DEFECT_FIX_VERIFICATION_REPORT.md`.

## Storage and restart findings from the integrated UI

`ui/server.js:41,286-289` caps page-held bag rows at 200. This corrects the prior unbounded in-memory bag list (F-018); no long-duration target soak was performed. Run logs are opened in append mode (`:83-89`), and each run creates a timestamped CSV/log (`:227-236`). No rotation/deletion policy is evident. Add F-020 as an information gap pending the owner's retention and disk budget.

The service restart path reads persisted options (`ui/server.js:117-131,535-540`) and starts a new run. New run construction creates new CSV/log paths and initializes `lastBagId: 0` (`:227-236`); only in-process reconnect passes `--append` and a continuing bag ID (`:250-267`). No physical-unit IDs, prior detector tracks or pending decision/output state are persisted. Add F-021 as a suspected exactly-once risk; validate with controlled restart footage before changing the algorithm or recovery policy.

## Finding impact summary

- F-011: independently reproduced; remains confirmed and open.
- F-012: reconnect and retry correction independently verified in simulation; delivery semantics, stale pending pulses and owner-approved retry policy remain open.
- F-015: risk probes completed; no general defect conclusion. Preserve current algorithm.
- F-017: reader/post unexpected exits and SIGTERM handling independently verified; generic inference exception propagation/explicit child join remains incomplete.
- F-018: bounded UI result history confirmed at source; closed for the specific in-memory growth defect. Disk retention is tracked separately as F-020.
- F-020 and F-021: new evidence gaps/risks, details in the cumulative register.
- F-001, F-002, F-009 retain their previous dispositions. F-010 and unrelated Stage 1/2 findings are unchanged.

No production change was made. Hardware decoder behavior, real camera streams, physical serial levels and 24x7 target operation remain outside this software baseline.
