# Git collaboration policy

This policy applies to all subsequent IndusOpticAI audit and implementation work. It is intended to preserve the shared repository and concurrent developer changes.

## Required controls

1. Never make changes directly on `main`. Use the audit branch currently designated by the owner (Round 2: `production-baseline-testing`; earlier stages used `production-readiness-audit`). Production implementation belongs on the existing developer-owned branch; do not switch branches without owner instruction.
2. Preserve original baseline commit `6385765600fcd1f611237db8205eed8ae8feab44`. Do not rewrite or replace it.
3. Before each work stage, inspect `git status --short`, the current branch and commit, and local branch divergence from the relevant remote tracking ref. Record the result. Local refs do not prove the remote server has not advanced unless a fetch is separately authorized; do not fetch by default.
4. Record the exact source commit associated with every audit result. Findings discovered against a new source commit must state that commit and whether earlier findings are affected.
5. Never automatically merge, rebase, pull, resolve conflicts, reset, commit or push. These operations require explicit owner instruction. Preserve other developers' changes and ask for coordination before touching files they are actively modifying.
6. Before application remediation, identify every affected file, inspect the current worktree and source history for concurrent changes, and report upstream changes that invalidate or alter existing findings. Keep audit documentation and application changes independently reviewable.
7. Do not use branch switches, stashes, worktrees or equivalent integration steps to sidestep concurrent changes or approval boundaries. Do not overwrite another developer's edits.
8. Under the current owner-approved split, the existing developer implements production work items on `dev`, preserves existing work, fetches current refs, records the exact source checkpoint and pushes implementation commits to `dev`. Before work begins, the developer selectively imports only the approved handoff documents from the immutable published audit commit described in `44_DEVELOPER_ONBOARDING_AND_DOCUMENT_MANIFEST.md`; do not merge the complete audit branch or import independent qualification tests. The audit workstream remains limited to source review, independent tests, documentation and independently authorized integration/qualification. A developer completion report or pushed commit is not independent acceptance. Review the exact pushed commit and rerun affected qualification before recommending acceptance. No automatic integration, commit or push is permitted.

## Stage 1 verification snapshot

The verification in `13_STAGE_1_VERIFICATION_REPORT.md` used source commit `6385765600fcd1f611237db8205eed8ae8feab44`. At the pre-edit inspection, `production-readiness-audit`, `main`, and the locally recorded `origin/main` all pointed to that commit; `git rev-list --left-right --count production-readiness-audit...origin/main` reported `0 0`. The worktree contained the prior Stage 1 audit directory as untracked `docs/`; no tracked application changes were present. No pull/fetch or integration operation was performed.

This is a local ref comparison at the time of inspection; no claim is made about remote changes not yet represented in the local tracking ref. The documents created/updated for this verification remain uncommitted and separate from application source.

## Stage 2 preflight snapshot

At the start of Stage 2, branch `production-readiness-audit` and local `origin/production-readiness-audit` both pointed to `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; `git status --short` was clean. Local divergence from `origin/main` was `2 0` (ahead, behind). The owner reported that the remote fetch/synchronization checkpoint was complete; the local references were inspected without fetching. `main` remained at the original baseline while local `origin/main` included the upstream reference-video commit. The only post-baseline product-tree changes were README/sample video integration; this audit found no upstream application source changes affecting the Stage 1 findings. Stage 2 documentation is associated with source commit `43f768ba86255f315b117c96c3c5fe4fe0db2cbb` and remains uncommitted.

## Stage 2 closure / Stage 3A planning snapshot

Preflight was performed on `production-readiness-audit` at HEAD `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; local `origin/production-readiness-audit` matched and divergence from local `origin/main` was `2 0`. HEAD has not moved since the Stage 2 checkpoint and no source changes were present. The shared worktree already contained uncommitted audit documents plus an unattributed untracked `docs/production_audit/Stage_2.tar.xz`; it was preserved. This planning stage adds audit documents only. Active source files owned by the concurrent developer are not knowable from Git status; obtain that developer's file list before any Stage 3A test seam or remediation touches source.

## Change review record template

For each later work stage, record:

- Source commit and branch.
- Worktree status and local divergence measurement.
- Files planned for change and confirmed concurrent edits.
- Upstream changes that affect findings or assumptions.
- Whether changes are audit documentation, application, dependency, model or deployment artifacts.
- Review/approval requested before any explicit Git integration operation.
