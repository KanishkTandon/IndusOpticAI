# Reference asset inventory

**Source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. Sizes, hashes and tracking were inspected without decoding video, loading a model or running inference.

| Artifact | Current evidence | Qualification value / gap |
|---|---|---|
| `sample/sample_h264.mp4` | Git-tracked; 32,326,337 bytes; SHA-256 `7ef3d6ff57b5bd4fe2e25f1bf11972b6164f3a22b04eb55738e6855d374dd94d`; owner confirms post-packing footage. README describes 48s, nine bags, 30 packets each. | Useful offline post-pack input candidate. No frame timestamps, per-bag identity annotations or expected result file, so README claim is not ground truth. |
| `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn` | Git-tracked; 2,341,454 bytes; SHA-256 `5a4f5fae3e86e7aecd2ae5089771ffb0cace86a0a100a09aef2b75e04ef70714`. | Target artifact exists; filename documents claimed architecture/shape/quantization intent but binary metadata/provenance is unavailable. |
| PC inference model | No OpenVINO XML/sidecar or matching checkpoint tracked. | PC runtime cannot do meaningful model-backed functional comparison from this checkout (F-007). |
| Pre-pack reference footage | Owner says it is available, not confirmed in repository. | Needed to validate mechanical group geometry, DCD association and pre-pack decisions (F-019). |

## Required asset handoff

Provide approved pre-pack and post-pack clips, hashes/codec/resolution/frame rate, unit IDs, frame-level entry/full/exit labels, packet ground-truth count, expected classification and timestamped trigger edges. Provide PC model from the same checkpoint as production RKNN, source checkpoint/hash, training revision, calibration set manifest/hashes, export and conversion commands/logs, tool versions, RKNN metadata (input/output names, layout, dtype, scale/zero point), and model release record. Provide existing accuracy/performance logs with device/model/video identities and measurement definitions.

## Sufficiency judgment

Current assets are sufficient for future controlled offline video acquisition and for target model artifact identification, but insufficient for controlled accuracy qualification or PC-versus-RK parity: labels, pre-pack clip, matching PC model and reproducible model lineage are absent. RK3566 NPU and I/O qualification will additionally require physical board access. F-002 is resolved by the integrated sample; F-007 and F-019 remain open.
