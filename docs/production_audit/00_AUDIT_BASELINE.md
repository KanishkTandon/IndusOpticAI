# Stage 1 audit baseline

## Scope and restrictions

This is a static, read-only assessment of the repository as checked out. No application entry point, benchmark, or existing test was executed. No package was installed, no hardware connection was attempted, and no application source, dependency manifest, or deployment file was changed. Only the documents in this directory are created by Stage 1.

The local development host details (Ubuntu 26.04 x86_64, Python 3.14.4) are supplied audit inputs. The target board inventory below was supplied after the initial Stage 1 audit; it has not been independently inspected. The README's Ubuntu 24.04 base userspace is consistent with the supplied Armbian Noble base distribution; the effective application interpreter and runtime remain unverified. See [deployment assessment](07_DEPLOYMENT_ASSESSMENT.md).

## Repository identity

| Item | Observed |
|---|---|
| Repository root | `/home/ketan/repos/IndusOpticAI` |
| Baseline commit | `6385765600fcd1f611237db8205eed8ae8feab44` (`6385765`) |
| Baseline commit subject | `Add the production model (YOLOX-Nano 416x256 INT8 MMSE, RK3566)` |
| Checked-out branch | `production-readiness-audit` |
| `main` / `origin/main` at inspection | Same commit as baseline |
| Baseline tag | `pre-production-audit-baseline-20261215` |
| Initial working tree | Clean |
| Tracked files | 60 |
| Tracked model artifact | One RKNN file, 2,341,454 bytes |
| Local ignored environment | `.venv/` present; not tracked |

## Supplied target board inventory (verification addendum)

| Item | Owner-supplied inventory |
|---|---|
| Board | KICKPI QHZIW TX6S, Rockchip RK3566 |
| OS | Armbian-unofficial 25.11.0-trunk noble; Ubuntu 24.04 LTS base |
| Kernel / architecture | `6.1.115-vendor-rk35xx`; aarch64 / arm64 |
| CPU / memory | Four Cortex-A55 cores, up to 1.8 GHz; 3.8 GiB RAM; 1.9 GiB ZRAM swap |
| Storage | 29.1 GB `mmcblk0`, approximately 24 GB available |
| System Python | 3.12.3; this does not establish which interpreter the app service invokes |
| Service/UI | `indusoptic-ui.service` reported active/running; port 8080 reported listening on all IPv4 interfaces |
| Serial | Prolific PL2303, VID `067b`, PID `2303`, `pl2303` driver, OHCI platform controller at 12 Mbps; `/dev/ttyUSB0` and the supplied persistent by-id symlink; owner `root:dialout` |

The board information is evidence supplied by the owner, not a result of new board access. Effective application interpreter, installed Python packages, native RKNN runtime/driver pairing, actual service definition, deployment directory/revision and process identity remain unverified.

The recorded history has three commits: initial application import `1f7136a`, dependency-manifest separation `8bddf7e`, and model addition `6385765`. The supplied original branch name `main` is not the checked-out branch name, though both branch refs resolve to the baseline commit at inspection.

## Method and evidence limits

The review used Git status, refs, commit history and tracked-file enumeration; line-numbered source and configuration inspection; searches for imports and referenced paths; and a static size/hash check of the tracked RKNN file. A later verification pass re-read the decoder, benchmark and export expressions. `file` identifies the RKNN file only as generic data. Its internal tensors, quantization metadata, and provenance were not parsed. The binary was not executed. No board access was performed; the owner-supplied inventory is recorded above. Runtime logs, training data, reference images, and known-good output traces were not supplied.

Claims are separated into documentation statements, source-confirmed behavior, partial behavior, missing references, and questions requiring owner input or hardware evidence. Documentation-reported throughput and accuracy are not independently verified by this audit. See [Stage 1 verification report](13_STAGE_1_VERIFICATION_REPORT.md) for the F-001/F-009 disposition and exact source commit of that verification.

## Stage 1 outputs

The documents in this directory form the Stage 1 record. The findings register and qualification checklist are cumulative and should be appended to by later authorized audit stages. Stage 1 does not authorize remediation, optimization, runtime testing, model conversion, deployment changes, or subsequent stages.

## Stage 2 source checkpoint

Stage 2 static review is tied to integrated source commit `43f768ba86255f315b117c96c3c5fe4fe0db2cbb` on `production-readiness-audit`. At preflight the worktree was clean, the branch matched its local `origin/production-readiness-audit`, and it was two commits ahead of and zero behind local `origin/main`; the owner reported completing the remote fetch/synchronization checkpoint. No fetch or integration was performed. Between the original baseline and this checkpoint the upstream change added the owner-confirmed post-packing sample video and a README reference; no application source, dependency, or model changes were found. See `24_STAGE_2_COMPLETION_REPORT.md` for the Stage 2 audit boundary and findings impact.
