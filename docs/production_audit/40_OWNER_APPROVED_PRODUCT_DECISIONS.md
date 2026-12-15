# Owner-approved product decisions

These decisions supersede earlier open questions where they conflict. They are approved requirements, not implementation claims. Source checkpoint reviewed for compliance: 6f5e1ae77060d5751003431581180a2eed2f122c.

| ID | Approved decision | Qualification notes / still open |
|---|---|---|
| D01 | Business inspection decision is independent of physical output delivery. Every decision has a unique identifier; output requests correlate to it and expose queue acceptance, operation completion/failure, expiry and cancellation. UI/reports distinguish these states. Software completion is not electrical verification. | Operation outcome must include uncertain/partial state; do not count cut/ambiguous operations as confirmed electrical actuation. |
| D02 | Vision continues during serial loss. Adapter rediscovery/reconnect is autonomous. Output queue is bounded; request validity deadlines are configurable per installation; expiry is checked before any transmission attempt; expired work is never replayed. Failed/expired/uncertain operations and serial health are exposed. Recovery cannot block vision. Do not blindly repeat a possibly partial actuation. | Exact deadline, queue size, retry cadence, safe line state and distinct indicator versus future actuator policy require installation approval. |
| D03 | Preserve current multiprocessing architecture. Reader, inference and postprocessor failures are structured and bounded; peers are explicitly terminated and joined; queues/shared memory are cleaned; exit/health semantics are consistent; shutdown is bounded. | No replacement framework absent demonstrated need. |
| D04 | Full application restart begins a new inspection session; do not restore stale tracker state. A partially processed unit remains uncertain until enough fresh evidence is collected. Qualify duplicate/missed physical-unit outcomes around restart. | Evidence threshold/decision timing at restart remains to be qualified against labeled footage and actual source behavior. No database/state architecture is approved. |
| D05 | Operational logs and inspection CSV files default to seven-day retention, combined budget 500 MB. Cleanup runs at startup and periodically, excludes active files, and never deletes reference video or model assets. | Upload retention is separate and unresolved. Disk-full behavior must be made visible without stopping vision. No persistent DB required. |

## Existing product scope carried forward

- Biscuit packet quantity inspection in configured post-pack or pre-pack mode; expected quantity configurable; uncertain/incorrect results reject.
- One selected model per installation; common acquisition/preprocessing/inference lifecycle, model-specific decode to normalized detections, mode-specific inspection logic, configurable trigger and independently handled outputs.
- Pre-pack batches remain mechanically separated by trays/bars or equivalent. Do not segment an arbitrary continuous stream. Through-beam sensor input uses approved serial interface, but edge semantics/electrical behavior require qualification.
- Sugar bag and truck-loading box scenarios remain reuse references only. MQTT publishing remains deferred; current release remains standalone and local decision/output work must not depend on future analytics transport.
- No microservices, mandatory broker/database, generic rules engine or elaborate plugin system.

## Decisions not supplied by D01–D05

Per-installation retry/validity timing and output safe state; supported pre/post mode-trigger combinations; sensor placement/polarity/debounce and batch association; accuracy thresholds; <50 ms measurement boundary; upload retention; reversal policy; fault annunciation and physical wiring acceptance remain owner/installation qualification inputs.
