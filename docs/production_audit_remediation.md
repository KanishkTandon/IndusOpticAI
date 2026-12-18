# Production audit: what was fixed (17 Dec 2026)

This answers the manager's audit (`docs/production_audit` on the `production-readiness-audit` branch). The audit
was made on `main`; this work is on `dev`, one commit per finding. It was tested on the laptop; the board has not
been changed yet.

## In short

| | Finding (audit wording, shortened) | Status | What it changes for us |
|---|---|---|---|
| F-011 | A requested RS232 pulse was reported as if it had been sent | **Fixed** | Each result now says what happened to its lamp signal, not only what was decided |
| F-012 | The serial adapter only reconnected at the next pulse; missed signals were never expired | **Fixed** | Old signals are dropped instead of flashing the wrong lamp late; adapter state can be seen |
| F-014 | No validated configuration per installation, no explicit pre-pack/post-pack mode | **Fixed** | One checked file lists the pipelines; the UI chooses a model and its pipeline runs |
| F-017 | A dead child process could leave the counter blocked | **Fixed and tested** | It was handled on `dev` already; there are now tests that prove it |
| F-018 | The UI kept every bag in memory during a long run | **Already fixed on dev** | It keeps the newest 200; the CSV has all of them |
| F-007 | The PC path had no model to run | **Fixed** | The bag pipeline runs on a PC with the ONNX model |
| F-005 | Requirements files were missing packages | **Fixed** | Pillow and the PC runtime packages are listed |
| F-016 | The <50 ms input-to-output time is not measured | **Partly** | Measured on the board: about 20 ms from frame to decision; decision to lamp is recorded per result |
| F-013 | The DCD input (pre-pack presence trigger) is not watched | **Partly** | DCD and DSR are read and shown; using them as a trigger needs decisions (below) |
| F-010 | The board speed-test tool decoded the current models wrongly | **Fixed** | It now uses the production decoder; measured on the board (below) |
| F-004 | The board's installed software was not recorded | **Recorded** | Versions below; they match `requirements-board.txt` |
| F-006 | README speed numbers were not backed by current measurements | **Partly** | Speed re-measured on the board (below); accuracy needs labelled frames, RS232 needs the wiring |
| F-003 | The board model has no reproducible conversion record | **Partly** | Model checksums recorded; the conversion (tool version, calibration images) still needs writing down |
| F-008, F-015, F-019 | RS232 wiring, tracker, pre-pack data | **Open** | Need the line, footage or an owner decision |

F-001 and F-009 were closed by the audit itself; F-002 was already resolved.

## What changed, finding by finding

**F-011: the lamp signal is reported honestly.** Before, a bag showed "OK, Green" as soon as the decision was
made, even if the RS232 adapter was unplugged and no lamp ever switched. Now the decision and the signal are two
separate things. Each result has an **Output**: `sent`, `late` (re-sent after the adapter came back), `cut short`
(the adapter dropped while the lamp was on), `LOST` (adapter gone), `EXPIRED` (too late, see F-012),
`not sent` (the run was stopped) or `off` (RS232 off for this run). It is shown in the table, in the Results
card, in the History page ("Not signalled") and in the CSV (`output`, `output_ms`). On the laptop test, with no
adapter plugged in, the bags showed **LOST**, which is correct.

**F-012: no late lamps.** A signal still waiting after 5 s (`--pulse-stale-s`) is dropped and marked `EXPIRED`.
Before, it could be sent minutes later when the adapter came back, lighting a lamp for a bag that had long
gone. The adapter's state (connected, port, signals waiting, problem) is reported every second and shown on the
System page.

**F-014: one checked configuration, model choice in the UI.** `config/pipelines.json` lists the two
pipelines:
- **Bag line:** the Packet model, post-pack, with RS232, on the board or a PC.
- **Tray line:** the Packet + tray model, pre-pack, no RS232, PC only.

`packet_counter/pipelines.py` checks it before anything starts. It refuses unknown settings, a mode the program
does not implement, RS232 on a pipeline without it, and settings that would fight the UI. It also lists why a
pipeline cannot run on this device, for example a missing model file or runtime. The UI has four pages:
- **Live:** run and watch.
- **Models & pipelines:** choose the model. If a run is active, it restarts on the new pipeline with the same
  camera or video.
- **History:** every run, with its CSV and log.
- **System:** temperature, memory, disk, the RS232 adapter and its inputs, and model checksums.

The choice is remembered across restarts.

**F-017: a crashed worker cannot hang the counter.** `dev` already had this: the reader, NPU and result
processes check each other every 0.5 s, and the UI restarts a stream that stops sending frames. New
`tests/test_supervision.py` proves that a dead worker is noticed rather than waited on forever.

**F-016 (part): signal timing.** Each result records `latency_ms` (frame read to decision, about 20 ms on the
board, 23 ms at most on the sample) and `output_ms` (decision to lamp switched on). Still to measure on the
line: the camera and network delay before the frame is read, and the lamp itself.

**F-010: board speed-test tool.** `rknn_bench.py` now reads and decodes YOLOX models exactly like the counter:
rectangular inputs such as 416x256, the 1/3/9-output exports, and 2-class models. Without labelled test frames
it measures speed only. On the board (18 Dec 2026, NPU 800 MHz, sample video, production idle):

| Model | Model alone | Full pipeline (threaded) | Sample bags |
|---|---|---|---|
| Packet model (production) | 12.4 ms, 81 fps | 51 fps | 9 × 30, all OK |
| Packet + tray model | 12.7 ms, 79 fps | 51 fps | first bag 31 (OVER), then 8 × 30 |

At real speed (30 fps) in the UI, both models counted every sample unit as 30. The SoC went from 44 to 61 °C
during the full-speed test.

**F-004: board software (18 Dec 2026).**
- System: Armbian 25.11 (Ubuntu 24.04 noble), kernel 6.1.115-vendor-rk35xx, RKNPU driver 0.9.8.
- Python 3.12.3: rknn-toolkit-lite2 2.5.0, numpy 2.2.6, OpenCV 4.12.0, PyAV 19.1.0, pyserial 3.5. These are in
  `site/`, started by `py.sh`.
- Node.js 24.16.0.
- Hardware decoding: librockchip-mpp1 1.5.0, librga2 2.2.0, gstreamer1.0-rockchip1 1.14.

**F-003 (part): model checksums (sha256).**
- `packet_yolox_nano_416x256_one_int8_mmse_rk3566.rknn`: `5a4f5fae3e86…70714`.
- `packet_yolox_group_nano_416x256_one_int8_mmse_rk3566.rknn`: `59b3729ffaf1…6b6c2`.

The System page shows these checksums live.

**F-013 (part): DCD/DSR inputs.** These are read with every health report and shown on the System page as
Input DI1 and DI2. Using DCD as the "tray present" trigger needs answers first: which edge it uses, what
happens if it stays on, and what happens when it disagrees with the camera.

**F-007, F-005:** `pc/pc_counter.py` runs the board program on a PC with ONNX Runtime and refuses to run if the
model is missing. The requirements files now list Pillow and the PC runtime packages.

## Still open (needs someone or something other than code)

- **F-003:** write down how the production model was converted: rknn-toolkit2 version, calibration images and
  settings.
- **F-006:** accuracy on labelled board frames, and the RS232 numbers on the real wiring.
- **F-008:** test the RS232 lamps on the production wiring.
- **F-015:** a better tracker for fast or occluded bags. Needs labelled line footage to prove it is better.
- **F-019:** pre-pack (tray) footage with counted ground truth.

## How it was tested (laptop)

- All tests pass: `test_counter`, `test_lag`, `test_rs232` (12, including every signal outcome),
  `test_supervision` (4), `test_pipelines` (9).
- The UI ran with `PORT=8094`:
  - Bag sample: 30-packet bags OK, Output `LOST` because no adapter was plugged in.
  - Switched to the tray model mid-run: it restarted on the Tray line by itself and gave 2 trays × 30, OK.
  - History listed both runs; System showed the device, the RS232 state and both model checksums.
- Wrong input was refused: an unknown pipeline, a file path outside `results/`, and a video path outside
  `uploads/`.

## On the board (test copy, 18 Dec 2026)

The new app runs in the board's test copy (`/root/Test`, port 8082); production (`/root/packetcounter`, port
8080) was not changed. The old test copy is saved in `/root/Test_backup_20261218.tgz`.

- `./py.sh -m packet_counter.pipelines`: Bag line ready, Group count ready, and Tray line "PC only", which is
  correct.
- All tests pass on the board.
- In the UI, the bag sample ran and then switched to the packet + tray model mid-run. It restarted on Group
  count by itself: 9 groups × 30, all OK. History and System showed both runs, the temperature and both model
  checksums.

To move production to it later, copy the same files to `/root/packetcounter` and restart `indusoptic-ui`.
