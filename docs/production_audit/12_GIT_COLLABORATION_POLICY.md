# Git collaboration policy

This policy applies to all subsequent IndusOpticAI audit and implementation work. It is intended to preserve the shared repository and concurrent developer changes.

## Required controls

1. Never make changes directly on `main`. Use the designated `production-readiness-audit` branch unless the owner explicitly directs otherwise.
2. Preserve original baseline commit `6385765600fcd1f611237db8205eed8ae8feab44`. Do not rewrite or replace it.
3. Before each work stage, inspect `git status --short`, the current branch and commit, and local branch divergence from the relevant remote tracking ref. Record the result. Local refs do not prove the remote server has not advanced unless a fetch is separately authorized; do not fetch by default.
4. Record the exact source commit associated with every audit result. Findings discovered against a new source commit must state that commit and whether earlier findings are affected.
5. Never automatically merge, rebase, pull, resolve conflicts, reset, commit or push. These operations require explicit owner instruction. Preserve other developers' changes and ask for coordination before touching files they are actively modifying.
6. Before application remediation, identify every affected file, inspect the current worktree and source history for concurrent changes, and report upstream changes that invalidate or alter existing findings. Keep audit documentation and application changes independently reviewable.
7. Do not use branch switches, stashes, worktrees or equivalent integration steps to sidestep concurrent changes or approval boundaries. Do not overwrite another developer's edits.

## Stage 1 verification snapshot

The verification in `13_STAGE_1_VERIFICATION_REPORT.md` used source commit `6385765600fcd1f611237db8205eed8ae8feab44`. At the pre-edit inspection, `production-readiness-audit`, `main`, and the locally recorded `origin/main` all pointed to that commit; `git rev-list --left-right --count production-readiness-audit...origin/main` reported `0 0`. The worktree contained the prior Stage 1 audit directory as untracked `docs/`; no tracked application changes were present. No pull/fetch or integration operation was performed.

This is a local ref comparison at the time of inspection; no claim is made about remote changes not yet represented in the local tracking ref. The documents created/updated for this verification remain uncommitted and separate from application source.

## Change review record template

For each later work stage, record:

- Source commit and branch.
- Worktree status and local divergence measurement.
- Files planned for change and confirmed concurrent edits.
- Upstream changes that affect findings or assumptions.
- Whether changes are audit documentation, application, dependency, model or deployment artifacts.
- Review/approval requested before any explicit Git integration operation.
