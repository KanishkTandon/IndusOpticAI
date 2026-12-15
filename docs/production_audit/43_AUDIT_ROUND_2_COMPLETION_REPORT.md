# Audit round 2 completion report

## Source and collaboration

Audited integrated HEAD 6f5e1ae77060d5751003431581180a2eed2f122c on production-baseline-testing; developer commit 057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae. Initial worktree was clean. Local remote references showed the branch synchronized with origin/production-baseline-testing, 6 ahead / 0 behind local origin/dev. No integration operation occurred.

## Qualification

Runtime matched the approved Python 3.12.13 environment. Latest developer suites passed with 20 reported scripted checks; existing independent suite passed 27 tests after audit-owned fake adapters were aligned with integrated return/stat contracts; four new round-2 probes passed. Node syntax check passed. Logs, timings and pipeline evidence are under tests/qualification/evidence_round2/.

Compared with the prior checkpoint: developer checks 17→20; independent cases 26→31 including four added characterization probes; original catalogue remains 36 IDs. P-007 is now a BASELINE_LIMITATION because worker peers remain alive immediately before helper interpreter shutdown. The complete catalogue result history is in 33_STAGE_3A_TEST_RESULTS_AND_COVERAGE_MATRIX.md, with this round's deltas in 39_AUDIT_ROUND_2_QUALIFICATION_RESULTS.md.

## Findings

- F-001 rejected false positive, F-002 resolved, F-009 closed, and F-018 closed for the specific in-memory UI history defect remain preserved.
- F-011 remains confirmed: output intent/queueing is reported as though sent; cut pulses count as sent in aggregate.
- F-012 remains open: queue unbounded, stale queued requests can be attempted, deadline checked only after a failed initial attempt, and ambiguous active-line errors are retryable.
- F-017 partially corrected: reader/post and decoder errors are structured, but peers are not joined before return and parent inference exceptions remain unstructured.
- F-015 remains suspected; recorded nine-bag performance is not general production accuracy.
- F-020 is now a required enhancement under D05. F-021 remains a suspected restart-boundary risk.
- New F-022 is confirmed: a plausible unit with only one full-frame count vote is ignored rather than CHECK. New F-023 records unbounded serial-drain shutdown time as a confirmed static reliability issue.
- No model, PC inference, physical board, camera, serial line, deployment or performance testing occurred.

## Remaining work and recommendation

Eight developer work items are registered: four P0 reliability/correctness items (W-01–W-04); four P1 product/operation/evidence items (W-05–W-08). Immediate order: W-04, W-01, W-02, W-03, then W-06; W-05/W-07 require owner footage/config decisions, and W-08 includes Stage 3B/3C evidence. Work item details are in the standalone handoff 41_DEVELOPER_REMEDIATION_HANDOFF.md.

## Files

Created reports 38–43 and machine-readable tracker 42. Updated cumulative documents: findings register, open questions, product requirements baseline, production qualification checklist, prioritized remediation plan, common runtime assessment and collaboration policy. Updated the prior 36-case results matrix and Stage 3A catalogue/test plan only to preserve historical context and reflect the new independent result/disposition. Added audit-owned qualification probes and logs under tests/qualification/; developer regression tests were not modified.

The repository `.gitignore` has a blanket `*.csv` rule, so the required tracker `42_DEVELOPER_WORK_ITEM_TRACKER.csv` exists in the workspace but appears as ignored in ordinary `git status`. No ignore rule or Git index was changed; explicitly include this audit artifact when reviewing/publishing the documentation set.

git diff --check passed. Production source, dependency manifests and model assets are unchanged. No commit or push was made. Stop for owner review; no remediation was implemented.

## Handoff publication finalization

Document `41_DEVELOPER_REMEDIATION_HANDOFF.md` is the authoritative current developer implementation plan. Finding ownership is reconciled across documents 08, 10 and 42. Document 44 provides Step 0 onboarding and a selective import procedure pinned to the owner-published handoff commit, which is still to be supplied. The developer must not merge the complete audit branch or import the audit-owned independent qualification suite.
