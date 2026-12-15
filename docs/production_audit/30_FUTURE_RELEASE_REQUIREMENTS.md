# Future release requirements

## Deferred: central MQTT event publishing

The owner requires a future release to publish application events to a central customer server through MQTT for customer analytics. This is **not part of the current standalone release** and is not a current Stage 3A/3B/3C implementation task.

### Required future properties

- The local application remains authoritative for inspection, classification and physical output signaling.
- MQTT publishing is an asynchronous observer of the common decision/event boundary. Broker latency, backpressure, disconnection or publisher failure must not block frame acquisition, inference, local decision processing or DTR/RTS signaling.
- Future design should specify event schema/version, identity and timestamps, customer/server ownership, authentication/TLS, privacy, delivery guarantee, ordering, bounded buffering/drop policy, retention and health reporting before implementation.
- Installation can omit/disable the publisher without changing local inspection behavior.

### Explicitly excluded from current release

No MQTT client library, broker, central server, network buffering/queue, analytics database/dashboard, protocol implementation, credentials, deployment infrastructure or acceptance test is introduced now. The reusable runtime proposal reserves a nonblocking event/output boundary, but no transport-specific interface or schema is approved yet.

### Owner decisions for a future design stage

Define which events are publishable (per-unit decisions, health/fault, totals/config identity), identifiers and schema compatibility, delivery and outage behavior, data minimization/retention, customer tenancy/security, broker endpoint provisioning and acceptable resource/latency budget. Resolve these before choosing an MQTT library or persistence strategy.
