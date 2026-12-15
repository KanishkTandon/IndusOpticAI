# Common runtime and application reuse assessment

**Original Stage 2 source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. Round 2 compliance review used integrated HEAD `6f5e1ae77060d5751003431581180a2eed2f122c`.

## Reusable components already present

`packet_counter/counter.py` contains generic-ish spatial grouping, IoU track association, voting and verdict helpers, but their current semantics encode a vertical-gap post-pack bag. `rk_count.py` provides board acquisition, preprocessing, inference orchestration, events and CSV output. `packet_counter/rk_yolox.py` provides a YOLOX/RKNN-specific decode adapter. `packet_counter/rs232.py` provides a concrete serial-control-line output and input helper. UI/server and systemd packaging provide a basic operator surface and startup. These are useful foundations, not yet a stable configurable runtime: model, mode, counts and tuneable values are mixed across defaults, CLI/UI, file naming and code paths.

## Minimum stable boundaries

1. **Acquisition → inference:** timestamped frame record with sequence, dimensions, pixel format, source identity and freshness; explicit ownership and drop/backpressure behavior.
2. **Inference → model adapter:** backend invocation returns raw tensors plus model identity/contract; backend-specific loading remains isolated.
3. **Adapter → processing:** normalized detections (coordinates, class, confidence, frame ID) with model-specific decode/NMS outside business processing. Do not assume tensor contracts are universal.
4. **Processing → trigger/finalizer:** mode-specific processor owns unit identity and evidence accumulation; trigger events are independent inputs, and a finalizer guarantees at-most-once decision per identified unit under a documented lifecycle.
5. **Decision → output:** immutable decision ID/status/count plus asynchronous output acknowledgment, health and fault. Business verdict is distinct from electrical success.
6. **Configuration → runtime:** validated profile selects one model/backend, mode/product, camera/preprocess/ROI, processing parameters, trigger and output. Unsupported combinations fail before opening hardware.

## Shared versus mode-specific behavior

Potentially shared: frame acquisition, crop/resize primitives, backend lifecycle, generic detector record, basic box association utilities, event/log formats, serial transport lifecycle, status/health and deployment. Keep model output parsing in model-specific adapters. Keep post-pack bag grouping and pre-pack mechanically separated batch association as separate processors unless data proves identical geometry/decision semantics. Sugar-bag crossing could reuse acquisition/detection/tracking/trigger/output but needs its own crossing direction/line policy. Truck-loading box counting could reuse those runtime services but needs its own scene/unit/decision policy. These examples do not approve new profiles.

## Practical proposal

Favor a small configuration file and explicit Python interfaces over dynamic plugins or a universal business-rule language. Parameterize current post-pack implementation and preserve it as the first profile. Add pre-pack processor and DCD trigger only after event semantics and footage are approved. Keep single service/application deployment. Add contracts and fixtures before extracting shared modules; do not rewrite functioning code solely for symmetry. The decision/output boundary should permit a future asynchronous MQTT event observer, but current deployment remains standalone and has no transport or queue. Configuration/processor seam is required (F-014); exact boundaries are design proposals for owner review.

## Round 2 requirement delta

D01/D02 make the decision/output boundary an approved operational requirement: business decision, correlated output request, bounded queue acceptance and asynchronous operation result/expiry/cancellation remain separate. Health exposes worker and serial availability. Preserve current multiprocessing while adding structured failure and bounded peer joins (D03). Full restart begins a fresh session without stale tracker restoration (D04). Operational log/CSV cleanup follows D05. Pre/post mode and virtual/DCD trigger selection remain configuration concerns with supported combinations validated before hardware opens. MQTT remains deferred and must not become a current-release dependency.
