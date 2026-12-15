"""PulseOutput tests with a simulated USB-RS232 adapter that drops off USB and comes back (no hardware needed).

  python tests/test_rs232.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import serial  # noqa: E402

import packet_counter.rs232 as rs  # noqa: E402

BY_ID = "/dev/serial/by-id/usb-Prolific-port0"


class USB:
    """The adapter: plugged in as /dev/ttyUSB<n>, or gone. Each reconnect gets the next number."""

    def __init__(self):
        self.dev, self.n, self.opens, self.lines = "/dev/ttyUSB0", 0, [], []

    def drop(self):
        self.dev = None

    def back(self):
        self.n += 1
        self.dev = f"/dev/ttyUSB{self.n}"


usb = USB()


class FakeSerial:
    def __init__(self, port=None, baudrate=9600, **kw):
        self.port, self.baudrate, self._dev, self._dtr, self._rts = port, baudrate, None, False, False

    def _check(self):
        if self._dev is None or self._dev != usb.dev:
            raise serial.SerialException("[Errno 5] Input/output error")

    def open(self):
        if usb.dev is None:
            raise serial.SerialException("could not open port: No such file or directory")
        self._dev = usb.dev
        usb.opens.append((self._dev, self.baudrate))

    def close(self):
        self._dev = None

    @property
    def dsr(self):
        self._check()
        return False

    def __setattr__(self, name, value):
        if name in ("dtr", "rts"):
            if self.__dict__.get("_dev") is not None:
                self._check()
                usb.lines.append((time.monotonic(), name, value))
            self.__dict__["_" + name] = value
        else:
            self.__dict__[name] = value


rs.serial.Serial = FakeSerial
rs.os.path.realpath = lambda p: usb.dev if (p == BY_ID and usb.dev) else p
rs.os.path.exists = lambda p: p == usb.dev


def make(**kw):
    global usb
    usb = USB()
    return rs.PulseOutput(BY_ID, ok_ms=50, reject_ms=100, gap_ms=20, **kw)


def wait_for(cond, timeout=5.0):
    t0 = time.monotonic()
    while not cond() and time.monotonic() - t0 < timeout:
        time.sleep(0.02)
    return cond()


def test_normal_pulse():
    out = make()
    out.pulse("ok")
    assert wait_for(lambda: len(out.log) == 1)
    assert usb.opens == [("/dev/ttyUSB0", 0)], usb.opens          # opened once, at baud 0 (no lamp flash)
    assert [(a, v) for _, a, v in usb.lines] == [("rts", True), ("rts", False)], usb.lines
    out.close()


def test_drop_then_back_resends():
    out = make()
    usb.drop()
    out.pulse("reject")                       # due while the adapter is gone
    time.sleep(1.0)
    usb.back()                                # comes back as ttyUSB1
    assert wait_for(lambda: len(out.log) == 1), "pulse was not re-sent"
    assert out.late == 1 and out.errors == 0, (out.late, out.errors)
    assert ("/dev/ttyUSB1", 0) in usb.opens
    out.close()


def test_drop_mid_run_watcher_reopens():
    out = make()
    usb.drop()
    assert wait_for(lambda: out.drops == 1, 2), "watcher did not notice the drop"
    usb.back()
    assert wait_for(lambda: out.reopens == 1, 2), "watcher did not reopen"
    out.pulse("ok")                           # straight through, nothing late
    assert wait_for(lambda: len(out.log) == 1)
    assert out.late == 0 and out.errors == 0
    out.close()


def test_adapter_stays_away_pulse_lost():
    out = make(retry_s=1.0)
    usb.drop()
    out.pulse("reject")
    assert wait_for(lambda: out.errors == 1, 3), "pulse should be counted lost"
    usb.back()
    out.pulse("ok")                           # later pulses work again
    assert wait_for(lambda: len(out.log) == 1, 3)
    out.close()


def test_drop_while_on_not_doubled():
    """The adapter drops off while a pulse is on: the receiver may already have seen it, so it is not sent again
    (that could count as two rejects)."""
    out = make()
    out.pulse("reject")                       # 100 ms
    time.sleep(0.04)
    usb.drop()                                # while it is on
    time.sleep(0.6)
    usb.back()
    time.sleep(1.5)
    switched_on = [a for _, a, v in usb.lines if v]
    assert switched_on == ["dtr"], usb.lines
    assert out.cut == 1 and out.late == 0 and out.errors == 0 and out.sent == 1, (out.cut, out.late, out.errors)
    out.close()


def test_no_late_pulses_when_retry_off():
    """retry_s=0 (for a reject gate): a pulse that cannot be sent on time is lost, never sent late."""
    out = make(retry_s=0)
    usb.drop()
    out.pulse("reject")
    assert wait_for(lambda: out.errors == 1, 2)
    usb.back()
    time.sleep(1.0)
    assert out.sent == 0 and not [1 for _, a, v in usb.lines if v], usb.lines
    out.close()


if __name__ == "__main__":
    for f in (test_normal_pulse, test_drop_then_back_resends, test_drop_mid_run_watcher_reopens,
              test_adapter_stays_away_pulse_lost, test_drop_while_on_not_doubled, test_no_late_pulses_when_retry_off):
        f()
        print(f.__name__, "ok")
    print("all passed")
