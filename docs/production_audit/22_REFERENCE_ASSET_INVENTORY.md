# Reference asset inventory

**Original inventory checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. **Reverified at integrated checkpoint:** `037d0e6d0fe88b3e7542e961031722e54f61276b`. Stage 3A verified sizes, hashes, tracking and video metadata without running inference.

| Artifact | Current evidence | Qualification value / gap |
|---|---|---|
| `sample/sample_h264.mp4` | Git-tracked; 32,326,337 bytes; SHA-256 `7ef3d6ff57b5bd4fe2e25f1bf11972b6164f3a22b04eb55738e6855d374dd94d`; owner confirms post-packing footage. README describes 48s, nine bags, 30 packets each. | Useful offline post-pack input candidate. No frame timestamps, per-bag identity annotations or expected result file, so README claim is not ground truth. |
| `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn` | Git-tracked; 2,341,454 bytes; SHA-256 `5a4f5fae3e86e7aecd2ae5089771ffb0cace86a0a100a09aef2b75e04ef70714`. | Target artifact exists; filename documents claimed architecture/shape/quantization intent but binary metadata/provenance is unavailable. |
| `tests/data/sample_boxes.npz` | Git-tracked; 910,446 bytes; SHA-256 `20da2b4f43be773be14a618ca02e4b1a97108eb859dbded9789d17742e87d1ee`. Safe NumPy load with `allow_pickle=False`; 1,436 numeric float32 frame-box arrays, metadata `fps=29.958275`. | Reusable downstream detection replay. Test docs say the boxes came from the RK model on sample video; capture settings/model hash are not recorded. Not model inference or ground-truth qualification. |
| Post-pack video metadata | `sample/sample_h264.mp4`: H.264 High, 720x1280, yuv420p, nominal 30 fps, 47.9 s (`ffprobe`). | Owner-confirmed post-pack input; no independent expected labels/physical IDs. |
| PC inference model | No OpenVINO XML/sidecar or matching checkpoint tracked. | PC runtime cannot do meaningful model-backed functional comparison from this checkout (F-007). |
| Pre-pack reference footage | Owner says it is available, not confirmed in repository. | Needed to validate mechanical group geometry, DCD association and pre-pack decisions (F-019). |

## Required asset handoff

Provide approved pre-pack and post-pack clips, hashes/codec/resolution/frame rate, unit IDs, frame-level entry/full/exit labels, packet ground-truth count, expected classification and timestamped trigger edges. Provide PC model from the same checkpoint as production RKNN, source checkpoint/hash, training revision, calibration set manifest/hashes, export and conversion commands/logs, tool versions, RKNN metadata (input/output names, layout, dtype, scale/zero point), and model release record. Provide existing accuracy/performance logs with device/model/video identities and measurement definitions.

## Integrated checkpoint search and sufficiency judgment

The complete hidden/ignored relevant asset search found no PC-compatible OpenVINO/ONNX/PyTorch model, pre-pack video or labeled ground truth beyond the assets above. The recorded detections permit downstream counting replay without a PC model. Assets remain insufficient for end-to-end detector/accuracy qualification or PC-versus-RK parity: pre-pack footage, unit identities/labels, matching PC model and reproducible model lineage are absent. RK3566 NPU, media and I/O qualification additionally require physical board access. F-002 remains resolved; F-007 and F-019 remain open. See `35_STAGE_3B_ASSET_AND_REPLAY_QUALIFICATION_REPORT.md` for the current evidence.
