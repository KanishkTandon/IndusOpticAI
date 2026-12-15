# Stage 3B preliminary PC baseline report

## Disposition: blocked before application execution

At integrated checkpoint `037d0e6d0fe88b3e7542e961031722e54f61276b`, the ignored/hidden asset search under the relevant local asset directories found no PC-compatible OpenVINO IR (`.xml` plus weights), ONNX model or usable PyTorch checkpoint. The only model found was the tracked RK3566 `.rknn` binary. The local reference video is `sample/sample_h264.mp4`; it is post-packing but has no unit-level ground truth.

The PC application entrypoint was not executed because no compatible PC model is available. This avoids silently substituting an incompatible tensor contract. No model download, conversion, training, inference, benchmark or source modification was attempted. F-007 remains open.

The project `.venv` contains the authorized Python 3.12.13 / NumPy / OpenCV / OpenVINO environment. PyAV is absent, but it is not the reason the PC inference run is blocked; the missing compatible model is. The sample's downstream recorded detection fixture allowed Stage 3A counting qualification independent of PyAV and model availability.

To unblock controlled PC execution, supply a model tied to the RKNN checkpoint/provenance with an explicit preprocessing and output contract, plus labeled reference clips/results. After owner approval, use a dedicated temporary output path and bounded run, recording model/video hashes, command, configuration, throughput, CPU/RSS, decisions and errors. That activity is not included in this baseline.
