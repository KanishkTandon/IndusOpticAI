"""PulseOutput tests with a simulated USB-RS232 adapter that drops off USB and comes back (no hardware needed).

  python tests/test_rs232.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import serial  # noqa: E402
except ImportError:  # no pyserial here (e.g. a PC): the adapter is simulated anyway, only the exception is needed
    import types
    serial = types.ModuleType("serial")
    serial.SerialException = type("SerialException", (OSError,), {})
    serial.Serial = None
    sys.modules["serial"] = serial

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

    @property
    def cd(self):  # DI1 (pin 1)
        self._check()
        return True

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


# --- audit F-011 / F-012: each pulse's real outcome is reported against its bag, stale pulses are dropped

def outcomes(**kw):
    got = []
    out = make(on_done=lambda ref, kind, outcome, wait_ms: got.append((ref, kind, outcome, wait_ms)), **kw)
    return out, got


def test_outcome_sent():
    out, got = outcomes()
    assert out.send_result("OK", 30, 30, ref=7) == "ok"       # the decided signal, returned at once
    assert wait_for(lambda: len(got) == 1)
    ref, kind, outcome, wait_ms = got[0]
    assert (ref, kind, outcome) == (7, "ok", "sent"), got
    assert 0 <= wait_ms < 200, wait_ms                        # request -> switch-on
    out.close()


def test_outcome_late_then_lost():
    out, got = outcomes(retry_s=1.0)
    usb.drop()
    out.pulse("reject", ref=1)
    assert wait_for(lambda: len(got) == 1, 3)
    assert got[0][2] == "lost", got
    out.pulse("reject", ref=2)
    time.sleep(0.4)
    usb.back()
    assert wait_for(lambda: len(got) == 2, 3)
    assert got[1][:3] == (2, "reject", "late"), got
    out.close()


def test_outcome_cut():
    out, got = outcomes()
    out.pulse("reject", ref=3)
    time.sleep(0.04)
    usb.drop()
    assert wait_for(lambda: len(got) == 1, 3)
    assert got[0][2] == "cut", got
    usb.back()
    out.close()


def test_stale_pulse_expires():
    """A pulse stuck behind others for longer than stale_s is dropped, not sent late (F-012)."""
    out, got = outcomes(stale_s=0.15)
    for ref in range(1, 5):                                   # 4 rejects of 100 ms + 20 ms gaps, queued at once
        out.pulse("reject", ref=ref)
    assert wait_for(lambda: len(got) == 4, 5)
    by_ref = {r: o for r, _, o, _ in got}
    assert by_ref[1] == "sent" and by_ref[2] == "sent", got  # waited 0 and ~0.12 s
    assert by_ref[3] == "expired" and by_ref[4] == "expired", got
    assert out.expired == 2 and out.errors == 2 and out.sent == 2, (out.expired, out.errors, out.sent)
    out.close()


def test_dry_run_reports_off_and_health():
    got = []
    out = rs.PulseOutput("none", dry_run=True, ok_ms=10, reject_ms=10, gap_ms=0,
                         on_done=lambda ref, kind, outcome, wait_ms: got.append((ref, outcome)))
    out.pulse("ok", ref=5)
    assert wait_for(lambda: got == [(5, "off")]), got
    assert out.health()["off"] is True
    out.close()


def test_health_shows_port_state():
    out = make()
    h = out.health()
    assert h["open"] and h["port"] == BY_ID and h["inputs"] == {"DI1": True, "DI2": False}, h
    usb.drop()
    assert wait_for(lambda: not out.health()["open"], 2)
    assert "error" in out.health()
    usb.back()
    assert wait_for(lambda: out.health()["open"], 2)
    out.close()


if __name__ == "__main__":
    for f in (test_normal_pulse, test_drop_then_back_resends, test_drop_mid_run_watcher_reopens,
              test_adapter_stays_away_pulse_lost, test_drop_while_on_not_doubled, test_no_late_pulses_when_retry_off,
              test_outcome_sent, test_outcome_late_then_lost, test_outcome_cut, test_stale_pulse_expires,
              test_dry_run_reports_off_and_health, test_health_shows_port_state):
        f()
        print(f.__name__, "ok")
    print("all passed")
