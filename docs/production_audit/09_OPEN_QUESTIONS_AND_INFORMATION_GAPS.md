# Open questions and information gaps

These questions require owner answers, external artifacts, or later controlled validation. They are not approved requirements or presumed defects.

## Product and process

1. Is the approved product scope outer bags only, or should the experimental tray line be included in future qualification?
2. Is expected count always 30, and is the “3 columns × 10 rows” arrangement relevant to acceptance or only descriptive?
3. What are the supported conveyor speed range, camera position/resolution/frame rate, lighting, packet/bag variation and operating environment?
4. What are acceptable miss, false reject, `CHECK`, count-latency and lost/duplicate-bag rates? What is the safe action on uncertainty or application failure?
5. Should count/result state survive restart, and is there a required operator correction/reset, shift totals, traceability or retention policy?

## Baseline, deployment and ownership

6. Why is the checked-out branch `production-readiness-audit` while the supplied original branch is `main`? Both refs currently point to baseline, but confirm the authoritative release branch/tag.
7. What NPU driver, `librknnrt.so`, RKNN Lite wheel, OpenCV/PyAV package versions and Node build are installed on the supplied target? Which interpreter does `indusoptic-ui.service` actually invoke?
8. Is `/root/packetcounter` the actual installation root? What is the deployed app commit, and does the actual unit match the tracked file?
9. What is the service process user and effective device access? Supplied inventory reports `/dev/ttyUSB0` and a persistent PL2303 symlink owned by `root:dialout`; confirm the application process can use that device.
10. Is the unauthenticated HTTP UI intentionally LAN-only? What firewall, VLAN, proxy, TLS or access restrictions exist outside this repository?
11. How are board updates, backups, rollback, dependencies and model replacement performed? How are uploads/results retained and removed?

## Model and qualification evidence

12. Can the owner provide the production model's source checkpoint/hash, exact training code revision, dataset and calibration manifest/hashes, export and converter commands, toolkit/compiler versions, RKNN logs, and a signed/approved release record?
13. What are the actual RKNN input/output names, dimensions, layouts, dtypes, quantization scales/zero points, and output ordering? Does output count correspond to the filename's `one` suffix?
14. Which precise labeled video and frame-level expected output support README metrics (model accuracy, nine-bag run, 61 fps and 19.7 ms)? Where are the raw logs and fixture outputs?
15. What are the production RKNN input/output names, dimensions, layouts, dtypes, quantization scales/zero points, and output ordering? Source arithmetic is reconciled in the verification report; the binary contract still needs independent evidence.
16. What threshold, bag gap/edge and vote settings were approved, and how should these vary by product or camera configuration?

## Input, external devices and behavior

17. Where are the sample videos and production reference videos supplied? Are any considered controlled test assets?
18. Which production input modes are supported: USB camera, RTSP, HTTP, RTMP, local file? Which codecs, color formats, resolutions and network timeout/reconnect behavior are expected?
19. Confirm the actual USB serial adapter model, DB9/control-line wiring, relay polarity, pulse width/gap, safe idle state and required signal behavior on shutdown/unplug.
20. Are serial pulse failures allowed to continue counting, and must a missed pulse be retried, alarmed, or interlocked? Current source logs errors and proceeds.
21. Should a stream timeout terminate a run as README states, or reconnect automatically? How should partial bags be finalized during stop or source loss?

## Dependencies and training

22. Should PC functional verification use the isolated Python 3.12 Linux x86_64 environment in the runtime plan, and does the team require any additional PC-only packages beyond `requirements-pc.txt` plus optional FFmpeg?
23. Which workflows must be reproducible: PC inference, YOLOX training, older RF-DETR training, model conversion, tray experiments, or only board runtime?
24. Where are third-party YOLOX source and pretrained weights maintained, and what exact commit/license/provenance applies?
25. Are there clean, architecture-specific wheel bundles and SBOM/license records for offline board installation? Which system libraries must be provisioned with them?

## Hardware validation deferred

No SSH, board login, camera/stream test, NPU initialization, performance benchmark, serial line test, live UI request, service inspection on target, or deployment modification was performed. Owner-supplied board inventory is available, but detailed runtime and deployment evidence remains outstanding. PC/hardware test datasets are also unavailable in tracked files.
