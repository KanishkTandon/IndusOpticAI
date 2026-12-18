"""Audit F-014: the pipeline configuration is validated as a whole before anything starts.

  python tests/test_pipelines.py
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from packet_counter import pipelines as pl  # noqa: E402

GOOD = json.loads(pl.CONFIG.read_text(encoding="utf-8"))


def bad(change):
    cfg = copy.deepcopy(GOOD)
    change(cfg)
    return pl.validate(cfg)


def test_shipped_config_is_valid():
    assert pl.validate(GOOD) == [], pl.validate(GOOD)
    assert [p["id"] for p in GOOD["pipelines"]] == ["bag", "group", "tray"]


def test_unknown_and_missing_keys():
    assert any("unknown keys" in e for e in bad(lambda c: c["pipelines"][0].update(colour="red")))
    assert any("missing" in e for e in bad(lambda c: c["pipelines"][0].pop("runner")))
    assert any("unknown top-level" in e for e in bad(lambda c: c.update(extra=1)))


def test_mode_the_runner_does_not_implement():
    errs = bad(lambda c: c["pipelines"][next(i for i, p in enumerate(c["pipelines"]) if p["id"] == "tray")].update(mode="post-pack"))  # tray_count.py is pre-pack only
    assert any("does not implement mode" in e for e in errs), errs


def test_rs232_on_runner_without_it():
    errs = bad(lambda c: c["pipelines"][next(i for i, p in enumerate(c["pipelines"]) if p["id"] == "tray")].update(rs232=True))
    assert any("no RS232 output" in e for e in errs), errs


def test_host_without_model_file_or_runtime():
    errs = bad(lambda c: c["pipelines"][next(i for i, p in enumerate(c["pipelines"]) if p["id"] == "tray")].update(hosts=["pc", "board"]))  # no board model, no board runtime
    assert any("cannot run on host 'board'" in e for e in errs), errs
    assert any("no file for host 'board'" in e for e in errs), errs


def test_args_the_server_sets_are_refused():
    errs = bad(lambda c: c["pipelines"][next(i for i, p in enumerate(c["pipelines"]) if p["id"] == "tray")]["args"].extend(["--expected", "24"]))
    assert any("may not set" in e for e in errs), errs


def test_expected_range_and_duplicates_and_default():
    assert any("expected" in e for e in bad(lambda c: c["pipelines"][0].update(expected=0)))
    assert any("expected" in e for e in bad(lambda c: c["pipelines"][0].update(expected=True)))
    assert any("duplicate" in e for e in bad(lambda c: c["pipelines"][next(i for i, p in enumerate(c["pipelines"]) if p["id"] == "tray")].update(id="bag")))
    assert any("default" in e for e in bad(lambda c: c.update(default="nope")))


def test_report_lists_why_a_pipeline_cannot_run():
    rep = pl.report(host="board", root=Path(tempfile.mkdtemp()))  # empty folder: nothing installed
    assert rep["valid"]
    tray = next(p for p in rep["pipelines"] if p["id"] == "tray")
    assert not tray["available"] and "runs on the pc only" in tray["problems"][0], tray["problems"]
    group = next(p for p in rep["pipelines"] if p["id"] == "group")
    assert not group["available"] and any("model file" in w for w in group["problems"]), group["problems"]
    bag = next(p for p in rep["pipelines"] if p["id"] == "bag")
    assert not bag["available"] and any("rk_count.py is missing" in w for w in bag["problems"]), bag["problems"]


def test_broken_file_is_reported_not_raised():
    f = Path(tempfile.mkdtemp()) / "p.json"
    f.write_text("{not json", encoding="utf-8")
    rep = pl.report(f, host="pc")
    assert not rep["valid"] and "not valid JSON" in rep["errors"][0], rep


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print(name, "ok")
    print("all passed")
