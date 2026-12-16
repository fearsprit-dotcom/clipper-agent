from __future__ import annotations

from pathlib import Path

from clipper.config import Machine
from clipper.manager import adjust, propose, run_stage, write_report
from clipper.run import Run


def _machine(**over) -> Machine:
    base = dict(
        whisper_model="medium", encoder="libx264", parallel=1, clips=5,
        budgets={"transcribe": 300.0, "render": 180.0},
    )
    base.update(over)
    return Machine(**base)


def test_retry_stops_after_two_retries(tmp_path: Path) -> None:
    run = Run.create(tmp_path, "src")
    calls = []

    def always_fails(machine: Machine) -> None:
        calls.append(machine)
        raise RuntimeError("gagal terus")

    try:
        run_stage(run, "transcribe", always_fails, _machine(), retries=2)
        assert False, "harus melempar error"
    except RuntimeError:
        pass

    assert len(calls) == 3  # percobaan awal + 2 retry


def test_run_stage_returns_result_on_success(tmp_path: Path) -> None:
    run = Run.create(tmp_path, "src")

    def ok(machine: Machine) -> str:
        return "selesai"

    assert run_stage(run, "render", ok, _machine()) == "selesai"
    assert run.stages["render"]["status"] == "ok"


def test_adjust_downgrades_whisper_on_overrun() -> None:
    m = adjust(_machine(whisper_model="medium"), "transcribe", overrun=50.0)
    assert m.whisper_model == "small"


def test_adjust_no_change_without_overrun() -> None:
    m = _machine(whisper_model="medium")
    assert adjust(m, "transcribe", overrun=-10.0) == m


def test_adjust_never_below_min_clips() -> None:
    m = _machine(clips=3, encoder="h264_qsv")
    m2 = adjust(m, "render", overrun=30.0)
    assert m2.clips >= 3


def test_adjust_caps_parallel_at_two() -> None:
    m = _machine(parallel=4, encoder="h264_qsv")
    m2 = adjust(m, "render", overrun=30.0)
    assert m2.parallel <= 2


def test_report_lists_timings_and_failures(tmp_path: Path) -> None:
    run = Run.create(tmp_path, "src")
    try:
        with run.stage("fetch"):
            pass
    except Exception:
        pass
    try:
        with run.stage("transcribe"):
            raise RuntimeError("whisper gagal")
    except RuntimeError:
        pass

    report_path = tmp_path / "report.md"
    write_report(run, report_path)
    text = report_path.read_text(encoding="utf-8")

    assert "fetch" in text
    assert "transcribe" in text and "whisper gagal" in text


def test_propose_does_not_modify_existing_files(tmp_path: Path) -> None:
    existing = tmp_path / "clipper" / "scoring.py"
    existing.parent.mkdir(parents=True)
    existing.write_text("ORIGINAL", encoding="utf-8")

    proposal = tmp_path / "proposals" / "2026-12-16-ubah-bobot.md"
    propose("Naikkan bobot audio jadi 0.15 karena ...", proposal)

    assert existing.read_text(encoding="utf-8") == "ORIGINAL"
    assert proposal.exists()
    assert "Naikkan bobot audio" in proposal.read_text(encoding="utf-8")
