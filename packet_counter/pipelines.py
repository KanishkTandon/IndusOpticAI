"""The pipelines this installation can run, from config/pipelines.json, checked before anything starts.

Audit F-014: one validated configuration instead of settings spread over code defaults, file names and the UI.
Each pipeline names its model, the program that runs it (runner), the hosts it can run on and its own settings.
Selecting a model in the UI selects its pipeline. A configuration that is wrong (unknown keys, a pipeline
whose mode its runner does not implement, RS232 on a runner that has none, arguments the server sets itself)
is rejected as a whole; a valid pipeline that cannot run on this host (model file missing, runtime not
installed) is listed with the reasons and cannot be started.

  python -m packet_counter.pipelines            human-readable check
  python -m packet_counter.pipelines --json     the same for ui/server.js

Host: "board" (the RK3566, NPU) or "pc" (a laptop/PC: ONNX Runtime or PyTorch); detected, or set with
INDUSOPTIC_HOST. MODEL (environment) replaces the board model of rk_count.py pipelines (the board's test copy).
Standard library only (Python 3.11+).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "pipelines.json"

HOSTS = ("board", "pc")
UNITS = ("bag", "tray")
# runner -> what it implements: the modes it can count, whether it drives RS232, the options it takes and the
# Python modules it needs per host
RUNNERS = {
    "rk_count.py": {"modes": {"post-pack"}, "rs232": True, "options": {"belt", "rotate"},
                    "needs": {"board": ["rknnlite", "numpy", "cv2", "av", "serial"],
                              "pc": ["onnxruntime", "numpy", "cv2", "av"]}},
    "tray_count.py": {"modes": {"pre-pack"}, "rs232": False, "options": {"belt"},
                      "needs": {"pc": ["torch", "numpy", "cv2", "av"]}},
}
KEYS = {"id", "name", "unit", "mode", "description", "runner", "model", "hosts", "sample", "sample_note",
        "expected", "rs232", "options", "args"}
REQUIRED = {"id", "name", "unit", "mode", "description", "runner", "model", "hosts", "expected"}
MODEL_KEYS = {"name", "detail", "board", "pc", "exp"}
# set by the server for every run: a pipeline may not set them itself
SERVER_ARGS = {"--source", "--csv", "--events", "--view-fd", "--expected", "--serial", "--model", "--append",
               "--first-bag-id", "--realtime", "--belt", "--rotate", "--ckpt", "--exp"}


class ConfigError(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def host_kind() -> str:
    h = os.environ.get("INDUSOPTIC_HOST", "").strip().lower()
    if h in HOSTS:
        return h
    try:
        if sys.platform.startswith("linux") and b"rockchip" in Path("/proc/device-tree/compatible").read_bytes():
            return "board"
    except OSError:
        pass
    return "pc"


def validate(cfg) -> list[str]:
    """Problems with the configuration itself (independent of the host). Empty = valid."""
    bad = []
    if not isinstance(cfg, dict):
        return ["the configuration must be a JSON object"]
    if cfg.get("version") != 1:
        bad.append("version must be 1")
    extra = set(cfg) - {"version", "default", "pipelines"}
    if extra:
        bad.append(f"unknown top-level keys: {sorted(extra)}")
    ps = cfg.get("pipelines")
    if not isinstance(ps, list) or not ps:
        return bad + ["'pipelines' must be a non-empty list"]
    ids = []
    for n, p in enumerate(ps, 1):
        where = f"pipeline {n}"
        if not isinstance(p, dict):
            bad.append(f"{where}: must be an object")
            continue
        where = f"pipeline '{p.get('id', n)}'"
        miss = REQUIRED - set(p)
        if miss:
            bad.append(f"{where}: missing {sorted(miss)}")
            continue
        if set(p) - KEYS:
            bad.append(f"{where}: unknown keys {sorted(set(p) - KEYS)}")
        if not isinstance(p["id"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", p["id"]):
            bad.append(f"{where}: id must be lower-case letters, digits or '-'")
        ids.append(p["id"])
        for k in ("name", "description"):
            if not isinstance(p[k], str) or not p[k].strip():
                bad.append(f"{where}: {k} must be a non-empty text")
        if p["unit"] not in UNITS:
            bad.append(f"{where}: unit must be one of {UNITS}")
        r = RUNNERS.get(p["runner"])
        if r is None:
            bad.append(f"{where}: runner must be one of {sorted(RUNNERS)}")
            continue
        if p["mode"] not in r["modes"]:
            bad.append(f"{where}: {p['runner']} does not implement mode '{p['mode']}' (it does {sorted(r['modes'])})")
        hosts = p["hosts"]
        if not isinstance(hosts, list) or not hosts or any(h not in HOSTS for h in hosts):
            bad.append(f"{where}: hosts must be a non-empty list of {HOSTS}")
            hosts = []
        for h in hosts:
            if h not in r["needs"]:
                bad.append(f"{where}: {p['runner']} cannot run on host '{h}'")
        m = p["model"]
        if not isinstance(m, dict) or not isinstance(m.get("name"), str) or not m.get("name"):
            bad.append(f"{where}: model needs a name")
        else:
            if set(m) - MODEL_KEYS:
                bad.append(f"{where}: unknown model keys {sorted(set(m) - MODEL_KEYS)}")
            for h in hosts:
                if not isinstance(m.get(h), str) or not m[h]:
                    bad.append(f"{where}: model has no file for host '{h}'")
            if p["runner"] == "tray_count.py" and not m.get("exp"):
                bad.append(f"{where}: tray_count.py needs the model's YOLOX settings file (model.exp)")
        e = p["expected"]
        if not isinstance(e, int) or isinstance(e, bool) or not 1 <= e <= 500:
            bad.append(f"{where}: expected must be a whole number 1-500")
        if not isinstance(p.get("rs232", False), bool):
            bad.append(f"{where}: rs232 must be true or false")
        elif p.get("rs232") and not r["rs232"]:
            bad.append(f"{where}: {p['runner']} has no RS232 output; set rs232 to false")
        opts = p.get("options", [])
        if not isinstance(opts, list) or set(opts) - r["options"]:
            bad.append(f"{where}: options must be a list from {sorted(r['options'])}")
        args = p.get("args", [])
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            bad.append(f"{where}: args must be a list of texts")
        else:
            clash = sorted({a.split("=")[0] for a in args} & SERVER_ARGS)
            if clash:
                bad.append(f"{where}: args may not set {clash} (the server sets them)")
        for k in ("sample", "sample_note"):
            if k in p and not isinstance(p[k], str):
                bad.append(f"{where}: {k} must be a text")
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        bad.append(f"duplicate pipeline ids: {dup}")
    if "default" in cfg and cfg["default"] not in ids:
        bad.append(f"default '{cfg['default']}' is not a pipeline id")
    return bad


def load(path: Path | str = CONFIG) -> dict:
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError([f"{path} not found"]) from None
    except json.JSONDecodeError as e:
        raise ConfigError([f"{path}: not valid JSON ({e})"]) from None
    bad = validate(cfg)
    if bad:
        raise ConfigError(bad)
    return cfg


def model_file(p: dict, host: str) -> str | None:
    f = p["model"].get(host)
    if host == "board" and p["runner"] == "rk_count.py" and os.environ.get("MODEL"):
        f = os.environ["MODEL"]
    return f


def check(p: dict, host: str, root: Path = ROOT) -> list[str]:
    """Why this pipeline cannot run on this host (empty: it can)."""
    why = []
    if host not in p["hosts"]:
        return [f"runs on the {' / '.join(p['hosts'])} only; this is the {host}"]
    if not (root / p["runner"]).is_file():
        why.append(f"program {p['runner']} is missing")
    f = model_file(p, host)
    if f and not (root / f).is_file():
        why.append(f"model file {f} is missing")
    exp = p["model"].get("exp")
    if exp and not (root / exp).is_file():
        why.append(f"model settings {exp} are missing")
    if p["runner"] == "tray_count.py" and not (root / "training" / "third_party" / "YOLOX" / "yolox").is_dir():
        why.append("YOLOX source (training/third_party/YOLOX) is missing")
    for mod in RUNNERS[p["runner"]]["needs"].get(host, []):
        if importlib.util.find_spec(mod) is None:
            why.append(f"Python module '{mod}' is not installed")
    return why


def report(path: Path | str = CONFIG, host: str | None = None, root: Path = ROOT) -> dict:
    host = host or host_kind()
    try:
        cfg = load(path)
    except ConfigError as e:
        return {"host": host, "valid": False, "errors": e.problems, "pipelines": [], "default": None}
    out = []
    for p in cfg["pipelines"]:
        why = check(p, host, root)
        sample = p.get("sample")
        out.append({**p, "options": p.get("options", []), "args": p.get("args", []), "rs232": p.get("rs232", False),
                    "model_file": model_file(p, host) if host in p["hosts"] else None,
                    "available": not why, "problems": why,
                    "sample_available": bool(sample) and (root / sample).is_file()})
    return {"host": host, "valid": True, "errors": [], "pipelines": out,
            "default": cfg.get("default", cfg["pipelines"][0]["id"])}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the pipelines in config/pipelines.json for this host.")
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--host", choices=HOSTS, help="check for this host instead of the detected one")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rep = report(a.config, a.host)
    if a.json:
        print(json.dumps(rep))
    else:
        if not rep["valid"]:
            print("configuration NOT valid:")
            for e in rep["errors"]:
                print("  -", e)
        for p in rep["pipelines"]:
            state = "ready" if p["available"] else "NOT available: " + "; ".join(p["problems"])
            print(f"{p['id']:6s} {p['name']} ({p['model']['name']}) on the {rep['host']}: {state}")
    return 0 if rep["valid"] else 2


if __name__ == "__main__":
    sys.exit(main())
