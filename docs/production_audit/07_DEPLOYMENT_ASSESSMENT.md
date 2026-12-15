# Deployment assessment

## Repository-defined deployment

| Topic | Repository evidence |
|---|---|
| Install root | systemd unit hardcodes `/root/packetcounter`; working directory is the same. |
| Runtime user | Tracked unit sets `User=root`; owner-supplied inventory says the serial device is `root:dialout`. Actual unit and process identity are not verified against the board. |
| UI startup | `/usr/local/bin/node /root/packetcounter/ui/server.js`, `PORT=8080`; binds `0.0.0.0`. Unit starts after and wants `network-online.target`. |
| Restart/stop | `Restart=always`, `RestartSec=3`, `KillMode=mixed`, `TimeoutStopSec=15`; UI catches SIGTERM/SIGINT and stops its Python child. |
| Counter startup | UI spawns `py.sh rk_count.py` in app root with events, view fd, CSV, expected count. `board/py.sh` prepends `/root/packetcounter/site` to `PYTHONPATH`, then executes `python3`. |
| Model path | Board CLI default is repository-root `models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn`. |
| Configuration | CLI arguments and UI request fields; no separate config file or environment file found. Unit only sets port. |
| Persistence | UI creates `uploads/` and `results/` under app root at startup. Per-run CSV stored in `results/`. State/log/stream frames held in process memory. |
| Logs | systemd stdout/stderr are available via journald as deployment convention; no explicit `StandardOutput`/`StandardError` or file log rotation config. Python app writes status to stdout/stderr; RS232 warnings use stderr. |
| Dependencies | README expects unpacked board Python wheels in `site/`, RKNN Lite and `librknnrt.so`; Node v24 at fixed `/usr/local/bin/node`. No install/update script for the board is tracked. |
| Hardware | NPU/driver, decoder stack, camera/network path, USB serial adapter, DTR/RTS wiring, and permissions are required by source. Running as root may enable access but is not a documented least-privilege policy. |
| UI exposure | HTTP only in source, all interfaces, no TLS/authentication/reverse proxy config in repo. Owner reports port 8080 listening on all IPv4 interfaces; actual network boundary/firewall is unknown. |

The UI writes to app-root upload/results directories and binds all interfaces. This describes code behavior; exposure and access policy on a deployed board are unknown and require owner confirmation.

## Difference from supplied target

The owner-supplied board inventory identifies KICKPI QHZIW TX6S/RK3566, Armbian-unofficial 25.11.0-trunk noble (Ubuntu 24.04 LTS base), kernel `6.1.115-vendor-rk35xx`, aarch64, system Python 3.12.3, reported active `indusoptic-ui.service`, and port 8080 listening on all IPv4 interfaces. This is not an established Ubuntu-versus-Armbian base-distribution incompatibility: Noble userspace corresponds to the README's Ubuntu 24.04 base. The supplied inventory also identifies the PL2303 adapter, its kernel driver, `/dev/ttyUSB0`, persistent by-id path and `root:dialout` ownership. No new board access was performed. Effective service definition, application interpreter, installed packages, `librknnrt.so` and NPU driver pairing, service process user, installed app path and deployed commit remain unverified.

## Installation and update mechanisms

Only manual instructions are present: copy the service file, run `systemctl daemon-reload`, enable/start it; manually unpack dependencies into `site/`. `setup_runtime.bat` is for Windows PC, not board deployment. No package/deb/image builder, installer, update/rollback, service health check, database migration, config validation, or deployment automation is present in tracked files.

## Qualification items

At a later approved stage, inspect the board's actual OS/kernel/runtime versions, unit content and enablement, application path/revision, effective permissions, Python module provenance, `librknnrt.so` and driver pairing, camera/USB device nodes, free storage, service journal, network reachability/access controls, and backup/rollback process. No SSH or hardware testing was attempted in Stages 1 or 2. Static inspection also found that systemd supervises Node but not the Python counter child; see F-017 and the Stage 2 pipeline audit. Board inventory details are owner-supplied and do not establish the deployed unit contents or runtime.
