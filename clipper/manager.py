"""Manager: jalankan tahap dengan coba-ulang, sesuaikan parameter operasional, tulis laporan dan usulan."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Callable, TypeVar

from clipper.config import Machine
from clipper.run import Run

T = TypeVar("T")

MIN_CLIPS = 3
MAX_PARALLEL = 2


def adjust(machine: Machine, stage: str, overrun: float) -> Machine:
    """Turunkan beban hanya bila tahap melebihi anggaran. Hanya parameter operasional yang disentuh."""
    if overrun <= 0:
        return machine
    if stage == "transcribe" and machine.whisper_model == "medium":
        return replace(machine, whisper_model="small")
    if stage == "render":
        changes: dict = {}
        if machine.encoder != "h264_qsv":
            changes["encoder"] = "h264_qsv"
        else:
            changes["clips"] = max(MIN_CLIPS, machine.clips - 1)
        if machine.parallel > MAX_PARALLEL:
            changes["parallel"] = MAX_PARALLEL
        return replace(machine, **changes)
    return machine


def run_stage(
    run: Run, name: str, fn: Callable[[Machine], T], machine: Machine, retries: int = 2,
) -> T:
    """Jalankan `fn(machine)` sebagai tahap `name`; bila gagal, sesuaikan mesin dan coba lagi (maks `retries`)."""
    attempt = 0
    while True:
        try:
            with run.stage(name):
                return fn(machine)
        except Exception:
            if attempt >= retries:
                raise
            elapsed = float(run.stages[name]["seconds"])
            overrun = elapsed - machine.budgets.get(name, elapsed)
            machine = adjust(machine, name, overrun)
            attempt += 1


def write_report(run: Run, path: Path) -> None:
    lines = [f"# Laporan proses", "", f"Sumber: {run.source}", "", "## Waktu per tahap", ""]
    for name, info in run.stages.items():
        lines.append(f"- {name}: {float(info['seconds']):.1f}s ({info['status']})")
    failures = {k: v for k, v in run.stages.items() if v.get("status") == "error"}
    lines += ["", "## Kegagalan", ""]
    if failures:
        lines += [f"- {k}: {v.get('error', '')}" for k, v in failures.items()]
    else:
        lines.append("Tidak ada.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def propose(change: str, path: Path) -> None:
    """Catat usulan perubahan permanen (prompt, skrip, bobot). Tidak pernah mengubah kode atau prompt yang ada."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(change.rstrip("\n") + "\n")
