import time

import pytest

from clipper.run import Run


def test_stage_records_duration(tmp_path):
    run = Run.create(tmp_path, source="https://youtu.be/x")
    with run.stage("fetch"):
        time.sleep(0.05)
    t = run.timings()
    assert 0.04 <= t["fetch"] < 1.0
    assert run.stages["fetch"]["status"] == "ok"


def test_stage_records_error_and_reraises(tmp_path):
    run = Run.create(tmp_path, source="x")
    with pytest.raises(ValueError):
        with run.stage("score"):
            raise ValueError("boom")
    assert run.stages["score"]["status"] == "error"
    assert "boom" in run.stages["score"]["error"]


def test_run_json_survives_reload(tmp_path):
    run = Run.create(tmp_path, source="file.mp4")
    with run.stage("render"):
        pass
    again = Run.load(run.dir)
    assert again.source == "file.mp4"
    assert "render" in again.timings()
    assert again.dir == run.dir


def test_two_runs_get_distinct_dirs(tmp_path):
    a = Run.create(tmp_path, source="a")
    b = Run.create(tmp_path, source="b")
    assert a.dir != b.dir
