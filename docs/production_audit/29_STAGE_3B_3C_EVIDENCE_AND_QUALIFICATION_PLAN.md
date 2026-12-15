# Stage 3B/3C evidence and qualification plan

Stage 3B and Stage 3C are separate evidence gates; neither blocks Stage 3A's model-free, hardware-independent software tests.

## Stage 3B — controlled video and model-based baseline

### Required before accuracy qualification

- Approved post-pack sample/reference footage plus pre-pack reference footage; record hashes, codec, dimensions, frame rate, camera geometry, lighting and conveyor conditions.
- Ground-truth table keyed by physical unit ID: expected quantity/class, frame timestamps for entry/full/exit, visibility/occlusion, adjacent-unit relations and any trigger event/edge. Include short/over/correct/uncertain cases, multiple units, temporary stop, allowed motion and stream-loss boundaries.
- PC inference model from the same source checkpoint as production RKNN, including sidecar/tensor and preprocessing contract; source checkpoint hash and model provenance.
- RKNN provenance: training/export/conversion revisions and commands, calibration data manifest/hashes, toolkit/compiler/runtime versions and conversion logs; binary tensor names/shapes/layout/dtype/quantization metadata.
- Existing accuracy/performance evidence and owner-approved numerical acceptance criteria. Define count miss, false reject, uncertain, duplicate/missed unit and latency metrics.

### Qualification sequence

1. Freeze/hashes for model, video, labels and configuration; establish expected results independently of application output.
2. Verify PC input preprocessing/model contract and capture per-frame detections without changing production thresholds.
3. Run deterministic labeled clips and compare per-unit classification, identity continuity, detection errors and vote evidence to truth. Include synthetic Stage 3A regressions separately.
4. Assess pre-pack grouping against the actual tray/bar separators and sensor-to-batch timeline; do not assume continuous-stream segmentation or one beam break per batch.
5. Assess post-pack partially visible bags, print occlusion, multiple units and overlap envelope. Determine whether existing processor meets acceptance before proposing algorithm changes.
6. Report confusion/error rates, `CHECK`/reject behavior, latency/resource metrics and failures; no acceptance thresholds are inferred by this plan.

### Current blockers

No tracked PC model or unit labels; pre-pack footage has not been integrated; RKNN build provenance and metadata are incomplete; numerical accuracy acceptance limits are owner decisions. Owner-confirmed post-pack `sample/sample_h264.mp4` is a candidate input only, not a labeled oracle. These gaps do not prevent Stage 3A.

## Stage 3C — physical RK3566 baseline

Requires available KICKPI QHZIW TX6S/RK3566, approved isolated electrical setup, access permission and exact deployed revision. First capture OS/kernel, effective service interpreter, packages, RKNN Lite/library/driver, actual unit/launcher, permissions, model/config hashes and service logs. Then verify NPU model load and tensor metadata against Stage 3B contract; camera source/codec/reconnect; full pipeline freshness and throughput; queue/resource behavior; temperature, memory/storage and 24x7 soak; service startup/recovery; and network/UI exposure under approved policy.

Serial/sensor qualification requires agreed DCD placement and edge/polarity/debounce/event meaning, valid mode-trigger combinations, output safe state, indicator/buzzer wiring and fault policy. Measure electrical line state and timing at the receiving load; exercise disconnect/reconnect during both active and quiet periods. Vision continuity and trigger/output authority must be reported separately. Use synchronized input/output capture to assess the owner-confirmed provisional <50 ms target after its measurement boundary is approved.

### Do not infer from software mocks

Mocks do not qualify RS232 electrical levels, PL2303 behavior, DCD capture latency, NPU/runtime compatibility, video decode on target, thermal behavior, throughput, production camera geometry or 24x7 stability. These are hardware-only evidence.
