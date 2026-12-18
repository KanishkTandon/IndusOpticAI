# IndusOpticAI by Panache IoT: biscuit packet counter

Counts the packets in every bag on a conveyor from a camera, checks that each bag holds the expected
number (30 = 3 columns x 10 rows, configurable), and drives a green (OK) or red (reject) light over RS232.

It runs on a **KickPi TX6S (Rockchip RK3566)** board with the model on the board's NPU, and has a
browser UI for choosing the video source and watching the results live.

Everything is licensed for commercial use: YOLOX (Megvii, Apache-2.0), RKNN runtime, OpenCV, PyAV,
NumPy, Node.js. No Ultralytics / AGPL code.

> Included: the production model (`models/rknn/`) and the input video (`sample/sample_h264.mp4`, 48 s, 9 bags of 30).
> Other models, videos and training data are not.

## How it works

```
camera / video -> [reader]  decode + letterbox into shared memory
               -> [NPU]     YOLOX-Nano INT8 (416x256) finds every packet
               -> [post]    group packets into bags by empty belt gaps -> track each bag (IoU)
                            -> while a bag is fully in view, record its count per frame
                            -> when it starts to leave: vote -> OK / SHORT / OVER / CHECK
                            -> RS232 pulse + CSV row + UI event
```

The three stages are separate processes, so decoding, inference and counting overlap. On the sample
video the board runs at about **61 fps**; a live camera runs at the camera's own rate (30 fps).

### The decision for each bag

Every bag is seen in roughly 40-50 frames. Each frame gives a count, and the bag is decided by vote:

| Result | When | Light |
|---|---|---|
| `OK` | the most common count equals the expected count (30) and the vote is decided | green |
| `SHORT` / `OVER` | the decided count is below / above 30 | red |
| `CHECK` | the frames disagree too much, or the bag was seen in fewer than 3 frames | red |

A vote is decided when the most common count has **at least 60%** of the frames, or when it has at
least 50%, is not tied, and at least 90% of frames are within +-1 of it. The second rule exists because
single frames often flicker by one packet (a half-hidden packet scored just under the threshold, or a
weak box on the overlap of two packets); without it about 5% of full bags were flagged CHECK on a
re-compressed RTSP stream. All limits are in `CountConfig` in `packet_counter/counter.py`.

**Camera distance.** Only frames in which the whole bag is in view are counted, so leave belt above and
below a bag: ideally the bag takes about two thirds of the frame height. If the camera is so close that a bag
nearly fills the frame (a phone video tested on 15 Dec 2026: 92% of the height), each bag is fully in view
for only 0.15 to 0.3 s and the vote has few frames, so more bags come out CHECK. The counter also guards
against what goes wrong at that distance: a bag still coming in (touching the edge it enters from) is not
decided, and what it counted before is dropped, because the packets cut by the edge are not detected and
the visible part can look like a complete bag (that phone video's 7th bag of 30 was rejected as 12); once
the normal bag height is known, a part near the entry edge shorter than 80% of it never counts as a whole
bag; and the end of one bag is not joined to the start of the next. The belt direction is held steady (it
only flips after 2 s the other way), and the normal bag height is learned from every clearly counted bag,
so it follows a camera that was moved.

**Every bag gets a result.** A bag that passes without ever being fully in view (camera moved, view
blocked) is decided CHECK when it has gone, if it showed at least half the expected packets; the CSV and
the page mark it `unseen` ("never fully in view"). Bags are numbered when they are decided, so the numbers
in the CSV have no gaps.

### RS232 lights

A USB-RS232 adapter (Prolific PL2303) drives the lights through its control lines:

| Signal | DB9 pin | Meaning | Pulse |
|---|---|---|---|
| RTS | 7 | OK (green) | 100 ms |
| DTR | 4 | reject: SHORT / OVER / CHECK (red) | 1200 ms |
| GND | 5 | ground | |

Pulses are at least 200 ms apart. The USB adapter can drop off USB for a moment (electrical
interference) and come back as another `/dev/ttyUSBn`. A watcher checks the port every 0.5 s, closes it when
the adapter is gone and reopens it as soon as it is back; a pulse that could not be switched on is sent
again if the adapter is back within 3 s (`--pulse-retry-s`), otherwise it is counted as lost. A pulse that
was on when the adapter dropped is not sent again, since the receiver may already have seen it (counted as
"cut short"). If the red output ever drives a reject gate or kicker, use `--pulse-retry-s 0`: a late pulse
would act on the wrong bag. The port is opened at baud rate 0:
at a real baud rate Linux switches DTR and RTS on for a moment on every open, which flashed both lamps each
time the adapter reconnected (`--serial-baud 9600` restores the old behaviour). The run log's health line
counts adapter drops, pulses re-sent, cut short and lost. Test the wiring with `./py.sh rk_count.py --rs232-test`.

## Web UI

`ui/server.js` uses Node.js built-in modules only (no `npm install`). Open `http://<board-ip>:8080`.
It has four pages: **Live** (run and watch), **Models & pipelines** (choose the model), **History** (every
run's CSV and log) and **System** (device health, RS232 adapter and inputs, model checksums).

- **Models and pipelines:** the pipelines are listed in `config/pipelines.json` and checked by
  `python -m packet_counter.pipelines` before anything starts (wrong keys, a mode the program does not do,
  RS232 on a pipeline without it, missing model files or runtimes). Choosing a model chooses its pipeline;
  if a run is active it restarts on the new pipeline with the same camera or video. The choice is kept in
  `state/settings.json`. Now: **Bag line** (Packet model, `rk_count.py`, board and PC) and **Tray line**
  (Packet + tray model, `tray_count.py`, PC only), and **Group count** (the packet + tray model through
  `rk_count.py`, board and PC). Pipelines that cannot run on this kind of device are not shown.
- **On a PC:** `PYTHON=<venv python> PORT=8094 node ui/server.js`. The bag pipeline runs `rk_count.py`
  through `pc/pc_counter.py` (ONNX Runtime instead of the NPU).
- **RS232 output per result:** besides OK/reject (the decision), each result shows what happened to its
  signal: sent, late (re-sent after the adapter came back), cut short, LOST (adapter gone), EXPIRED (older
  than `--pulse-stale-s`, 5 s: too late to signal), not sent (stopped) or off. The CSV has it in `output`
  and `output_ms` (decision to lamp on).
- **Sources:** upload a video, pick an uploaded video, an RTSP/HTTP stream link, or the sample video
- **Options:** packets per bag, play files at real speed, RS232 lights on/off
- **Live view:** annotated video (MJPEG), totals, the newest 200 bags (all of them are in the CSV), the log,
  CSV and run-log download, and how far a stream is behind real time when it lags
- Stream passwords are masked in the page.
- **Streams keep running by themselves.** When a stream drops, stops sending frames for 30 s or falls more
  than 5 s behind, the counter is started again (2, 4, 8 ... 30 s apart, for as long as it takes), adding to
  the same CSV with continuing bag numbers. A stream run that was active when the board lost power or
  rebooted starts again when the service comes back. Stop in the page ends it for good.
- **The annotated video is only drawn while someone watches** (a page open in a visible tab), which saves CPU.

It starts `rk_count.py --events --view-fd 3` and relays its output to the browser:

| Route | Purpose |
|---|---|
| `GET /` | the page |
| `GET /api/state` | current run: status, source, latest stats |
| `GET /api/files` | uploaded videos |
| `POST /api/start`, `POST /api/stop` | start / stop a run |
| `GET /api/events` | live events (server-sent events) |
| `GET /stream.mjpg` | annotated video |
| `GET /api/csv` | the current run's CSV |
| `GET /api/log` | the current run's log |
| `GET /api/pipelines`, `POST /api/pipeline` | the pipelines and which one is active / choose one |
| `GET /api/runs`, `GET /api/runs/file?name=` | run history / one run's CSV or log |
| `GET /api/system` | device, RS232 and model health |

Each run writes `results/run_<UTC date>_<time>_<pipeline>.csv` (one row per bag, written to disk at once) and
`results/run_<UTC date>_<time>_<pipeline>.log`. The log has every message with the time, each reject,
each reconnect, and a health line every minute:

```
2026-12-15 09:13:08 health: fps 25.5 (min 0.9) | lag max 0.60 s | frames skipped 285 | bags 9 (OK 9, reject 0) |
  pulses lost 0 | pulses re-sent 0 | pulses cut short 0 | adapter drops 0 | serial reopens 0 | fragments ignored 0 |
  bags never fully seen 0 | restarts 1 | SoC 84.4 C | load 7.07 | free mem 3392 MB | server rss 50 MB
```

The run that should resume after a restart is kept in `state/last_run.json`.

## Running on the board

Board: Ubuntu 24.04 aarch64, Python 3.12 with the packages in `requirements-board.txt` unpacked in `site/`
(the board has no internet), Node.js v24 at `/usr/local/bin/node`. Install folder: `/root/packetcounter`.

```sh
./py.sh rk_count.py                                     # sample video
./py.sh rk_count.py --source rtsp://<camera>/stream      # IP camera
./py.sh rk_count.py --source 0                          # USB camera
./py.sh rk_count.py --rs232-test --test-pause 2.5       # flash OK then reject, 3 times
./py.sh rk_count.py --help                              # all options
```

Main options: `--expected 30`, `--conf 0.45`, `--serial auto|none|/dev/ttyUSB0`, `--ok-pin 7`,
`--reject-pin 4`, `--ok-ms 100`, `--reject-ms 1200`, `--gap-ms 200`, `--csv <file>`, `--realtime`,
`--max-lag 5` (streams: exit code 4 when this many seconds behind), `--append` and `--first-bag-id N`
(used by the UI when it reconnects). Exit code 5 means the reader or post process died; the run ends at once
instead of hanging. Exit code 6 means the video stopped with an error part way (decoder crash, broken file):
a file run then shows an error instead of "finished" with bags missing. Shared memory left by a counter that
was killed outright is removed when the next one starts. `kill -QUIT <pid>` prints where every thread of a running counter is (for hangs).

A live source that falls more than 1 s behind real time skips every other frame until it has caught up
(bags move about 7 px per frame, so counting is not affected; tested with every 2nd and 3rd frame).

The UI as a service that starts on boot and restarts if it stops:

```sh
cp board/indusoptic-ui.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now indusoptic-ui
journalctl -u indusoptic-ui -f
```

`board/` also has `py.sh` (Python launcher), `README.txt` (the board's own notes) and `usb_io_test.py`
(manual DTR/RTS test with pyserial).

## Models

Only the production model is in the repository, at the path the board app expects:

```
models/rknn/packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn
```

| Model | Size | Notes |
|---|---|---|
| YOLOX-Nano 416x256, INT8 (MMSE) | 2.5 MiB | **Production.** About 20 ms per frame on the RK3566 NPU |
| YOLOX-Nano, packet + group (test) | | Tray line, 2 classes. Not deployed |
| YOLOX-S / Tiny, RF-DETR | | Compared during development; see results below |

INT8 needs **MMSE calibration**: YOLOX-Nano's depthwise layers lose a third of their recall with the
default calibration.

On the RK3566 (sample video, 9 bags of 30):

| Model | NPU ms / frame | F1 | Bags |
|---|---|---|---|
| **YOLOX-Nano 416 INT8 (MMSE)** | **19.7** | 0.962 | all 30 |
| YOLOX-Tiny 416 INT8 | 25.0 | 0.960 | 2 bags at 31 |
| YOLOX-S 640 INT8 | 67.9 | 0.965 | 1 bag at 31 |
| RF-DETR Nano 384 (CPU + NPU) | 1335 | 0.946 | too slow |

RF-DETR cannot run fully on this NPU; YOLOX is all convolutions and runs entirely on it.

## Training

On a PC with an NVIDIA GPU (`requirements-training.txt`). Labels are generated automatically, not drawn by hand:

1. **Auto-label** frames with a larger detector (`training/tools/autolabel.py`), then **fuse** them across
   neighbouring frames (`training/tools/fuse_labels.py`): packets ride the belt, so each box is shifted into
   the next frames by the measured motion and kept only if most frames agree.
2. **Build** the COCO dataset (`training/tools/build_dataset.py`, `training/yolox/prepare_dataset.py`),
   split by time so near-identical frames don't leak into the test set.
3. **Train** YOLOX from COCO weights: `training/yolox/train.ps1 nano` (experiments in `training/yolox/exps/`).
   Needs the [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) code in `training/third_party/YOLOX`
   and its COCO weights in `training/third_party/yolox_weights/`.
4. **Export** to ONNX: `training/yolox/export_yolox.py --npu-size 416x256`.
5. **Convert** for the NPU on x86-64 Linux / WSL with rknn-toolkit2 (`requirements-rknn.txt`):
   `training/yolox/convert_rknn_yolox.py --algo mmse --dtypes int8 ...`

### Tray line (experimental, not deployed)

A second line carries open trays of 30 packets. `training/tray_test/` holds the tools for a 2-class model
(**packet** + **group**), trained on the bag frames plus frames from three tray videos, with a YOLOX-S
teacher used to re-label the tray frames:

| Video | Groups | OK | Flagged |
|---|---|---|---|
| Tray, held-out video | 11 | 10 | 1 (a hidden packet missed) |
| Tray, training videos | 76 | 75 | 1 |
| Bag sample | 9 | 8 | 1 |

`training/tray_test/count_test.py` runs a model on a video and reports per-group counts.

### Test copy on the board (`/root/Test`, port 8082)

A second copy of the app runs next to production, for trying the models on new cameras:
`http://<board-ip>:8082`. Choose the model on its Models page: **Bag line** (packet model) or **Group count**
(packet + tray model; the decoder counts only its packet boxes, and groups are formed the same way as bags).
It uses the same code with these settings (see `board/indusoptic-test.service`):

- `TEST_MODE=1`: RS232 is never used, so the test copy cannot pulse the line's lamps. The page shows a
  TEST badge and the model name.
- `NO_RESUME=1`: it never starts counting by itself after a reboot.
- `ROTATE=auto`: a landscape feed (wider than tall) is turned 90 degrees clockwise before counting, so a
  camera mounted sideways still sees the belt running up the picture. Portrait feeds are left as they are.
  Only the small model image is turned, so it costs almost nothing. A landscape feed whose belt already runs
  up the picture would be turned the wrong way: crop it to portrait instead. `rk_count.py --rotate` also takes
  `cw` / `ccw` (always turn) and `none` (the default, production).
- **Belt area** (on the page, next to the total per bag): only packets centred between the two edges
  (percent of the width, after turning) are counted, so packets in an operator's hands or on a table beside the
  belt are not added to a bag. The edges are drawn as yellow lines in the live view. Empty = the whole width.
  The same setting is `rk_count.py --belt 28,76`.

It has its own uploads, results and state; it uses production's Python packages (`site`) and sample video
through links. It shares the NPU with production: run it while the line is counting only for short tests.
Build the model with `export_yolox.py --models group_nano --npu-size 416x256 --npu-outputs 1`, then
`convert_rknn_yolox.py --models packet_yolox_group_nano_416x256_one --dtypes int8 --algo mmse` (calibrated
on 60 bag and 60 tray frames).

Both pages have an editable **Total packets per bag** (what a full bag should hold) and a **packets** tile:
the packets counted in all bags of the run.

## PC version (earlier)

`count_packets.py`, `benchmark.py`, `run_counter.bat` and `setup_runtime.bat` are the first version,
for a Windows PC with OpenVINO on the CPU (`requirements-pc.txt`). Same counting logic.

## Folder layout

```
rk_count.py           the board app (reader / NPU / post processes, RS232, CSV, UI events)
tests/                test_counter.py: counter tests on recorded detections (no board needed)
packet_counter/       counter.py (grouping, tracking, voting), rk_yolox.py (NPU model + decoding),
                      rs232.py (light pulses), detector.py (OpenVINO / PyTorch, PC version)
ui/                   server.js + public/ (index.html, app.js, app.css: the web UI)
config/               pipelines.json (the pipelines the UI can run; checked by packet_counter/pipelines.py)
tray_count.py         the tray pipeline (PyTorch, PC)
pc/                   pc_counter.py: rk_count.py on a PC (ONNX Runtime instead of the NPU)
board/                py.sh, systemd unit, board README, manual I/O test
training/             tools/ (labelling, dataset, export), yolox/ (training, export, RKNN conversion),
                      tray_test/ (packet + group model tools)
rknn_bench.py         NPU speed test on the board
count_packets.py, benchmark.py, speed_test.py    PC version and benchmarks
```

## Requirements files

| File | For |
|---|---|
| `requirements-board.txt` | the board app: NPU runtime, PyAV, NumPy, OpenCV, pyserial |
| `requirements-training.txt` | YOLOX training and ONNX export (GPU PC) |
| `requirements-rknn.txt` | ONNX to RKNN conversion (x86-64 Linux / WSL) |
| `requirements-pc.txt` | the first Windows PC version with OpenVINO (not used on the board) |

## Known issues

- **USB-RS232 adapter drops** ("disabled by hub (EMI?)" in `dmesg`), every 1 to 6 minutes near the
  lamps. The software now re-sends the pulse and no longer flashes the lamps on reconnect, but a pulse is
  late by about a second, or lost if the adapter stays away for more than 3 s. The cause is electrical: use
  flyback diodes on the relay coils, a separate supply for the lamps, a USB isolator, a ferrite and a
  shielded cable, or drive the lamps from the board's GPIO through an opto-isolated relay module.
- **Heat:** the SoC runs at 72 to 78 C while counting (passive cooling starts at 75 C, 85 C is the next
  limit). Fit a heatsink and fan in the cabinet.

## Hardware video decoding

Files and RTSP streams (H.264 / H.265) are decoded by the RK3566's video decoder, which also scales each frame
to the model's input size and converts it to BGR in hardware (`gst-launch-1.0 ... mppvideodec width=234
height=416 format=BGR ! fdsink`). The counter reads the small frames from a pipe. `--decoder auto` (the
default) uses it when installed and falls back to software decoding (PyAV) when it is not, or when the
hardware path cannot start; the log says which one is used (`video decoder: hardware (Rockchip VPU) ...`).
The hardware decoder gives no frame time stamps, so lag is not measured with it (it shows 0). Instead, on
a live source the reader never waits for counting: a frame with no free buffer within one frame time is
dropped and counted in `frames skipped`, so a backlog cannot build up (tested: counting frozen for 3 s, 94
frames dropped, back to real time within half a second, every bag counted).

Measured on the sample video at real speed, with the live run going at the same time:

| | hardware | software |
|---|---|---|
| reading video (reader + decoder) | 37% of one core | 143% |
| all counter processes | 82% | 187% |
| speed | 30.4 fps | 25.0 fps (could not keep up) |
| result | 9 bags of 30, OK | 9 bags of 30, OK |

The decoder needs three packages that are not in Ubuntu, from the Rockchip multimedia PPA
(`ppa.launchpadcontent.net/jjriek/rockchip-multimedia`, Ubuntu 24.04 arm64). They have no install scripts,
only libraries; installed on the board with `dpkg -i` from `/root/rkdebs/`:

| Package | SHA-256 (first 16) |
|---|---|
| `librockchip-mpp1_1.5.0-1+git20240717.5275a9a6~noble_arm64.deb` | `a181662531fe9dae` |
| `librga2_2.2.0-1+git20231208.a9fc19e6~noble1_arm64.deb` | `9fc09be42c98be3c` |
| `gstreamer1.0-rockchip1_1.14-4+git240423.4d8322c+noble_arm64.deb` | `cf7953e8eb3159cd` |

GStreamer itself (base, good and bad plugins) was already on the board.

## Tests

```sh
python tests/test_counter.py
python tests/test_lag.py
python tests/test_rs232.py   # simulated adapter that drops off USB; outcome of every pulse
python tests/test_supervision.py   # a dead worker process is noticed, never waited on forever
python tests/test_pipelines.py     # the pipeline configuration is checked as a whole
```

Replays the detections the board recorded for the sample video (`tests/data/sample_boxes.npz`) through the
counter: 9 bags of 30; the same with every 2nd and 3rd frame; a bag hidden for 0.85 s (was counted twice);
an arm hiding one row of a bag (was a false reject plus an extra bag); two bags touching; a simulated close
camera where a bag nearly fills the frame (4 cases; every bag used to be decided from a partly entered view,
6 to 21 packets); a camera moved after 3 bags (bags 0.7, 0.85 and 1.3 times the size; at 0.7 five bags used to
pass with no result); a wrong belt speed for 20 frames while a bag leaves (it used to lose the bag); bags
never fully in view (each one that passes gets a CHECK); and 20 loops of the video with no per-bag data left
behind (memory used to grow with every bag). `test_rs232.py` also checks that a pulse cut short by a drop is
not sent twice, and that `--pulse-retry-s 0` never sends late.
`test_lag.py` checks that a burst at connect, a constant delay or network jitter does not look like lag,
while a real backlog does.

## Board settings (15 Dec 2026)

Changed on the board for reliability; backups in `/root/sysbackup_2026-12-15/`:

- `/etc/logrotate.conf`, `/etc/logrotate.d/wtmp`, `/etc/systemd/journald.conf` restored (a power cut had
  filled them with zero bytes; logrotate failed every day)
- root filesystem: ordered journaling (was writeback, which is what let a power cut zero those files),
  remount read-only on errors, a full check every 20 boots; `commit=5` in `/etc/fstab` (was 120 s)
- `fsckfix` in `/boot/armbianEnv.txt`: the boot-time check repairs by itself instead of stopping at a
  rescue prompt
- disabled: `bluetooth`, `wpa_supplicant` (masked; the board is wired), `kickpi-led-clock`, and
  `kickpi-monitor` (it starts a 4-hour stress test when a USB stick named `kickpi_test` is plugged in)
