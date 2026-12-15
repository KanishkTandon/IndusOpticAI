# Stage 1 completion report

## Scope completed

Completed repository discovery and as-is architecture reconstruction for baseline `6385765` (full commit `6385765600fcd1f611237db8205eed8ae8feab44`). The checked-out branch is `production-readiness-audit`; `main`, `origin/main`, and the baseline tag point to the same commit at inspection. The initial working tree was clean.

Static inspection accounted for all 60 tracked files across application, shared counter/detectors, UI, deployment, four dependency manifests, model artifact, benchmarks, training/conversion and tray experiment tools. The one tracked model is an RKNN binary of 2,341,454 bytes; its SHA-256 is recorded in the model inventory. `.venv/` exists locally but is ignored and was not used as runtime evidence.

## Reconstructed application

- **PC mode:** `count_packets.py` runs a PC detector (OpenVINO IR or optional RF-DETR PyTorch) over video/camera frames and writes optional annotated video plus CSV. Model assets are absent from the tracked checkout.
- **RK3566 mode:** `rk_count.py` overlaps a PyAV/OpenCV reader, RKNN Lite inference process and postprocess/count/pulse worker using shared memory and queues. The deployed detector path is YOLOX-Nano RKNN; postprocess writes CSV and can emit UI events/annotated frames.
- **UI mode:** Node's built-in HTTP server uploads/selects video or stream sources, starts/stops the RK app, and relays SSE, MJPEG and CSV. The systemd service starts this UI server as root under hardcoded `/root/packetcounter` paths.
- **Shared logic:** Both application runners use `packet_counter.counter` for vertical-gap bag grouping, greedy IoU tracking, full-view frame counts and modal/flicker voting. RS232 output is board-only. Training/export/benchmark code is separate from runtime entry points.

## Major audit observations

The PC and RK paths are not equivalent end-to-end. Their model backends, input layouts/dtypes, preprocessing, output decoding, live decision timing, hardware outputs and report formats differ. The initial Stage 1 score-expression finding F-001 was later independently verified as algebraically equivalent and is now `REJECTED_FALSE_POSITIVE`; dependent F-009 is closed. Verification also identified F-010 in the RK benchmark utility, distinct from the production decoder. The production model lacks a reproducible repository-linked training/conversion and tensor metadata record (F-003 High / `INFORMATION_GAP`). The default/sample assets are absent from tracked files (F-002 Medium / `CONFIRMED_STATIC`), and PC model references are also absent (F-007 Low / `CONFIRMED_STATIC`).

Four manifests describe separate PC, board, conversion and training stacks, but do not prove the effective board service interpreter/packages or Armbian-specific RKNN runtime compatibility. Owner-supplied board inventory confirms system Python 3.12.3 and Ubuntu 24.04 LTS base userspace; the effective app environment remains unknown (F-004). Some documented training paths rely on undeclared direct imports and externally supplied YOLOX/RF-DETR/Torch assets (F-005). README performance/accuracy and RS232 claims still need qualification evidence on the actual target (F-006/008).

## Restrictions and verification

No app, benchmark, test, install, model conversion/training, system change, network connection, SSH, or hardware test was performed. No commit was created. Application source and dependency/deployment files were not modified. The original Stage 1 pass created twelve audit documents; the verification pass added four and updated relevant cumulative records.

`git diff --check` completed with no whitespace errors. Final status was reviewed and contains only the permitted new audit documentation. The Stage 1 verification addendum in [13_STAGE_1_VERIFICATION_REPORT.md](13_STAGE_1_VERIFICATION_REPORT.md) records the later board inventory and corrects F-001/F-009 without changing this historical completion record. Stage 1 stops here; remediation, optimization, runtime testing and subsequent stages await explicit approval.

## Deliverables

See `00_AUDIT_BASELINE.md` through `10_PRODUCTION_QUALIFICATION_CHECKLIST.md`, the verification and planning documents `12`–`15`, and this completion report. The findings register and qualification checklist are intended to accumulate evidence and status in later authorized stages.
