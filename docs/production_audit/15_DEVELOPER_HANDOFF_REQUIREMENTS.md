# Developer handoff requirements

Please provide the following information/artifacts so the audit can proceed without disturbing concurrent work. Existing repository behavior and the supplied board inventory are not repeated here.

## Priority handoff

1. **Concurrency and source of truth:** Current development branch/commit, files actively being modified, short description of ongoing work, and any files the audit should avoid. Confirm which branch/tag is the intended next source baseline. Current audit verification is tied to `6385765600fcd1f611237db8205eed8ae8feab44`.
2. **Deployed release identity:** Exact application commit/deployment revision running on the board, deployment directory, and a copy/hash of the actual `indusoptic-ui.service` and launch configuration. Owner inventory reports service active and port 8080 listening; deployed app commit and actual unit content remain unknown.
3. **Production model provenance:** RKNN model release record, source YOLOX checkpoint and hash, matching source code revision, export/conversion commands, exact toolkit/compiler/runtime versions, calibration dataset identity/hashes, conversion logs and output tensor metadata (names, shapes, layout, dtype and quantization attrs).
4. **Matching PC reference:** A PC inference model produced from the same source checkpoint (OpenVINO XML plus required sidecar metadata, or another agreed backend), with hashes and documented preprocessing/output contract.
5. **Controlled input and expected results:** Reference production videos/sample clips, their codec/resolution/frame-rate information, and expected per-bag labels/counts with timestamps. Include good, short, over, partial/edge, occlusion and stream-loss cases if available. Identify which footage is approved for audit use.
6. **Board runtime installation:** Exact procedure used to install Python wheels/native libraries, the effective interpreter path, installed package inventory, RKNN Lite version, `librknnrt.so` version/path, driver pairing, Node version/path, and device-permission setup. System Python 3.12.3 alone does not establish the service interpreter.
7. **Qualification evidence:** Original raw performance/accuracy reports behind README values, including test device identity, model hash, input video/dataset hash, command/configuration, logs, frame/bag outputs and measurement method.
8. **Known and active issues:** Current defect list, workarounds, known limitations, fixes in progress and recent changes affecting Stage 1 findings (especially model decoding, startup assets, runtime packaging, serial signaling, UI, or benchmark utilities).

## Transfer format

Prefer source commit IDs and artifact hashes alongside files. Keep reference videos and datasets in the approved secure location if they should not enter Git. Do not send credentials in repository documents; provide access through the team's approved secret-sharing process.
