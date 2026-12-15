# Remaining remediation and qualification plan (historical; superseded)

This Stage 3A-era plan is preserved as historical audit evidence. Its original ordering, owner questions and package descriptions are superseded for current developer implementation by the authoritative Round 2 plan `41_DEVELOPER_REMEDIATION_HANDOFF.md` and ownership tracker `42_DEVELOPER_WORK_ITEM_TRACKER.csv`. Use those current documents for W-01–W-08; do not infer current priority from this earlier table.

This plan is ordered by dependency and may be reviewed as independently testable work packages. It does not authorize source changes. Recheck the collaboration policy and branch state before each package. Keep the existing counting algorithm until approved labeled evidence shows a need to change it.

| Order | Work package | Why / exit evidence | Likely files or owners | Hardware gate / concurrency note |
|---|---|---|---|---|
| 1 | Output outcome reporting and decision correlation (F-011) | Track decision ID, intent, accepted/attempted/completed/failed states separately through CSV/UI; verify async failure and duplicate handling. | `packet_counter/rs232.py`, `rk_count.py`, `ui/server.js`, output/UI tests. | Software tests first; electrical confirmation later. Coordinate with active developer before touching these recently changed files. |
| 2 | Owner-approved pulse delivery policy (F-012) | Define per-output retry age, bounded queue, stale decision action, indicator vs reject-actuator policy, degraded indication; test disconnect/recovery/order/expiry. | `packet_counter/rs232.py`, CLI/configuration, output tests. | Physical line timing/polarity is Stage 3C. Resolve policy before implementation. |
| 3 | Pipeline failure completion (F-017) | Normalize parent inference failures; ensure peer cancellation/join, bounded cleanup and health event; repeat isolated failure/termination suite including resource checks. | `rk_count.py`, `tests/qualification/helpers/pipeline_main.py`. | Source change is independently testable; inspect upstream edits before work. |
| 4 | Restart/identity policy (F-021) | Define whether automatic stream resume is allowed after service restart and how in-flight units/pending outputs are reconciled; prove no duplicate/missed decisions on controlled fixtures. | `ui/server.js`, runner state protocol and tests. | Requires labeled video and owner decision; do not persist tracker IDs as physical identity without evidence. |
| 5 | Storage budget / retention policy (F-020) | Decide CSV, logs, uploads and state retention/rotation and disk-full response; soak/volume test within target budget. | `ui/server.js`, deployment config/docs; storage tests. | Software policy first; 24x7 target soak in Stage 3C. |
| 6 | Reproducible assets and accuracy baseline (F-003/F-006/F-007/F-019) | Receive PC model, checkpoint/conversion metadata, prepack footage and labeled unit truth; run controlled replay and measure agreed accuracy. | Asset handoff, inference/test scripts and qualification records. | RK model validation needs Stage 3C; PC replay can precede it. |
| 7 | Configuration/mode and pre-pack trigger enhancements (F-013/F-014) | Approve small profile/trigger contract, sensor semantics and event-to-unit association; then implement and verify supported combinations. | `rk_count.py`, `counter.py`, `packet_counter/rs232.py`, UI/config, tests. | DCD electrical patterns and final combinations require board validation; do not assume a beam edge equals a whole batch. |
| 8 | Hardware deployment and performance qualification | Verify installed interpreter/runtime/MPP/NPU, camera, serial, output levels, latency boundary, performance, thermal and 24x7 recovery against controlled assets. | Deployment evidence and Stage 3C qualification record. | Requires physical RK3566 and safe isolated production interface. |

## Immediate owner decisions / evidence

1. Approve pulse retry and stale-output policy separately for lamps/buzzer and any future rejection actuator.
2. Define whether automatic restart across service reboot is acceptable and how unfinished physical units are reconciled.
3. Set output/log/upload retention and maximum disk budget.
4. Supply pre-pack and post-pack clips with physical-unit IDs, expected counts and sensor annotations; approve accuracy thresholds.
5. Supply matching PC model and RKNN provenance artifacts.
6. Confirm the <50 ms measurement start/end boundary and the required fault indication when output or trigger availability is lost.

The first remediation package recommended for owner review is F-011 outcome reporting because its mismatch is independently reproduced in software and affects operator trust. It must remain a separate, reviewable source change after concurrency checks; retry policy work should follow owner direction.
