# Stage 2 product requirements baseline

**Evidence checkpoint:** integrated source commit `6f5e1ae77060d5751003431581180a2eed2f122c` (developer source `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`). Stage 2 requirements and evidence remain historical; Round 2 decisions D01–D05 in `40_OWNER_APPROVED_PRODUCT_DECISIONS.md` are binding additions.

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

## Round 2 owner-approved operational requirements

- **D01:** Business inspection decisions remain independent of physical output delivery. Use unique decision IDs and correlated output requests; distinguish queue acceptance, operation completion/failure, expiry/cancellation and uncertainty. UI/reports must not call queued work completed or software operation electrically verified.
- **D02:** Keep vision running during serial unavailability; automatically rediscover/reconnect without a new event; use bounded output queues and configurable per-installation validity deadlines; reject expired work before transmission and never replay it; expose health and failed/expired/uncertain operations; do not blindly retry possible partial actuation. Exact deadlines and electrical safe states are installation-specific.
- **D03:** Preserve multiprocessing. Reader, inference and postprocessor failures require structured reporting, bounded detection/shutdown, explicit peer termination and joining, and reliable queue/shared-memory cleanup with consistent exit/health semantics.
- **D04:** A full restart starts a new inspection session. Do not restore stale tracker state. A partially processed unit remains uncertain until sufficient fresh evidence; qualify duplicate/missed decisions across restart boundaries. No database or persistent tracker-state architecture is required.
- **D05:** Operational logs and inspection CSVs default to seven-day retention and a combined 500 MB budget, cleaned at startup and periodically, excluding active files. Never auto-delete reference videos or models. User-uploaded media has a separate policy still to be defined.
