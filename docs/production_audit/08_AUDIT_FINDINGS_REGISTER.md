# Audit findings register

This register is cumulative across audit stages. Append new IDs in sequence; retain original IDs and status history. Severity is preliminary: Critical / High / Medium / Low / Info. Evidence classifications indicate evidence maturity; disposition indicates whether an item remains active. The Stage 1 verification disposition is tied to source commit `6385765600fcd1f611237db8205eed8ae8feab44`.

| ID | Title | Category | Severity | Evidence status / disposition | Hardware needed? |
|---|---|---|---|---|---|
| F-001 | RK YOLOX class confidence/objectness expression | Inference correctness | High (initial) | `REJECTED_FALSE_POSITIVE` | No; algebraic equivalence established statically. |
| F-002 | Default/sample input assets referenced by application are absent from tracked repository | Packaging / startup | Medium | `CONFIRMED_STATIC` | No; board may separately provide ignored assets. |
| F-003 | Production RKNN model lacks a reproducible conversion and tensor metadata record | Model provenance | High | `INFORMATION_GAP` | Not for provenance gap; yes for runtime qualification. |
| F-004 | Effective application interpreter and installed RKNN/runtime stack are unverified | Runtime compatibility | Medium | `INFORMATION_GAP` | Yes for target NPU/runtime qualification. |
| F-005 | Dependency manifests omit direct imports or rely on external environment content | Dependencies / reproducibility | Medium | `CONFIRMED_STATIC` | No. |
| F-006 | README performance, accuracy and RS232 claims are not tied to current target evidence | Operations / evidence | Medium | `INFORMATION_GAP` | Yes for board performance, camera and serial behavior. |
| F-007 | PC execution path is not asset-complete and cannot serve as a tracked reference baseline | PC/RK qualification | Low | `CONFIRMED_STATIC` | No. |
| F-008 | RS232 electrical behavior is not qualified on the production wiring | Hardware integration | Medium | `HARDWARE_VALIDATION_REQUIRED` | Yes. |
| F-009 | Field effect of the RK score expression discrepancy | Inference qualification | High (initial) | `CLOSED` | No; closed as dependent on rejected F-001. |
| F-010 | RK benchmark mishandles exported one/three-output raw YOLOX layouts and rectangular production filename | Qualification utility | Medium | `CONFIRMED_STATIC` | Not for source mismatch; useful to validate actual output format. |

## F-001 — RK YOLOX class confidence/objectness expression

- **Category / initial severity / disposition:** Inference correctness / High / `REJECTED_FALSE_POSITIVE`.
- **Initial Stage 1 record:** Incorrectly interpreted `sigmoid(obj) / (1 + exp(-class))` as objectness probability times one minus class probability.
- **Verification evidence:** `packet_counter/rk_yolox.py:116-132` documents objectness/class channels as logits and computes `sigmoid(obj_logit) / (1 + exp(-max(class_logits)))`. `training/yolox/export_yolox.py:41-57,87-101` constructs split, level and one-tensor heads from raw regression/objectness/class prediction convolutions; comments explicitly call objectness/class outputs logits and say sigmoid runs on CPU. `packet_counter/detector.py:85-86,112-125` documents the OpenVINO YOLOX output as probabilities and multiplies them. `rknn_bench.py:137-152` applies sigmoid to split logits then multiplies probability channels.
- **Mathematical verification:** `sigmoid(o) / (1 + exp(-c)) = [1/(1+exp(-o))] × [1/(1+exp(-c))] = sigmoid(o) × sigmoid(c)`. Since sigmoid is monotonic, `sigmoid(max(c_i)) = max(sigmoid(c_i))`; max reduction also agrees. For the one-class production experiment, the reduction is over one class. The expressions are mathematically equivalent, except for floating-point rounding.
- **Selection behavior:** The preceding filter `obj_logit > logit(threshold)` is a candidate prefilter: with class probability at most 1, a product score cannot exceed threshold when objectness probability is at or below threshold. The final score threshold is applied afterward.
- **Disposition:** No defect is supported by the disputed expression. Keep the original ID and history as rejected; no decoder source modification.
- **Hardware:** Not needed for this algebra/source conclusion. Actual binary output values and end-to-end parity remain unverified independently.

## F-002 — Default/sample input assets absent

- **Category / severity / status:** Packaging / startup / Medium / `CONFIRMED_STATIC`.
- **Evidence:** `.gitignore:1-17` excludes sample and media files. No sample files appear in the 60 tracked paths. `rk_count.py:306` defaults to `sample/sample_h264.mp4`; `ui/server.js:21,89-92` expects the same; `run_counter.bat` and `benchmark.py` refer to `sample/sample.mp4`. README says sample video is built-in (`README.md:61-63,109-113`).
- **Observed behavior:** This checkout cannot provide those documented sample paths from tracked content. The UI checks for sample existence and returns an error; direct default application invocation attempts the absent path.
- **Potential consequence:** Fresh checkout demonstration/default execution and documented sample benchmarks are unavailable unless deployment supplies ignored files separately.
- **Required follow-up:** Confirm the intended media distribution/provisioning path and whether sample assets are required in release packaging.
- **Hardware:** No.

## F-003 — Production model lacks reproducible conversion and tensor metadata

- **Category / severity / status:** Model provenance / High / `INFORMATION_GAP`.
- **Evidence:** `README.md:107-133` labels the model production and reports input/quantization/performance; `training/yolox/convert_rknn_yolox.py` accepts external ONNX/calibration images and exports RKNN; `.gitignore:8-15,18-24` excludes checkpoints, datasets, conversion assets and third-party YOLOX. Tracked inventory contains only the binary. No model sidecar or manifest is tracked.
- **Observed behavior:** The binary has a digest recorded in this audit, but repository evidence does not tie it to an exact source checkpoint, dataset/calibration set, converter invocation/version, output tensor metadata, or reference vectors. The decoder derives input dimensions from its filename and assumes a YOLOX output contract.
- **Potential consequence:** Independent rebuild, change impact analysis, model/runtime compatibility qualification and regression comparison cannot be reproduced from this checkout alone.
- **Required follow-up:** Obtain the model release record and exact source/export/calibration/quantization artifacts and logs; capture the actual RKNN tensor contract.
- **Hardware:** Needed for board/runtime qualification; not for identifying missing repository evidence.

## F-004 — Effective application interpreter and runtime stack are unverified

- **Category / severity / status:** Runtime compatibility / Medium / `INFORMATION_GAP`.
- **Evidence:** `requirements-board.txt:1-8` describes Python 3.12, aarch64, Ubuntu 24.04 and RKNN Lite 2.5.0. Owner-supplied inventory confirms Armbian Noble with Ubuntu 24.04 LTS base, kernel `6.1.115-vendor-rk35xx`, aarch64 and system Python 3.12.3. The service's effective interpreter, installed modules, native `librknnrt.so` and driver pairing have not been verified.
- **Observed behavior:** The supplied OS base and system Python version are consistent with the broad manifest expectations. They do not establish which interpreter/packages the service uses or whether Lite/runtime/driver ABI works on the running target.
- **Potential consequence:** Application startup, native extension loading, video support and NPU initialization remain unqualified.
- **Required follow-up:** Obtain the board runtime installation procedure and versions of the actual service executable/interpreter, Python packages, RKNN Lite, `librknnrt.so` and kernel driver.
- **Hardware:** Yes for target NPU/runtime qualification; owner-provided installation inventory can close some static gaps.

## F-005 — Dependency manifests omit direct imports / external environment inputs

- **Category / severity / status:** Dependencies / Medium / `CONFIRMED_STATIC`.
- **Evidence:** `training/tools/build_dataset.py:11` imports `PIL.Image`; `training/tools/autolabel.py:10-14` imports Torch, torchvision, PIL and Transformers; `training/tray_test/strip.py:2` imports PIL. None of the four manifests directly declares Pillow. `requirements-training.txt:2-6` says Torch/torchvision and YOLOX source/weights are supplied separately. Optional RF-DETR dependencies are comments in `requirements-pc.txt:5-7`; `training/train.py:12` and RF-DETR export tools import `rfdetr`.
- **Observed behavior:** Several training utilities depend on packages or source trees delivered outside the declared requirements set. Some may arrive transitively, but that is not explicit/reproducible manifest evidence.
- **Potential consequence:** A clean environment built solely from a requirements file may not support all scripts attributed to it.
- **Required follow-up:** Define supported workflows and a complete, versioned dependency specification for each, including external source revisions and native/system prerequisites.
- **Hardware:** No.

## F-006 — README claims are not tied to current target evidence

- **Category / severity / status:** Operations / Medium / `INFORMATION_GAP`.
- **Evidence:** README reports 61 fps/20 ms and accuracy at lines 25-26 and 124-133 and describes RS232 wiring at lines 44-55. Owner-supplied inventory identifies the target board and reports the UI service active and port 8080 listening, but no raw benchmark artifacts, video fixtures, service logs, or electrical test evidence was supplied.
- **Observed behavior:** Board identity/OS family and service/UI state have owner-supplied evidence; historical performance, accuracy and actual actuator response are still unverified. Ubuntu 24.04 base userspace versus Armbian Noble is not an established incompatibility.
- **Potential consequence:** Throughput, counting accuracy and light signaling should not be accepted from README values alone.
- **Required follow-up:** Obtain qualification records and repeat controlled board testing on approved footage and wiring when authorized.
- **Hardware:** Yes for performance, camera and serial behavior.

## F-007 — PC reference path is not asset-complete

- **Category / severity / status:** PC/RK qualification / Low / `CONFIRMED_STATIC`.
- **Evidence:** `count_packets.py:47-55,69-78` requires OpenVINO IR by default or an optional PyTorch checkpoint; defaults point under `models/openvino` and `models/pytorch`. Those artifacts are ignored and absent; only RKNN is tracked.
- **Observed behavior:** The repo contains PC detector code but not the default model files needed to run its principal path.
- **Potential consequence:** It cannot serve as a reproducible out-of-the-box PC baseline for validating RK output from this checkout.
- **Required follow-up:** If PC comparison is a qualification requirement, identify a versioned reference model and matching data/outputs.
- **Hardware:** No.

## F-008 — RS232 behavior is not qualified on production wiring

- **Category / severity / status:** Hardware integration / Medium / `HARDWARE_VALIDATION_REQUIRED`.
- **Evidence:** `packet_counter/rs232.py:37-58,66-88,109-161` implements DTR/RTS outputs, idle states, pulse thread and reconnect-on-later-send behavior. README `:44-55` describes the PL2303 wiring. Owner-supplied inventory confirms a PL2303 adapter, driver, device paths and ownership, but no electrical capture or output test evidence was supplied.
- **Observed behavior:** Source defines requested control-line behavior, but does not prove adapter polarity, relay response, pin mapping, pulse width at the load, or safe state during unplug/process termination on actual wiring.
- **Potential consequence:** Incorrect or lost hardware signals could produce missing or wrong light indications.
- **Required follow-up:** Validate idle/active levels, pulse durations/gaps, both outputs, unplug/reconnect and shutdown behavior on the approved isolated setup and record evidence.
- **Hardware:** Yes.

## F-009 — Field effect of RK score expression discrepancy

- **Category / initial severity / disposition:** Inference qualification / High / `CLOSED`.
- **Evidence:** F-009 was created solely as follow-up to the incorrect interpretation in F-001. The expression is algebraically equivalent to multiplication of objectness and class probabilities.
- **Disposition:** Close F-009; it does not identify an independent suspected defect. General model/runtime parity remains a production qualification item, not a residual F-009 finding.
- **Hardware:** No for closure of this finding.

## F-010 — RK benchmark does not correctly cover exported one/three-output raw YOLOX models

- **Category / severity / status:** Qualification utility / Medium / `CONFIRMED_STATIC`.
- **Evidence:** `training/yolox/export_yolox.py:41-57,87-101,118-126` defines raw-logit split, per-level and flattened one-output exports. `training/yolox/convert_rknn_yolox.py:61-79` accepts `_one`, `_level` and `_split` variants. `rknn_bench.py:137-152` applies sigmoid only when `len(outs)==9`; other output lists fall through to `outs[0]` and multiply channels without sigmoid. Thus three-output models discard two levels and one-output raw logits are treated as probability-valued channels. In addition, `rknn_bench.py:36-40,105-121` parses a single integer resolution and builds square grids, while the tracked production filename contains `416x256` and the board decoder handles H×W dimensions.
- **Observed behavior:** The benchmark's output and input handling do not match the export contracts for the one/three-output formats or the rectangular production input.
- **Potential consequence:** Benchmark construction, output decoding and accuracy/performance evidence for these formats may fail or be invalid. This affects the benchmark utility, not the production `rk_count.py` decoder.
- **Required follow-up:** If `rknn_bench.py` is used later, validate supported models/output layouts against a controlled artifact before accepting metrics. No source change is made in this verification stage.
- **Hardware:** Not needed to establish the source mismatch; useful to validate the actual runtime output format.
