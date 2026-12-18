"""Bag result pulses on the USB-RS232 adapter's modem-control lines, with pyserial.

The port is opened as in usb_io_test.py, the I/O test that was verified on the line: no flow control
(rtscts / dsrdtr / xonxoff all off), and DTR / RTS requested False *before* the port is opened. The baud rate
is 0 (B0; no data is ever sent): Linux switches DTR and RTS on for a moment when it opens a port set to a real
baud rate, which flashed both lamps every time the adapter reconnected. With B0 saved for the port it does not.

  DO1 = pin 4 (DTR) output: reject (red: CHECK / SHORT / OVER), default 500 ms pulse
  DO2 = pin 7 (RTS) output: OK (green), default 100 ms pulse
  DI1 = pin 1 (DCD) input,  DI2 = pin 6 (DSR) input,  pin 5 = ground

Between pulses both outputs rest in their idle state (normally False). A pin listed in invert_pins rests
True and is switched False for a pulse, for receivers wired the other way round.
Pulses are sent from their own thread, so they never hold up the video pipeline.

The USB adapter can drop off USB for a second (electrical interference) and come back, often under another
/dev/ttyUSBn. A watcher thread checks the port every 0.5 s, closes it when the adapter is gone and reopens it
as soon as it is back. A pulse that could not be switched on is sent again once the port is back, if that is
within `retry_s` of when it was due; otherwise it is counted as lost (`errors`). A pulse that was switched on
but could not be switched off is *not* sent again (the receiver may already have seen it; the line drops when
the adapter resets): it counts as sent, and in `cut`. `drops`, `late` and `reopens` count the rest.
If the reject output ever drives something mechanical (a gate, a kicker) set retry_s to 0: a late pulse would
act on the wrong bag.
device="auto" picks the first USB serial port.

What happened to each pulse is reported (audit F-011: a requested pulse is not a sent pulse). pulse() and
send_result() take a reference (the bag id); when the pulse is finished, on_done(ref, kind, outcome, wait_ms) is
called from the pulse thread with outcome:
  sent     switched on and off on time
  late     sent after the adapter came back (within retry_s)
  cut      switched on, but the adapter dropped off before the switch-off (not sent again)
  lost     could not be switched on within retry_s (adapter gone)
  expired  waited longer than stale_s in the queue behind other pulses: dropped rather than sent late
  off      dry run (no RS232)
wait_ms is the time from the request to the switch-on (or to giving up). health() gives the port's state.
"""
from __future__ import annotations

import glob
import os
import queue
from collections import deque
import sys
import threading
import time

import serial  # pyserial

OUTPUTS = {4: "dtr", 7: "rts"}            # pin -> pyserial attribute
INPUTS = {1: ("DI1", "cd"), 6: ("DI2", "dsr")}
BAUD_RATE = 0  # B0: no DTR/RTS flash when the port is opened (no data is sent, only the two lines)


def find_port() -> str | None:
    ports = sorted(glob.glob("/dev/serial/by-id/*")) + sorted(glob.glob("/dev/ttyUSB*")) + sorted(glob.glob("/dev/ttyACM*"))
    return ports[0] if ports else None


class PulseOutput:
    def __init__(self, device="auto", ok_pin=7, reject_pin=4, ok_ms=100, reject_ms=500, gap_ms=100,
                 dry_run=False, invert_pins=(), retry_s=3.0, baud=BAUD_RATE, stale_s=5.0, on_done=None):
        for p in (ok_pin, reject_pin, *invert_pins):
            if p not in OUTPUTS:
                raise ValueError(f"pin {p} is not an output; the outputs are pins 4 (DTR) and 7 (RTS)")
        if ok_pin == reject_pin:
            raise ValueError("OK and reject need different pins")
        self.device, self.gap_s, self.dry_run, self.retry_s, self.baud = device, gap_ms / 1000, dry_run, retry_s, baud
        self.stale_s, self.on_done = stale_s, on_done
        self.expired = 0                         # pulses dropped because they waited too long in the queue
        self.pins = {"ok": ok_pin, "reject": reject_pin}
        self.pulse_s = {"ok": ok_ms / 1000, "reject": reject_ms / 1000}
        self.idle_state = {p: p in invert_pins for p in OUTPUTS}  # unused output rests False
        self.ser: serial.Serial | None = None
        self.port = None
        self.lock = threading.Lock()
        self.errors, self.last_error = 0, "port not found"
        self.reopens, self._opened = 0, False  # reopens = the adapter came back after dropping off USB
        self.drops, self.late = 0, 0            # adapter gone (seen by the watcher); pulses sent again after a drop
        self.cut = 0                             # pulses switched on whose switch-off failed (not sent again)
        self.dev = None                          # the /dev/ttyUSBn the open port really is
        self.stopping = threading.Event()
        if not dry_run and not self._open():
            self._warn(f"RS232 port {device} not available ({self.last_error}); counting continues, "
                       "pulses resume when it is plugged in")
        self.q: queue.Queue = queue.Queue()
        self.sent = 0                            # pulses sent
        self.log: deque = deque(maxlen=200)      # (time, kind, pin) of the latest pulses (bounded: runs for weeks)
        self.worker = threading.Thread(target=self._run, daemon=True)
        self.worker.start()
        if not dry_run:
            threading.Thread(target=self._watch, daemon=True).start()

    @staticmethod
    def _warn(msg):
        print(f"[rs232] {msg}", file=sys.stderr, flush=True)

    # --- port handling (same sequence as usb_io_test.py)
    def _open(self) -> bool:
        port = find_port() if self.device == "auto" else self.device
        if not port:
            self.last_error = "port not found"
            return False
        s = serial.Serial(port=None, baudrate=self.baud, timeout=0, rtscts=False, dsrdtr=False, xonxoff=False)
        s.dtr, s.rts = self.idle_state[4], self.idle_state[7]  # requested before opening
        s.port = port
        try:
            s.open()
        except (serial.SerialException, OSError) as e:
            self.last_error = f"cannot open {port}: {e}"
            return False
        self.ser, self.port, self.dev = s, port, os.path.realpath(port)
        if self._opened:
            self.reopens += 1
            self._warn(f"port open again: {port} ({self.dev})")
        self._opened = True
        return True

    def _close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            except (serial.SerialException, OSError):
                pass
        self.ser = None

    def _gone(self) -> bool:
        """Has the adapter behind the open port dropped off (or come back as another device)?"""
        try:
            if os.path.realpath(self.port) != self.dev or not os.path.exists(self.dev):
                return True
            with self.lock:
                self.ser.dsr  # asks the driver; fails once the device is gone
            return False
        except (serial.SerialException, OSError, TypeError, AttributeError):
            return True

    def _watch(self):
        """Close the port as soon as the adapter drops off, reopen it as soon as it is back."""
        while not self.stopping.wait(0.5):
            if self.ser is not None and self._gone():
                self.drops += 1
                self._warn(f"adapter dropped off USB ({self.dev}); waiting for it to come back")
                with self.lock:
                    self._close()
            if self.ser is None:
                with self.lock:
                    if self.ser is None:
                        self._open()

    def _set(self, pin: int, state: bool):
        setattr(self.ser, OUTPUTS[pin], state)

    def status(self) -> dict:
        """Current outputs and inputs, e.g. {'DO1 pin 4': 0, 'DO2 pin 7': 0, 'DI1 pin 1': 1, 'DI2 pin 6': 0}."""
        if self.ser is None:
            return {}
        with self.lock:
            st = {f"DO{i} pin {p}": int(getattr(self.ser, a)) for i, (p, a) in enumerate(OUTPUTS.items(), 1)}
            st.update({f"{name} pin {p}": int(getattr(self.ser, a)) for p, (name, a) in INPUTS.items()})
        return st

    def health(self) -> dict:
        """For the UI: port name, whether it is open, the last error, the inputs, and pulses waiting."""
        if self.dry_run:
            return {"port": None, "open": False, "off": True, "waiting": self.q.qsize()}
        h = {"port": self.port, "open": self.ser is not None, "off": False, "waiting": self.q.qsize()}
        if self.ser is None:
            h["error"] = self.last_error
        else:
            try:
                h["inputs"] = self.inputs()
            except (serial.SerialException, OSError, TypeError, AttributeError):
                pass
        return h

    def inputs(self) -> dict:
        """The two digital inputs: {'DI1': bool (pin 1, DCD), 'DI2': bool (pin 6, DSR)}; {} if no port."""
        if self.ser is None:
            return {}
        with self.lock:
            return {name: bool(getattr(self.ser, a)) for _, (name, a) in INPUTS.items()}

    # --- pulses
    def _send(self, kind) -> str:
        """'sent', 'not sent' (could not switch on: may be sent again) or 'cut' (on, but the switch-off failed)."""
        pin, length = self.pins[kind], self.pulse_s[kind]
        if self.dry_run:
            time.sleep(length)
            return "sent"
        with self.lock:
            if self.ser is None and not self._open():
                return "not sent"
        active = not self.idle_state[pin]
        stage = "not sent"
        try:
            with self.lock:
                self._set(pin, active)
            stage = "cut"
            time.sleep(length)
            with self.lock:
                self._set(pin, not active)
            return "sent"
        except (serial.SerialException, OSError, AttributeError) as e:  # adapter gone (AttributeError: closed meanwhile)
            self.last_error = f"{self.port}: {e}"
            with self.lock:
                self._close()
            return stage

    def _done(self, ref, kind, outcome, due):
        if self.on_done is not None:
            try:
                self.on_done(ref, kind, outcome, round((time.monotonic() - due) * 1000, 1))
            except Exception as e:  # a reporting problem must never stop the pulses
                self._warn(f"output report failed: {e}")

    def _run(self):
        while (item := self.q.get()) is not None:
            kind, due, ref = item
            pin, tries = self.pins[kind], 0
            if self.dry_run:
                time.sleep(self.pulse_s[kind])
                self.sent += 1
                self._done(ref, kind, "off", due)
                time.sleep(self.gap_s)
                continue
            if time.monotonic() - due > self.stale_s:  # stuck behind other pulses for too long: it would be late
                self.expired += 1
                self.errors += 1
                self._warn(f"{kind.upper()} pulse (pin {pin}) dropped: it waited {time.monotonic() - due:.1f} s "
                           f"in the queue (more than {self.stale_s:.0f} s)")
                self._done(ref, kind, "expired", due)
                continue
            while True:
                t_on = time.monotonic()
                result = self._send(kind)
                if result == "cut":  # it was on: the receiver may have seen it, so sending again could double it
                    self.cut += 1
                    self._warn(f"{kind.upper()} pulse (pin {pin}) was cut short: the adapter dropped off while it "
                               f"was on ({self.last_error}); not sent again")
                if result != "not sent":
                    self.sent += 1
                    self.log.append((time.time(), kind, pin))
                    if tries:
                        self.late += 1
                        self._warn(f"{kind.upper()} pulse (pin {pin}) sent {time.monotonic() - due:.1f} s late, "
                                   f"after the adapter came back")
                    if self.on_done is not None:  # wait_ms: request -> switch-on
                        self.on_done(ref, kind, "cut" if result == "cut" else "late" if tries else "sent",
                                     round((t_on - due) * 1000, 1))
                    break
                tries += 1
                if tries == 1:
                    self._warn(f"could not send the {kind.upper()} pulse (pin {pin}): {self.last_error}; retrying")
                if time.monotonic() - due >= self.retry_s:
                    self.errors += 1
                    self._warn(f"{kind.upper()} pulse (pin {pin}) lost: the adapter did not come back within "
                               f"{self.retry_s:.0f} s")
                    self._done(ref, kind, "lost", due)
                    break
                time.sleep(0.2)
            time.sleep(self.gap_s)

    def pulse(self, kind: str, ref=None):
        """Queue a pulse: kind 'ok' or 'reject'; ref is handed back to on_done with the outcome."""
        self.q.put((kind, time.monotonic(), ref))

    def send_result(self, status: str, count: int, expected: int, ref=None) -> str:
        """Queue the pulse for a bag's result; returns the signal decided ('ok' / 'reject'), not whether it was
        sent: that comes later through on_done."""
        kind = "ok" if status == "OK" and count == expected else "reject"
        self.pulse(kind, ref)
        return kind

    def close(self, wait=True):
        """Stop the pulse thread and close the port with both outputs back in their idle state."""
        self.stopping.set()
        self.q.put(None)
        if wait:
            self.worker.join()
        if self.ser is not None:
            try:
                with self.lock:
                    for pin, state in self.idle_state.items():
                        self._set(pin, state)
            except (serial.SerialException, OSError):
                pass
        self._close()
