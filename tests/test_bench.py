from __future__ import annotations

from pathlib import Path

from clipper.bench import pick_settings, write_machine
from clipper.config import load_machine


def test_pick_settings_low_ram_uses_small_and_parallel_1() -> None:
    m = pick_settings(cpu_threads=8, ram_gb=7.6, has_qsv=False)
    assert m.whisper_model == "small"
    assert m.parallel == 1
    assert m.encoder == "libx264"


def test_pick_settings_uses_qsv_when_available() -> None:
    assert pick_settings(8, 7.6, has_qsv=True).encoder == "h264_qsv"


def test_pick_settings_big_machine_gets_more() -> None:
    m = pick_settings(cpu_threads=16, ram_gb=32.0, has_qsv=False)
    assert m.whisper_model == "medium"
    assert m.parallel == 2


def test_write_machine_roundtrip(tmp_path: Path) -> None:
    m = pick_settings(8, 7.6, True)
    path = tmp_path / "machine.yaml"
    write_machine(path, m)
    assert load_machine(path) == m
