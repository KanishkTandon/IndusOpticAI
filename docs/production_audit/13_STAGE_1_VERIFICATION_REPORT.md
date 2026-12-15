# Stage 1 verification report

## Verification identity

- **Source commit:** `6385765600fcd1f611237db8205eed8ae8feab44`.
- **Branch:** `production-readiness-audit`.
- **Baseline:** Original baseline preserved; `main` and the locally recorded `origin/main` also pointed to the same commit at inspection.
- **Divergence:** `git rev-list --left-right --count production-readiness-audit...origin/main` returned `0 0` before document updates. No fetch or integration operation was performed.
- **Worktree at start:** Prior Stage 1 `docs/` directory was untracked; tracked application files were unchanged.
- **Restrictions:** No board access, app execution, tests, package installation, environment recreation, source changes, commits or pushes.

## F-001 independent source and mathematical review

The Stage 1 report's defect interpretation was wrong. At `packet_counter/rk_yolox.py:125-132`, the decoder calculates:

```text
1 / (1 + exp(-obj_logit)) / (1 + exp(-max(class_logits)))
```

This is exactly `sigmoid(obj_logit) * sigmoid(max(class_logits))`, because division by `1 + exp(-class_logit)` is multiplication by its reciprocal, which is the class sigmoid. Sigmoid is monotonic, so sigmoid of the maximum class logit equals the maximum class sigmoid. The production experiment has one class.

Tensor semantics are supported by source, not by binary introspection: `SplitHead` in `training/yolox/export_yolox.py:41-57` returns raw output-convolution values and explicitly describes objectness/class channels as logits with no sigmoid in the graph. `LevelHead` and `OneHead` (`:87-101`) combine those same raw values into 3- and 1-output forms. `YOLOXDecoder.rows()` (`packet_counter/rk_yolox.py:116-123`) documents the combined channel contract as box offsets, objectness logit and class logits. The binary's exact RKNN output attrs/scales and runtime-returned dtype were not inspected.

The objectness logit prefilter at `rk_yolox.py:127` is a safe prefilter for a product score because class probability cannot exceed 1. The decoder then applies the score threshold and class maximum. The compared PC OpenVINO decoder receives already-decoded probability-valued objectness/classes (`packet_counter/detector.py:85-86,112-125`). The nine-output RK benchmark path applies sigmoid per tensor and multiplies (`rknn_bench.py:137-152`).

**Disposition:** F-001 remains in the cumulative register under its original ID, marked `REJECTED_FALSE_POSITIVE`. No decoder source was changed.

## F-009 reassessment

F-009 existed only to validate the alleged score discrepancy. Since F-001 is mathematically equivalent, no independent concern remains under F-009. It is marked `CLOSED`; model/runtime output parity remains a general future qualification item and is not carried as a suspected defect under this ID.

## Other source-confirmed decoder differences

- Production `YOLOXDecoder` supports one, three and nine output layouts and derives a rectangular H×W grid from the model name (`packet_counter/rk_yolox.py:29-37,94-123`). The production artifact is named with `416x256`.
- `rknn_bench.py` applies sigmoid in its nine-output branch, matching the production score math. Its non-nine branch takes only `outs[0]` and does not apply sigmoid. Repository export code makes the one- and three-output variants from raw logits (`training/yolox/export_yolox.py:41-57,87-101,118-126`), so these benchmark paths do not implement those raw output contracts. The benchmark's RK model helper parses a single integer dimension and its YOLOX grids are square (`rknn_bench.py:36-40,105-121`), unlike the production rectangular input. This is recorded separately as F-010 against the qualification utility only; it does not allege a production application defect.
- Box decoding in the production board path uses grid/stride offsets, clipped exponential widths/heights, letterbox-ratio reversal, NMS at the configured IoU, clipping and descending score ordering. PC YOLOX OpenVINO receives already-decoded boxes and performs its own NMS. These are distinct output contracts and need common fixtures for parity claims.

## Board inventory update

Owner-supplied inventory is recorded in the baseline and deployment documents: KICKPI QHZIW TX6S/RK3566; Armbian-unofficial 25.11.0-trunk noble with Ubuntu 24.04 LTS base; kernel `6.1.115-vendor-rk35xx`; aarch64; four Cortex-A55 cores up to 1.8 GHz; 3.8 GiB RAM; 1.9 GiB ZRAM; 29.1 GB storage with about 24 GB available; system Python 3.12.3; UI service reported active; port 8080 reported listening on all IPv4 interfaces; Prolific PL2303 with `pl2303`, `/dev/ttyUSB0`, persistent by-id path and `root:dialout` ownership.

The Armbian image uses Ubuntu 24.04 userspace, so the prior wording that suggested an Ubuntu 24.04 versus Armbian base-distribution mismatch has been removed. This inventory is supplied evidence, not direct board inspection. The effective app interpreter, installed packages, native RKNN runtime, actual service definition/process identity and deployed app commit remain open.

## Findings disposition

The register retains IDs F-001 through F-009 and adds F-010, supported by source inspection of the benchmark and repository export contracts.

| Disposition | Count |
|---|---:|
| Active findings | 8 |
| High active | 1 (F-003) |
| Medium active | 6 (F-002, F-004, F-005, F-006, F-008, F-010) |
| Low active | 1 (F-007) |
| Closed/rejected | 2 (F-001 rejected false positive; F-009 closed) |

## Local environment and handoff

The existing Python 3.14.4 `.venv/` is disposable and replacement with a Python 3.12 environment is owner-approved, but no environment action occurred. The minimal PC environment plan targets Linux x86_64 and the PC app's OpenVINO/NumPy/OpenCV imports; model and sample assets remain necessary for local functional execution. Training, RKNN conversion and board runtime remain separate environments.

The developer handoff document requests only missing coordination/artifacts: active branch/files, model provenance, matching PC model/checkpoint, controlled reference videos/results, deployed app commit, board runtime installation procedure, qualification raw evidence, and known/ongoing defects.

## Scope closure

The audit documents were updated and four requested documents were created. No application source or dependency manifest changed. No board access, package installation, app execution or tests were performed. Git remains uncommitted and no integration operation was performed. `git diff --check` and direct whitespace checks of audit Markdown are required at final verification.
