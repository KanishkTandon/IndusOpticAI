# RS232 reliability audit

**Source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; board inventory is owner supplied, no device access performed.

## Implemented path

`packet_counter/rs232.py` selects a sorted `/dev/serial/by-id` path before ttyUSB/ACM fallback (`:32-35`), configures 9600 baud and no flow control, initializes DTR/RTS (`:37-88`), and maps DCD/DSR through `inputs()` (`:93-107`). A worker serially executes queued pulse requests (`:130-147`). `_send` attempts to open the port when the next pulse arrives; on error it records and drops that request (`:110-128`). Queue is unbounded and entries contain only output kind (`:53-59,140-147`). Close queues a sentinel and joins, so pending queue entries precede shutdown (`:149-161`). The production path does not sample DCD.

## Confirmed gaps and risks

- `send_result()` returns a decision kind after enqueue, not confirmed line actuation; F-011 shows the CSV/UI report can imply success.
- Reconnect is demand-driven: absent later pulse there is no periodic discovery/recovery. Failed signals are dropped; pending events have no identity, deadline or stale policy. F-012.
- Serial exception reporting is aggregate (`rk_count.py:277`); no current UI health event exposes port state or the last fault. Vision processing and serial worker are separate, so an output exception need not stop inference, but authoritative physical signaling is unavailable.
- DTR/RTS initialization, deassertion and physical outputs are not verified against relay polarity/safe states. Board reports PL2303 at `/dev/ttyUSB0`, owned root:dialout, with stable by-id symlink; effective service access is unknown.
- Python serial read/modem status feasibility for DCD is suggested by helper code but concurrent input/output behavior and USB adapter semantics require target validation. No sensor polling consumer exists.

## Owner choices and later qualification

Define safe idle state, reject/OK pulse policy, whether OK signaling remains enabled during fault, missed pulse drop/retry/alarm/interlock, queued signal expiry, shutdown policy, serial outage indication, and whether vision may continue without authoritative sensor trigger. Do not assume automatic virtual fallback or replay.

Later hardware-in-loop test: stable device discovery; line idle/active electrical levels and pulse timing at the load; concurrent DCD and DTR/RTS operation; unplug/replug during active and quiet periods; recovery without a new bag; noisy/prolonged input; queue pressure; output initialization after reconnect; shutdown at each state. Record input/output timestamps and health transitions. F-008 remains hardware validation; F-011 and F-012 remain active.
