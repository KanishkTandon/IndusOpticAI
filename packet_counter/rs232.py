"""Bag result pulses on the USB-RS232 adapter's modem-control lines, with pyserial.

The port is opened exactly as in usb_io_test.py, the I/O test that was verified on the line:
9600 baud, no flow control (rtscts / dsrdtr / xonxoff all off), and DTR / RTS requested False *before*
the port is opened, so the outputs never start switched on.

  DO1 = pin 4 (DTR) output: reject (red: CHECK / SHORT / OVER), default 500 ms pulse
  DO2 = pin 7 (RTS) output: OK (green), default 100 ms pulse
  DI1 = pin 1 (DCD) input,  DI2 = pin 6 (DSR) input,  pin 5 = ground

Between pulses both outputs rest in their idle state (normally False). A pin listed in invert_pins rests
True and is switched False for a pulse, for receivers wired the other way round.
Pulses are sent from their own thread, so they never hold up the video pipeline. If the adapter is
unplugged, a pulse that cannot be sent is logged and the port is reopened before the next one.
device="auto" picks the first USB serial port.
"""
from __future__ import annotations

import glob
import queue
import sys
import threading
import time

import serial  # pyserial

OUTPUTS = {4: "dtr", 7: "rts"}            # pin -> pyserial attribute
INPUTS = {1: ("DI1", "cd"), 6: ("DI2", "dsr")}
BAUD_RATE = 9600


def find_port() -> str | None:
    ports = sorted(glob.glob("/dev/serial/by-id/*")) + sorted(glob.glob("/dev/ttyUSB*")) + sorted(glob.glob("/dev/ttyACM*"))
    return ports[0] if ports else None


class PulseOutput:
    def __init__(self, device="auto", ok_pin=7, reject_pin=4, ok_ms=100, reject_ms=500, gap_ms=100,
                 dry_run=False, invert_pins=()):
        for p in (ok_pin, reject_pin, *invert_pins):
            if p not in OUTPUTS:
                raise ValueError(f"pin {p} is not an output; the outputs are pins 4 (DTR) and 7 (RTS)")
        if ok_pin == reject_pin:
            raise ValueError("OK and reject need different pins")
        self.device, self.gap_s, self.dry_run = device, gap_ms / 1000, dry_run
        self.pins = {"ok": ok_pin, "reject": reject_pin}
        self.pulse_s = {"ok": ok_ms / 1000, "reject": reject_ms / 1000}
        self.idle_state = {p: p in invert_pins for p in OUTPUTS}  # unused output rests False
        self.ser: serial.Serial | None = None
        self.port = None
        self.lock = threading.Lock()
        self.errors, self.last_error = 0, "port not found"
        self.reopens, self._opened = 0, False  # reopens = the adapter came back after dropping off USB
        if not dry_run and not self._open():
            self._warn(f"RS232 port {device} not available ({self.last_error}); counting continues, "
                       "pulses resume when it is plugged in")
        self.q: queue.Queue = queue.Queue()
        self.log: list[tuple[float, str, int]] = []  # (time, kind, pin) of every pulse sent
        self.worker = threading.Thread(target=self._run, daemon=True)
        self.worker.start()

    @staticmethod
    def _warn(msg):
        print(f"[rs232] {msg}", file=sys.stderr, flush=True)

    # --- port handling (same sequence as usb_io_test.py)
    def _open(self) -> bool:
        port = find_port() if self.device == "auto" else self.device
        if not port:
            self.last_error = "port not found"
            return False
        s = serial.Serial(port=None, baudrate=BAUD_RATE, timeout=0, rtscts=False, dsrdtr=False, xonxoff=False)
        s.dtr, s.rts = self.idle_state[4], self.idle_state[7]  # requested before opening
        s.port = port
        try:
            s.open()
        except (serial.SerialException, OSError) as e:
            self.last_error = f"cannot open {port}: {e}"
            return False
        self.ser, self.port = s, port
        self.reopens += self._opened
        self._opened = True
        return True

    def _close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            except (serial.SerialException, OSError):
                pass
        self.ser = None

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

    def inputs(self) -> dict:
        """The two digital inputs: {'DI1': bool (pin 1, DCD), 'DI2': bool (pin 6, DSR)}; {} if no port."""
        if self.ser is None:
            return {}
        with self.lock:
            return {name: bool(getattr(self.ser, a)) for _, (name, a) in INPUTS.items()}

    # --- pulses
    def _send(self, kind) -> bool:
        pin, length = self.pins[kind], self.pulse_s[kind]
        if self.dry_run:
            time.sleep(length)
            return True
        if self.ser is None and not self._open():
            return False
        active = not self.idle_state[pin]
        try:
            with self.lock:
                self._set(pin, active)
            time.sleep(length)
            with self.lock:
                self._set(pin, not active)
            return True
        except (serial.SerialException, OSError) as e:  # adapter unplugged: reopen before the next pulse
            self.last_error = f"{self.port}: {e}"
            self._close()
            return False

    def _run(self):
        while (kind := self.q.get()) is not None:
            pin = self.pins[kind]
            if self._send(kind):
                self.log.append((time.time(), kind, pin))
            else:
                self.errors += 1
                self._warn(f"could not send the {kind.upper()} pulse (pin {pin}): {self.last_error}")
            time.sleep(self.gap_s)

    def pulse(self, kind: str):
        """Queue a pulse: kind 'ok' or 'reject'."""
        self.q.put(kind)

    def send_result(self, status: str, count: int, expected: int) -> str:
        kind = "ok" if status == "OK" and count == expected else "reject"
        self.pulse(kind)
        return kind

    def close(self, wait=True):
        """Stop the pulse thread and close the port with both outputs back in their idle state."""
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
