# Open questions and information gaps

These questions require owner answers, external artifacts, or later controlled validation. D01–D05 are resolved as approved requirements in `40_OWNER_APPROVED_PRODUCT_DECISIONS.md`; remaining questions concern installation-specific values or evidence, not those decisions themselves.

## Product and process

1. Confirm per-installation product/mode and expected quantity values, including which packet appearances/counts must be qualified. Owner-approved immediate scope is biscuit quantity verification in one selected pre-pack or post-pack mode; examples include expected counts 24 or 30.
2. What are acceptable miss, false reject, uncertain/reject and duplicate/missed-unit rates? What is the safe action on uncertainty or application failure?
3. Confirm process/camera operating envelope and image geometry for each mode: conveyor speeds, field of view, frame rate, lighting, allowed packet orientation/overlap and how physical tray/bar batch separators appear. Supplied pre-pack speeds are approximately 16–20 m/min; post-pack is approximately 20 bags/min.
4. What is the identity/finalization policy after source loss, stop/restart or conveyor reversal? Are operator correction/reset, shift totals or persistent decisions required beyond the current minimal scope?
5. Confirm the <50 ms target boundary: DCD electrical edge to electrical output, or another boundary; percentile/max and load conditions.

## Baseline, deployment and ownership

6. Stage 2 source checkpoint was `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. Stage 3A audited integrated source checkpoint `037d0e6d0fe88b3e7542e961031722e54f61276b` on `production-baseline-testing`; local origin comparison was 4 ahead / 0 behind `origin/dev`. Before each future source package, confirm the current branch, HEAD, remote divergence and developer-active files.
7. Owner inventory confirms KICKPI QHZIW TX6S/RK3566, Armbian Noble/Ubuntu 24.04 userspace, vendor kernel 6.1.115, arm64, system Python 3.12.3, active UI service, port 8080, and PL2303 on `/dev/ttyUSB0` with by-id path and root:dialout. What NPU driver, `librknnrt.so`, RKNN Lite, OpenCV/PyAV and Node versions are installed, and which interpreter does the deployed service actually invoke?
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

17. The tracked `sample/sample_h264.mp4` is owner-confirmed post-pack footage (hash/size in `22_REFERENCE_ASSET_INVENTORY.md`); where is the promised pre-pack footage, and which clips are controlled test assets? Provide expected labels and unit identities for both modes.
18. Which production input modes are supported: USB camera, RTSP, HTTP, RTMP, local file? Which codecs, color formats, resolutions and network timeout/reconnect behavior are expected?
19. Confirm the actual USB serial adapter model, DB9/control-line wiring, relay polarity, pulse width/gap, safe idle state and required signal behavior on shutdown/unplug.
20. Define serial failure operation: continue vision, inhibit decisions, alarm/interlock, retry or drop? What is the fault indication mechanism? Do not assume virtual trigger fallback or delayed signal replay.
21. For DCD sensor, specify placement, beam interruption patterns, electrical polarity, event edge, debounce and how sensor events bind to batches/bags. Do not assume each interruption equals a complete batch.
22. Should stream timeout terminate a run or reconnect? How are partial units finalized on stop/source loss? What behavior is required for temporary conveyor stoppage and exceptional reversal?

## Dependencies and training

23. Owner reports the authorized `.venv/` has Python 3.12.13, NumPy 2.5.5, OpenCV 5.1.0.95, OpenVINO 2026.5.1, FFmpeg 8.0.1, CPU/GPU devices and passing dependency consistency. Which workflows must be reproduced: PC inference, YOLOX training, conversion, or board runtime?
24. Where are third-party YOLOX source and pretrained weights maintained, and what exact commit/license/provenance applies?
25. Are there clean architecture-specific wheel bundles and SBOM/license records for offline board installation? Which system libraries must be provisioned?

## Product and architecture decisions

26. Which inspection-mode/trigger combinations are valid for release? The existing virtual exit trigger is implemented; DCD input is not consumed by the app.
27. Define how exactly-once final classification is reconciled across track fragmentation, multiple simultaneously visible units, temporary stops, restart and ambiguous identity.
28. Confirm whether current live UI result retention is acceptable for 24x7 use and the required CSV/log retention policy; historical analytics are not a current requirement.

## Stage 3A test and release decisions

29. Stage 3A 36-case catalogue was executed where safe; see the results matrix. U-001 remains blocked due module side effects. Approve any source fixes separately after concurrency checks.
30. Node.js 22.22.2 is available; UI mapping still lacks a safe test seam, so runtime version alone does not unblock U-001.
31. Confirm the deferred MQTT release boundary: event schema, delivery/retention expectations and server ownership belong to a future release design. Current release remains standalone, and no MQTT client, network queue or broker is in scope now.

## Hardware validation deferred

32. Define service-restart behavior for an in-flight inspection unit and pending output; integrated UI resumes saved stream options but does not restore tracker or decision state (F-021).
33. Approve pulse retry/expiry and stale FIFO policy separately for indicators/buzzer and any future reject actuator (F-012).
34. Define user-uploaded media retention separately from the approved seven-day/500 MB operational log and CSV policy (D05/F-020).

No SSH, board login, camera/stream test, NPU initialization, benchmark, physical serial test, live UI request, target service inspection or deployment modification was performed. Owner-supplied board inventory remains, but effective application interpreter/runtime and deployed commit remain unknown. The PC model, pre-pack video and labeled physical-unit ground truth are absent; the recorded detection fixture supports downstream replay only.
