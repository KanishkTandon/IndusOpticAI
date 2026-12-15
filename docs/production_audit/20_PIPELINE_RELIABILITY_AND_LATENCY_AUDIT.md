# Pipeline reliability and latency audit

**Source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`. Static code review only.

## Data path and ownership

`rk_count.py` launches reader and postprocessing child processes under multiprocessing `fork`, while inference runs in the parent. Shared memory has six frame slots; a free-slot queue governs reader ownership, `q_out` is bounded to four inference results, while `q_in` has no explicit max size (effective pressure is constrained by available frame slots). Parent returns a slot after inference then sends outputs downstream. The timestamp is taken after frame decode/crop/resize (`:120`), not at exposure/capture. Queue bounding, freshness policy and explicit stale-result rejection are not documented in code.

The critical decision path is acquisition/decode/preprocess → inference → detector decode/NMS → grouping/tracking/voting → exit/sensor trigger → serial queue → worker/USB control line. CSV flush and UI event emission also occur on the postprocess path, so disk/pipe behavior may delay processing; no measured latency is available.

## Reliability observations

- `q_in.get()`, `q_out.put()` and queue consumers have no timed liveness supervision (`:347-380`). If a worker exits before its sentinel, another process may wait indefinitely. F-017.
- Reader handles selected open/decode failures by communicating/returning, but broad failure propagation and parent worker watchdog are absent. Main cleanup unlinks shared memory in `finally`, yet abrupt SIGTERM kills children and can skip pending decision/output cleanup.
- Camera/stream recovery policy is not established: PyAV uses RTSP TCP and a 10-second timeout, but continuous reconnect is not evidenced. Stalled source handling and stale age cutoff need owner confirmation.
- UI disconnect should not itself stop the Python process, but the child event pipe/broadcast behavior has not been stress-tested. Systemd supervises Node service, not a counter subprocess.
- Per-frame CSV flush and synchronous event emission are potential tail-latency contributors; no performance claim is made.
- F-018 records unbounded `run.bags` retention in a long-lived live UI run; test memory under soak.

## Instrumentation proposal

Use monotonic timestamps and unit/frame/trigger IDs at: camera acquisition; decode completion; preprocessing completion; inference start/end; postprocess completion; evidence update and evidence age at trigger; physical DCD edge detection; decision creation; output enqueue; output worker start; electrical output transition. Record drops, queue depth/age, process heartbeat, camera reconnect, serial health and shutdown outcome. Define the <50 ms boundary with the owner, then report p50/p95/p99/max under simultaneous units and 24x7 soak; current `latency_ms` only spans post-read timestamp to pulse enqueue and cannot qualify it (F-016).

## Resource/cleanup checks for later stage

Measure frame slot leaks, queue growth, child exits, UI event/bag retention, CSV growth, shared memory cleanup and descriptors across repeated run/stop, camera disconnect, inference error, serial loss, UI disconnect and service stop. Verify decisions are neither duplicated nor silently lost during recovery. No latency, throughput, memory or thermal measurement was made here.
