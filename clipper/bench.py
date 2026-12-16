"""Pilih pengaturan per mesin (whisper, encoder, paralelisme) dari spesifikasi yang terdeteksi."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path

import yaml

from clipper.config import Machine

_BUDGETS = {"fetch": 60.0, "score": 120.0, "download": 120.0, "transcribe": 300.0, "render": 180.0}


def pick_settings(cpu_threads: int, ram_gb: float, has_qsv: bool) -> Machine:
    big = ram_gb >= 16
    return Machine(
        whisper_model="medium" if big else "small",
        encoder="h264_qsv" if has_qsv else "libx264",
        parallel=2 if big and cpu_threads >= 8 else 1,
        clips=5,
        budgets=dict(_BUDGETS),
    )


def write_machine(path: Path, machine: Machine) -> None:
    data = {
        "whisper_model": machine.whisper_model,
        "encoder": machine.encoder,
        "parallel": machine.parallel,
        "clips": machine.clips,
        "budgets": {k: float(v) for k, v in machine.budgets.items()},
    }
    Path(path).write_text("# dibuat oleh `python -m clipper bench`\n" + yaml.safe_dump(data), encoding="utf-8")


def detect_ram_gb() -> float:
    class _Mem(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    mem = _Mem()
    mem.dwLength = ctypes.sizeof(_Mem)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
    return mem.ullTotalPhys / 1024**3


def detect_settings() -> Machine:
    from clipper.render import _encoder_works

    return pick_settings(os.cpu_count() or 4, detect_ram_gb(), _encoder_works("h264_qsv"))
