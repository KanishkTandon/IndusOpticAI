# Configuration and production deployment audit

**Source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`; board inventory supplied by owner.

## Existing configuration surface

Board CLI `rk_count.py` exposes source, model path, confidence, expected count, serial port/pins/timings, decoder, view, realtime and event controls. Gap, edge, minimum group size, voting, flicker and finalization parameters remain code defaults in `packet_counter/counter.py`. UI starts the board program with source, expected count, realtime and pulse enablement. No installation profile, product choice, inspection mode, trigger selection or schema validation exists. F-014.

`board/py.sh` hardcodes a root installation path and calls `python3`; `board/indusoptic-ui.service` runs Node as root from that path, restarts the UI service always, and writes to journal by default. It does not supervise/restart a failed Python counting child. Static unit content does not establish what is deployed. Supplied inventory reports active service, port 8080 bound on all IPv4 interfaces, system Python 3.12.3 and serial device owner root:dialout; effective application interpreter, actual unit, device access and deployed commit remain unknown (F-004).

## Minimal reusable configuration/deployment direction

Use a validated installation file with one selected model/backend, application profile, mode, product/expected quantity, camera/source/acquisition settings, preprocessing/ROI, model contract identifier, tracking/grouping/evidence parameters, trigger source, output interface and serial device/timing settings. Validation must reject unknown/unsupported combinations before startup and avoid changing source for routine installation differences. Keep training/conversion, PC runtime and ARM runtime dependencies separated. A small install/health/version record should identify configuration and artifact hashes. Retain the current single-service/single-process deployment unless evidence shows it cannot meet recovery requirements; no database, broker, container or cloud service is required by present requirements.

## Deployment qualifications and unresolved policy

Obtain deployed service and launcher, process identity, filesystem layout, package/native runtime inventory, model/config hashes, logs, ports/firewall, update/rollback procedure and serial permissions. Confirm whether root is required or can be narrowed, and access controls for port 8080/upload routes. Test reboot startup, child failure, graceful stop, log rotation, storage pressure, camera loss, serial reconnect and configuration rejection on the actual board. The owner-reported Ubuntu 24.04 Noble userspace is consistent with Armbian Noble; no base-distribution incompatibility is asserted.
