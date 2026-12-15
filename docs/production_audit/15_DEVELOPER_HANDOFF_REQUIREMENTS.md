# Developer handoff requirements

Please provide the following information/artifacts so the audit can proceed without disturbing concurrent work. Existing repository behavior and the supplied board inventory are not repeated here.

## Priority handoff

1. **Concurrency and source of truth:** Current development branch/commit, files actively being modified, short description of ongoing work, and any files the audit should avoid. Confirm which branch/tag is the intended next source baseline. Stage 2 verification is tied to `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; the remote synchronization checkpoint was reported complete before audit.
2. **Deployed release identity:** Exact application commit/deployment revision running on the board, deployment directory, and a copy/hash of the actual `indusoptic-ui.service` and launch configuration. Owner inventory reports service active and port 8080 listening; deployed app commit and actual unit content remain unknown.
3. **Production model provenance:** RKNN model release record, source YOLOX checkpoint and hash, matching source code revision, export/conversion commands, exact toolkit/compiler/runtime versions, calibration dataset identity/hashes, conversion logs and output tensor metadata (names, shapes, layout, dtype and quantization attrs).
4. **Matching PC reference:** A PC inference model produced from the same source checkpoint as the RKNN model (OpenVINO XML plus required sidecar metadata, or another agreed backend), with hashes and documented preprocessing/output contract.
5. **Controlled input and expected results:** Pre-packing reference footage (post-packing `sample/sample_h264.mp4` is already tracked and owner-confirmed), clip metadata, and expected per-unit identities/counts/classifications with timestamps. Include good, short, over, partial/edge, occlusion, sensor-event and stream-loss cases if available. Identify approved audit assets.
6. **Board runtime installation:** Exact procedure used to install Python wheels/native libraries, the effective interpreter path, installed package inventory, RKNN Lite version, `librknnrt.so` version/path, driver pairing, Node version/path, and device-permission setup. System Python 3.12.3 alone does not establish the service interpreter.
7. **Qualification evidence:** Existing raw performance/accuracy reports behind README claims, including device identity, model/input hashes, command/configuration, logs, per-unit outputs and measurement boundary. Numerical acceptance criteria and <50 ms latency boundary also need owner approval.
8. **Known and active issues:** Current defect list, workarounds, known limitations and fixes in progress. Specifically confirm ongoing work on pipeline supervision, serial reliability, model decoding, configuration, UI and benchmark utility.
9. **Decision and sensor policy:** Confirm valid mode/trigger combinations; sensor placement, edge/polarity/debounce and sensor-to-unit association; serial failure indication and whether outputs are dropped, retried or interlocked; temporary stop/reversal behavior; no assumption of one beam interruption per batch.

## Transfer format

Prefer source commit IDs and artifact hashes alongside files. Keep reference videos and datasets in the approved secure location if they should not enter Git. Do not send credentials in repository documents; provide access through the team's approved secret-sharing process.
