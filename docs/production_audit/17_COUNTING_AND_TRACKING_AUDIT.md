# Counting and tracking audit

**Source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. Static inspection only; no inference or video playback.

## Existing algorithm

`packet_counter/counter.py:38-52` sorts packet detections by vertical coordinate and starts a new bag group when the next top edge is more than configured `gap` from the cumulative bottom edge. Groups below `min_packets` are discarded. `:55-91` greedily associates group boxes using IoU >=0.3; unmatched tracks age and expire after `max_lost`. `BagCounter` sets `max_lost=int(fps//2)` (`:117-120`). `:143-157` forms one bounding box per group, considers a unit fully visible only when its vertical bounds are inside the configured edge margin, and records observed packet counts for full frames. Verdict uses modal count and vote agreement, returning CHECK when evidence is insufficient/ambiguous (`:94-106`). Live finalization waits `exit_frames=3` after the last full observation; fewer than `min_frames=3` observations yield CHECK (`:122-141`). A `decided` set prevents a second result for the same tracker ID (`:122-141`). Multiple group boxes are processed per frame.

## Correctness limits and risks

- Exactly-once is per transient tracker ID, not a persistent physical-unit identity. A track split/reacquisition can cause duplicate decisions; a merge or wrong association can corrupt identity. This is F-015, suspected and requires labeled footage.
- A group disappearing before sufficient full frames may be CHECK or may not produce a final result until track loss/EOF. Source loss and abrupt stop do not guarantee safe, authoritative finalization.
- Gap grouping is one-dimensional and pixel-valued, with a fixed minimum packet count and no ROI/product profile. It assumes vertical separation in image coordinates; calibrated geometry and robustness to rotation, perspective, overlap and clutter are unproven.
- Temporary stop leaves a visible full unit continuously refreshing `last_full`; it does not mature the exit-frame timer. No stop timeout or explicit stalled-conveyor finalization exists. This is a validation/design gap, not necessarily a defect if the unit remains visible until motion resumes.
- Frame drops change observation count and identity continuity. There are no capture timestamps in the counter contract; current timing is attached after read/preprocess. Missing/duplicate detector boxes directly perturb modal count; no spatial/temporal packet identity deduplication is present.
- UI and CSV decision identity uses the track ID; run-level reset occurs by constructing a new counter. No persistent counter or cross-run identity is evidenced.

## Mode-specific assessment

**Post-pack bags:** This is the existing algorithm's intended use. Its grouping/tracking/voting may be reusable if reference footage establishes a stable separating gap, full-view evidence, acceptable boundary handling, and no problematic overlap/occlusion. Partial entry/exit is partly addressed by the `full` gate, but units that are never fully observed lack sufficient count evidence and should become uncertain/reject under the approved policy. Multiple simultaneous bags are supported structurally but identity correctness is unqualified.

**Pre-pack batches:** Shared detector, generic box geometry and tracker utilities may be reusable. Current `group_into_bags` is not evidence of reliable mechanically separated batch grouping: its vertical pixel-gap rule may split one tray batch or join adjacent batches depending on image geometry. A pre-pack processor must use the known physical batch layout/separators and bind evidence to a sensor-associated batch event; do not segment arbitrary continuous packet flow. Accumulate evidence while the batch is visible, then finalize under explicit sensor semantics. Sensor interruption alone cannot be assumed to mean one complete batch. No pre-pack processor or trigger path is implemented.

## Qualification data required

Per-unit identity and expected packet count; timestamped entry/full/exit and sensor edges; good, short, over, printed/occluded, partial-view, gap, multiple-unit, temporary stop, dropped-frame and allowed movement/reversal cases. Measure per-unit miss, duplicate, wrong count, uncertain/reject, latency and identity continuity against owner-approved thresholds. Reference footage and annotations are currently insufficient (F-019).
