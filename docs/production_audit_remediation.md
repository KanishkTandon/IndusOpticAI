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
| F-016 | The <50 ms input-to-output time is not measured | **Partly** | The software part (decision to lamp on) is now measured per result |
| F-013 | The DCD input (pre-pack presence trigger) is not watched | **Partly** | DCD and DSR are read and shown; using them as a trigger needs decisions (below) |
| F-003, F-004, F-006, F-008, F-010, F-015, F-019 | Model provenance, board runtime, README claims, wiring, benchmark tool, tracker, pre-pack data | **Open** | Need the board, the line, data or an owner decision |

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

**F-016 (part): signal timing.** `output_ms` is the time from the decision to the lamp switching on. It is
about 6 ms decision latency plus the RS232 write. The camera-to-decision part and the physical lamp still need
measuring on the line.

**F-013 (part): DCD/DSR inputs.** These are read with every health report and shown on the System page as
Input DI1 and DI2. Using DCD as the "tray present" trigger needs answers first: which edge it uses, what
happens if it stays on, and what happens when it disagrees with the camera.

**F-007, F-005:** `pc/pc_counter.py` runs the board program on a PC with ONNX Runtime and refuses to run if the
model is missing. The requirements files now list Pillow and the PC runtime packages.

## Still open (needs someone or something other than code)

- **F-003:** a reproducible RKNN conversion record for the production model (calibration images, tool version).
- **F-004:** check the Python and RKNN versions actually installed on the board.
- **F-006:** re-measure the README's fps, accuracy and RS232 numbers on the board and replace them.
- **F-008:** test the RS232 lamps on the production wiring.
- **F-010:** fix `rknn_bench.py` for the newer model formats. A small code fix, not done yet.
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

## To deploy on the board (not done)

Copy `config/`, `packet_counter/`, `rk_count.py` and `ui/` to the board. Then check the pipelines with:

```
./py.sh -m packet_counter.pipelines
```

The Bag line should say "ready". The Tray line will say "PC only", which is expected.
