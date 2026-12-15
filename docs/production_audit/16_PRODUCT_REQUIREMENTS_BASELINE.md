# Stage 2 product requirements baseline

**Evidence checkpoint:** source commit `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; approved owner direction as supplied for Stage 2. This document separates approved requirements from design proposals and unresolved decisions.

## Confirmed immediate requirements

- Verify the packet quantity in each biscuit production unit; wrong and uncertain counts reject. Expected quantity is configurable (examples 24 or 30), and product appearance/count may vary.
- Support one configured installation mode: pre-packing batch inspection or post-packing outer-bag inspection. Live mode switching is not required.
- Exactly one final classification per physical inspection unit under approved conditions. Multiple units may be visible at once.
- Support live acquisition and recorded video for development/qualification. Production camera is overhead 4 MP CCTV. Operation is continuous 24x7.
- Counting accuracy is critical; numerical acceptance limits are TBD. Desired decision signaling latency is <50 ms; measurement boundary needs owner confirmation.
- Current signals are green/red indicators and buzzer. Pre-packing intended trigger is through-beam sensor on RS232 DB9 pin 1/DCD. DTR/RTS are outputs. Vision should continue through serial failure where possible, while trigger/signaling availability is reported separately.
- Pre-packing batches are mechanically separated by trays/bars with gaps; single layer; approximately 16–20 m/min. No automatic reject mechanism exists. Do not assume continuous flow or that one beam interruption identifies one complete batch.
- Post-packing units are larger finished bags at about 20/min, may be partially visible at image boundaries, multiple may be visible, and unacceptable overlap is physically prevented. Printed packaging may obscure packets. Post-pack is preferred only if counting proves reliable.
- Temporary stops are possible. Conveyor reversal is exceptional and policy TBD. Pre-packing does not prove final packaged quantity.
- Historical analytics, persistent counters, rejected image storage and long-term reporting are not current mandatory requirements.
- Current release remains standalone. MQTT event publishing to a customer analytics server is a future-release requirement only; publishing must be asynchronous/nonblocking relative to inspection, decisions and physical outputs. MQTT, broker, central server, buffering and analytics are explicitly deferred from current release.

## Reuse direction

Reusable runtime responsibilities should include acquisition/frame handling, backend invocation, model selection, model-specific adapter boundary, tracking/grouping utilities, decision triggering, external I/O, lifecycle/health, logging/diagnostics, configuration validation, operational UI and deployment. Product/mode-specific processing and decision policy should remain isolated. One installation selects one model. Future sugar-bag and truck-loading scenarios are architectural references only.

## Proposed design decisions for review

Use one small validated installation configuration and explicit supported-mode matrix; normalize backend output to a documented detection record while keeping model-specific decode in an adapter; keep `InspectionProcessor`, `DecisionTrigger`, `Decision`, and `OutputResult` boundaries explicit. Retain shared utilities only where their semantics match. Avoid databases, broker, microservices, dynamic plugins, universal rules and a full rewrite absent evidence.

## Owner decisions still open

Accuracy/false reject/uncertain thresholds; unit identity and exactly-once reconciliation after restart; sensor location, edge/polarity/debounce/event meaning; supported mode-trigger combinations; serial outage/degraded policy and fault annunciation; retry/drop/replay semantics; reversal behavior; end-to-end latency boundary and percentile; products and approved profile values; post-pack visibility/occlusion operating envelope; any required history/reset/retention beyond current scope.
