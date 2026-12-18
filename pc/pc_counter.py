"""Run the board's counter (rk_count.py) unchanged on a PC (Windows or Linux without the NPU).

ui/server.js uses it for rk_count.py pipelines when the host is a PC (config/pipelines.json, model "pc").

- the NPU (rknnlite) is replaced by onnxruntime running the ONNX model the .rknn was converted from
  (same input size, same BGR 0-255 input, same outputs; float instead of int8)
- multiprocessing 'fork' -> 'spawn'; Linux-only signals ignored; the UI's view pipe (fd 3) handed to the
  post process explicitly; child processes end when the main process is gone
"""
import multiprocessing as mp
import os
import signal
import sys
import threading
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # the application folder (this file is in pc/)
sys.path.insert(0, str(HERE))


# --- fake rknnlite backed by onnxruntime ---------------------------------------------------------------------
class RKNNLite:
    def __init__(self, verbose=False):
        self.sess = None

    def load_rknn(self, path):
        """path: the .onnx model itself, or a .rknn name whose ONNX original is in models/onnx (same stem
        without the _int8... / _fp16... suffix). A missing model is an error, never a silent substitute."""
        import re

        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = 4
        p = Path(path)
        onnx = p if p.suffix == ".onnx" else HERE / "models" / "onnx" / (re.sub(r"_(int8|fp16).*$", "", p.stem) + ".onnx")
        if not onnx.is_file():
            raise FileNotFoundError(f"ONNX model {onnx} not found (for {path})")
        self.sess = ort.InferenceSession(str(onnx), o, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        return 0

    def init_runtime(self, *a, **k):
        return 0

    def inference(self, inputs, data_format="nhwc"):
        import numpy as np
        x = np.ascontiguousarray(inputs[0].transpose(0, 3, 1, 2), dtype=np.float32)
        return self.sess.run(None, {self.inp: x})

    def release(self):
        self.sess = None


api = types.ModuleType("rknnlite.api")
api.RKNNLite = RKNNLite
pkg = types.ModuleType("rknnlite")
pkg.api = api
sys.modules["rknnlite"], sys.modules["rknnlite.api"] = pkg, api

# --- no pyserial here: RS232 stays off (--serial none) -----------------------------------------------------
try:
    import serial  # noqa: F401
except ImportError:
    ser = types.ModuleType("serial")
    ser.SerialException = type("SerialException", (OSError,), {})

    def _no_port(*a, **k):
        raise ser.SerialException("pyserial is not installed on this PC")
    ser.Serial = _no_port
    sys.modules["serial"] = ser

# --- Linux-only bits -----------------------------------------------------------------------------------------
for k, name in enumerate(("SIGQUIT", "SIGUSR1", "SIGUSR2", "SIGKILL")):
    if not hasattr(signal, name):
        setattr(signal, name, 1000 + k)
_signal = signal.signal


def _sig(sig, handler):
    if sig == signal.SIGUSR1:  # "someone is watching": no signals on Windows, so the view is always on
        handler(sig, None)
        return None
    try:
        return _signal(sig, handler)
    except (ValueError, OSError):
        return None


signal.signal = _sig
import faulthandler  # noqa: E402
faulthandler.register = lambda *a, **k: None
_get_context = mp.get_context
mp.get_context = lambda method=None: _get_context("spawn")

import rk_count  # noqa: E402
from multiprocessing import reduction  # noqa: E402


def _watch_parent(ppid):
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, ppid)  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(h, 0xFFFFFFFF)
    os._exit(1)


def post_proc(args, *rest):
    threading.Thread(target=_watch_parent, args=(args.main_pid,), daemon=True).start()
    if getattr(args, "view_dup", None) is not None:
        import msvcrt
        args.view_fd = msvcrt.open_osfhandle(args.view_dup.detach(), 0)
        try:
            os.write(args.view_fd, b"")
        except OSError as e:
            print("view pipe not writable in the post process:", e, file=sys.stderr, flush=True)
    if os.environ.get("WIN_DEBUG"):
        print("post: view_fd", args.view_fd, "dup", getattr(args, "view_dup", None), file=sys.stderr, flush=True)
        _put = rk_count.ViewWriter.put
        def put(self, jpg, _n=[0]):
            _n[0] += 1
            if _n[0] in (1, 50):
                print("post: view frame", _n[0], len(jpg), file=sys.stderr, flush=True)
            return _put(self, jpg)
        rk_count.ViewWriter.put = put
    return _post(args, *rest)


def reader_proc_pyav(args, *rest):
    threading.Thread(target=_watch_parent, args=(args.main_pid,), daemon=True).start()
    return _reader(args, *rest)


_post, _reader = rk_count.post_proc, rk_count.reader_proc_pyav
rk_count.post_proc, rk_count.reader_proc_pyav = post_proc, reader_proc_pyav
rk_count.die_with_parent = lambda parent: None

if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv and argv[0].endswith("rk_count.py"):
        argv = argv[1:]
    if "--decoder" not in argv:
        argv += ["--decoder", "pyav"]  # no Rockchip hardware decoder here
    sys.argv = ["rk_count.py", *argv]
    import argparse
    _parse = argparse.ArgumentParser.parse_args

    def parse_args(self, *a, **k):
        ns = _parse(self, *a, **k)
        if getattr(ns, "view_fd", 0):  # hand the UI's pipe to the post process (spawned children inherit no fds)
            import msvcrt
            ns.view_dup = reduction.DupHandle(msvcrt.get_osfhandle(ns.view_fd), 0x120116)  # FILE_GENERIC_WRITE
        return ns
    argparse.ArgumentParser.parse_args = parse_args
    rk_count.main()
