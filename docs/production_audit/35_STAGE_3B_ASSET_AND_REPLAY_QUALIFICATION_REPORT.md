# Stage 3B asset and replay qualification report

Assets were inspected without inference or modification at source checkpoint `037d0e6d0fe88b3e7542e961031722e54f61276b`.

| Asset | Size | SHA-256 | Git status | Evidence / qualification state |
|---|---:|---|---|---|
| `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn` | 2,341,454 bytes | `5a4f5fae3e86e7aecd2ae5089771ffb0cace86a0a100a09aef2b75e04ef70714` | Tracked | Available. Production model provenance, compatible source checkpoint, calibration and tensor contract are not established; not run on PC. |
| `sample/sample_h264.mp4` | 32,326,337 bytes | `7ef3d6ff57b5bd4fe2e25f1bf11972b6164f3a22b04eb55738e6855d374dd94d` | Tracked | Owner-confirmed post-packing footage. ffprobe: H.264 High, 720x1280, yuv420p, nominal 30/1 fps, average 21540/719 fps, 47.9 s. No independent ground truth. |
| `tests/data/sample_boxes.npz` | 910,446 bytes | `20da2b4f43be773be14a618ca02e4b1a97108eb859dbded9789d17742e87d1ee` | Tracked | `np.load(..., allow_pickle=False)` succeeds. Keys encode `f0`…`f1435`; `n=1436`, `fps=29.958275`; per-frame boxes are numeric float32 arrays. Test documentation attributes boxes to the production RK model on the sample, but capture/configuration provenance and model hash are absent. |

The file search under `models`, `sample` and `tests/data` found no ONNX, OpenVINO XML, PyTorch checkpoint, other RKNN, pre-packing video, or labeled ground-truth file beyond the assets listed above. The sample fixture is suitable for deterministic downstream counting replay without inference; it is not sufficient for end-to-end detector or accuracy qualification.

The developer counting test loads the fixture with NumPy's default safe `allow_pickle=False`. It replays the recorded sequence, drops every second/every third frame, hides detections, splits/touches groups, exercises four close-camera variants and repeats loops for state growth. All nine test methods passed. No model was loaded and no inference was executed. Logs and timings are retained in `tests/qualification/evidence/`.

## Stage 3B evidence still required

- Pre-packing footage with batch IDs and synchronized sensor edge/event annotation.
- Unit-level expected quantity and physical inspection-unit identity ground truth for pre- and post-pack, including entry/exit, occlusion, stop, allowed overlap and printed-wrapper cases.
- PC-compatible inference model with preprocessing/output contract and provenance matching the RKNN model.
- Production RKNN source checkpoint, training/calibration data identity, converter/runtime versions, conversion command/log and tensor metadata.
- Approved accuracy thresholds and controlled repeat protocol.

Asset presence, compatibility, provenance and qualification are separate. The RKNN asset is available but was not qualified. The video is readable metadata-wise but its inference/application compatibility has not been exercised. The NPZ is compatible with the downstream fixture tests, not established as a reproducible source artifact.
