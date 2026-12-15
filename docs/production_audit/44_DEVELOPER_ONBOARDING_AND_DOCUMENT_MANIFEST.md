# IndusOpticAI — Developer Onboarding and Document Manifest

## Purpose and pinned handoff source

This manifest describes how the existing application developer imports the approved Round 2 implementation plan into `dev`. It does not authorize merging the audit branch or importing the audit's independent tests.

- Audited integrated source checkpoint: `6f5e1ae77060d5751003431581180a2eed2f122c`.
- Reviewed developer checkpoint: `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`.
- Audit branch at review: `production-baseline-testing`.
- Published handoff checkpoint: **`<OWNER_TO_INSERT_PUBLISHED_HANDOFF_COMMIT>`**. The owner replaces this placeholder with the immutable commit hash (or immutable tag resolved to its commit) after publishing the final documentation set. Do not import from a moving branch name.

Document `41_DEVELOPER_REMEDIATION_HANDOFF.md` is the authoritative current developer implementation plan. Documents 23 and 37 retain earlier remediation sequences as historical and are superseded. The eight work-item IDs and priorities remain unchanged. Owner decisions D01–D05 in document 40 remain binding.

## Mandatory documents

| Reading order | Document | Purpose |
|---:|---|---|
| 1 | `44_DEVELOPER_ONBOARDING_AND_DOCUMENT_MANIFEST.md` | Step 0, pinned selective-import procedure, document scope and acknowledgment requirements. |
| 2 | `16_PRODUCT_REQUIREMENTS_BASELINE.md` | Approved biscuit inspection scope, reuse direction and operational requirements, including D01–D05 additions. |
| 3 | `40_OWNER_APPROVED_PRODUCT_DECISIONS.md` | Binding owner decisions D01–D05 and decisions still requiring installation input. |
| 4 | `25_COMMON_RUNTIME_AND_APPLICATION_REUSE_ASSESSMENT.md` | Approved lightweight runtime boundaries and reuse constraints. |
| 5 | `08_AUDIT_FINDINGS_REGISTER.md` | Cumulative finding history, latest dispositions and primary work-item ownership for every active finding. |
| 6 | `41_DEVELOPER_REMEDIATION_HANDOFF.md` | Authoritative implementation requirements, sequence, dependencies, exclusions and acceptance criteria for W-01–W-08. |
| 7 | `42_DEVELOPER_WORK_ITEM_TRACKER.csv` | Work-item status, developer evidence and independent disposition tracking. This file is ignored by the repository's `*.csv` rule and needs targeted force-add when publishing. |

## Supporting reference documents

| Document | Purpose |
|---|---|
| `12_GIT_COLLABORATION_POLICY.md` | Branch ownership, concurrency checks and audit/developer collaboration rules. |
| `10_PRODUCTION_QUALIFICATION_CHECKLIST.md` | Cumulative stage status and qualification gates. |
| `09_OPEN_QUESTIONS_AND_INFORMATION_GAPS.md` | Remaining owner inputs, artifacts and installation-specific evidence gaps. |
| `23_PRIORITIZED_REMEDIATION_AND_ENHANCEMENT_PLAN.md` | Historical earlier plan plus a pointer to authoritative document 41. Do not use its historical order. |
| `37_REMAINING_REMEDIATION_AND_QUALIFICATION_PLAN.md` | Historical Stage 3A plan; superseded for current implementation by documents 41–42. |
| `38_AUDIT_ROUND_2_SOURCE_CHANGE_REVIEW.md` | Actual incoming source changes, intended corrections and remaining limitations. |
| `39_AUDIT_ROUND_2_QUALIFICATION_RESULTS.md` | Round 2 test counts, dispositions, runtime, findings and qualification limits. |
| `43_AUDIT_ROUND_2_COMPLETION_REPORT.md` | Concise Round 2 completion state and preserved evidence pointers. |
| `06_DEPENDENCY_AND_RUNTIME_ASSESSMENT.md` | Static dependency and environment evidence relevant to F-005/W-08. |
| `07_DEPLOYMENT_ASSESSMENT.md` | Repository deployment assumptions and target information gaps. |
| `22_REFERENCE_ASSET_INVENTORY.md` | Available asset identity, hashes and missing model/video evidence. |
| `28_STAGE_3A_TEST_CATALOGUE.md` | Original 36-case software qualification catalogue and IDs. |
| `29_STAGE_3B_3C_EVIDENCE_AND_QUALIFICATION_PLAN.md` | Separate video/model and physical-target qualification scope. |
| `30_FUTURE_RELEASE_REQUIREMENTS.md` | Deferred MQTT and future-release boundary; current product remains standalone. |
| `34_DEFECT_FIX_VERIFICATION_REPORT.md` | Historical Stage 3A correction verification and limits. |
| `35_STAGE_3B_ASSET_AND_REPLAY_QUALIFICATION_REPORT.md` | Recorded-detection asset and replay evidence. |
| `36_STAGE_3B_PRELIMINARY_PC_BASELINE_REPORT.md` | PC execution availability and model blocker. |

The independent qualification implementation under `tests/qualification/` is audit-owned evidence. **Do not import it to `dev` as part of this handoff.** The developer may write separate developer-owned regression tests for assigned work items.

## Reading order

Read the mandatory documents in table order. Then read supporting documents 12, 10 and 09 for collaboration and unresolved inputs; 38, 39 and 43 for the source changes and evidence; 06, 07 and 22 for the W-08 artifact/runtime gaps; and 28–30 and 34–36 for qualification context. Documents 23 and 37 are historical references only. Use document 41 for the current implementation order and acceptance criteria.

## Step 0 — preserve work, verify `dev`, and selectively import

Complete this step before beginning implementation:

1. Commit existing development work or preserve it in another safe, recoverable form. Do not overwrite uncommitted work.
2. Fetch the latest remote references and verify the current branch and source checkpoint are the intended developer branch (`dev`). Record local status and divergence from `origin/dev`.
3. Obtain the owner-published immutable handoff commit. Replace the placeholder below with its exact commit hash; do not substitute `origin/production-baseline-testing` or another moving ref.
4. Check every target document path for local modifications and untracked collisions. If any target is modified, preserve and reconcile it before restoring the published version.
5. Import only the listed audit documents. Do not merge the complete `production-baseline-testing` branch. Do not import `tests/qualification/`, its helpers, fixtures, or execution evidence.
6. Review requirements, owner decisions, architecture direction, findings, work-item assignments, dependencies and acceptance criteria.
7. Report conflicts, ambiguities, or changes already implemented since `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`.
8. Acknowledge W-01–W-08 and confirm the approved implementation order before coding. W-03 may proceed independently where practical; W-08 evidence collection may proceed in parallel.

### Exact pinned Git commands

Run these on the developer's `dev` checkout. Replace the hash placeholder with the owner-published immutable handoff commit before running the commands.

```bash
git status --short
git branch --show-current
git rev-parse HEAD
git fetch origin
git rev-parse dev
git rev-parse origin/dev
git rev-list --left-right --count dev...origin/dev

HANDOFF_COMMIT="<OWNER_PUBLISHED_40_HEX_HANDOFF_COMMIT>"
git fetch origin "$HANDOFF_COMMIT"
git cat-file -e "$HANDOFF_COMMIT^{commit}"
git show --no-patch --format=fuller "$HANDOFF_COMMIT"
```

Confirm `git branch --show-current` is `dev`. Record the exact `HEAD`, `origin/dev`, and divergence. Inspect local edits and collisions for the import set before restoring anything:

```bash
git status --short -- docs/production_audit
git diff -- docs/production_audit
git ls-files --others --exclude-standard -- docs/production_audit
```

If any target path has local work, stop the import for those paths until the developer has committed or otherwise safely preserved and reconciled that work. Do not use a blanket restore over modified or untracked documents.

After confirming the target paths are safe, selectively import the approved files from the pinned commit into the worktree (this does not merge branches):

```bash
git restore --source="$HANDOFF_COMMIT" --worktree -- \
  docs/production_audit/06_DEPENDENCY_AND_RUNTIME_ASSESSMENT.md \
  docs/production_audit/07_DEPLOYMENT_ASSESSMENT.md \
  docs/production_audit/08_AUDIT_FINDINGS_REGISTER.md \
  docs/production_audit/09_OPEN_QUESTIONS_AND_INFORMATION_GAPS.md \
  docs/production_audit/10_PRODUCTION_QUALIFICATION_CHECKLIST.md \
  docs/production_audit/12_GIT_COLLABORATION_POLICY.md \
  docs/production_audit/16_PRODUCT_REQUIREMENTS_BASELINE.md \
  docs/production_audit/22_REFERENCE_ASSET_INVENTORY.md \
  docs/production_audit/23_PRIORITIZED_REMEDIATION_AND_ENHANCEMENT_PLAN.md \
  docs/production_audit/25_COMMON_RUNTIME_AND_APPLICATION_REUSE_ASSESSMENT.md \
  docs/production_audit/28_STAGE_3A_TEST_CATALOGUE.md \
  docs/production_audit/29_STAGE_3B_3C_EVIDENCE_AND_QUALIFICATION_PLAN.md \
  docs/production_audit/30_FUTURE_RELEASE_REQUIREMENTS.md \
  docs/production_audit/34_DEFECT_FIX_VERIFICATION_REPORT.md \
  docs/production_audit/35_STAGE_3B_ASSET_AND_REPLAY_QUALIFICATION_REPORT.md \
  docs/production_audit/36_STAGE_3B_PRELIMINARY_PC_BASELINE_REPORT.md \
  docs/production_audit/37_REMAINING_REMEDIATION_AND_QUALIFICATION_PLAN.md \
  docs/production_audit/38_AUDIT_ROUND_2_SOURCE_CHANGE_REVIEW.md \
  docs/production_audit/39_AUDIT_ROUND_2_QUALIFICATION_RESULTS.md \
  docs/production_audit/40_OWNER_APPROVED_PRODUCT_DECISIONS.md \
  docs/production_audit/41_DEVELOPER_REMEDIATION_HANDOFF.md \
  docs/production_audit/42_DEVELOPER_WORK_ITEM_TRACKER.csv \
  docs/production_audit/43_AUDIT_ROUND_2_COMPLETION_REPORT.md \
  docs/production_audit/44_DEVELOPER_ONBOARDING_AND_DOCUMENT_MANIFEST.md
```

Review the imported diff before staging. The CSV is ignored by `*.csv`; when the developer has approved the documentation import for their own commit, use the targeted command `git add -f docs/production_audit/42_DEVELOPER_WORK_ITEM_TRACKER.csv`. This handoff authorizes neither staging nor committing from the audit workstream.

## Developer acknowledgment

Before implementation, report:

- `dev` branch, exact starting HEAD, `origin/dev` checkpoint and ahead/behind count.
- How existing work was preserved and whether any manifest target conflicted with local changes.
- The pinned handoff commit imported and the exact documents imported.
- Confirmation that no full audit-branch merge and no independent qualification test import occurred.
- Any changes already implemented since the reviewed developer checkpoint, conflicts, ambiguities, or proposed clarifications.
- Acknowledgment of W-01–W-08, dependencies, exclusions and the approved order.
- Confirmation that W-03 can proceed independently where practical and W-08 evidence collection may proceed in parallel.

## Developer completion report format

For each completed work item, report:

1. Work-item ID and related finding/decision IDs.
2. Implementing commit hash on `dev` and changed files.
3. Implementation summary and observable contract/configuration changes.
4. Tests added/updated, exact commands, results and relevant logs.
5. Known limitations, remaining risks and compatibility notes.
6. Deployment/configuration changes and migration steps, if any.
7. Hardware evidence and artifact hashes where applicable; state explicitly when not applicable.
8. Work-item status and requested independent verification.

Push completed implementation commits to the developer-owned `dev` branch. A developer report is not independent acceptance; the audit workstream will review the exact commit and independently verify affected criteria in a later authorized cycle.

## Subsequent audit and remediation cycles

- Before each cycle, preserve existing work, fetch when authorized by the developer workflow, and record branch, exact HEAD, remote divergence and active files.
- Developer changes remain on `dev`; keep each work item independently reviewable and report/push its commit and evidence.
- The auditor reviews pinned source commits, updates cumulative findings without deleting history, and independently tests only approved scope. Do not assume a developer report closes a finding.
- Import only approved documents from immutable handoff checkpoints. Do not merge the full audit branch or copy audit-owned qualification implementation into `dev` unless separately authorized.
- Keep implementation, evidence gathering and independent acceptance distinguishable. Hardware-dependent evidence remains a separate gate and must not block reproducible hardware-independent corrections.
- Do not commit, push, merge, rebase, reset or change dependencies/models/hardware outside the authorization for that cycle.

## Owner inputs still required

Per-installation output validity deadlines, queue/retry settings and electrical safe states; uploaded-media retention; fresh-evidence threshold and restart-boundary labels; supported sensor edge/polarity/debounce and mode-trigger combinations; pre-packing reference footage and unit-level ground truth; matching PC model and production model provenance; accepted accuracy and latency criteria; deployed board runtime inventory and physical RK3566 access for Stage 3C. These inputs do not block independent hardware-free corrections where document 41 identifies none as a dependency.
