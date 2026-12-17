"""Pemecahan video panjang per jam dan antrian job berbasis berkas (lokal per mesin)."""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from clipper.types import Candidate

_MIN_TAIL_S = 600


@dataclass(frozen=True)
class Job:
    id: str
    source: str
    start: float
    end: float


def split_chunks(duration: float, chunk_s: int = 3600, overlap_s: int = 120) -> list[tuple[float, float]]:
    starts = []
    s = 0
    while s < duration:
        starts.append(s)
        s += chunk_s
    if len(starts) >= 2 and duration - starts[-1] < _MIN_TAIL_S:
        starts.pop()
    chunks: list[tuple[float, float]] = []
    for i, s in enumerate(starts):
        last = i == len(starts) - 1
        end = duration if last else min(s + chunk_s + overlap_s, duration)
        chunks.append((s, end))
    return chunks


def _dir(queue_dir: Path, name: str) -> Path:
    d = Path(queue_dir) / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def enqueue(queue_dir: Path, source: str, duration: float, only: list[int] | None = None) -> list[Job]:
    pending = _dir(queue_dir, "pending")
    batch = uuid.uuid4().hex[:8]
    jobs: list[Job] = []
    for n, (start, end) in enumerate(split_chunks(duration), start=1):
        if only is not None and n not in only:
            continue
        job = Job(f"{batch}-{n:02d}", source, start, end)
        (pending / f"{job.id}.json").write_text(json.dumps(asdict(job)), encoding="utf-8")
        jobs.append(job)
    return jobs


def claim(queue_dir: Path, worker: str) -> Job | None:
    """Klaim satu job pending secara eksklusif.

    `os.open(..., O_CREAT|O_EXCL)` dipakai sebagai gerbang eksklusivitas, bukan `os.replace`: di Windows,
    `os.replace` terbukti (lewat uji nyata banyak thread) bisa melaporkan sukses di lebih dari satu thread
    untuk sumber yang sama, sehingga satu job bisa diklaim dua pekerja. `O_CREAT|O_EXCL` dijamin atomik
    lintas platform (dasar dari file lock), jadi hanya satu thread/proses yang berhasil membuat `target`.
    """
    pending, running = _dir(queue_dir, "pending"), _dir(queue_dir, "running")
    for _ in range(50):  # Windows: bisa gagal sesaat (sharing violation) walau berkas masih ada
        retry = False
        for f in sorted(pending.glob("*.json")):
            target = running / f.name
            try:
                fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                continue  # job ini sudah diklaim pekerja lain
            except OSError:
                retry = True
                continue
            try:
                data = f.read_bytes()
            except OSError:
                os.close(fd)
                try:
                    target.unlink()
                except OSError:
                    pass
                retry = True
                continue
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            try:
                f.unlink()
            except OSError:
                pass  # job tetap sah (target sudah tertulis); sisa berkas pending dibersihkan nanti
            return Job(**json.loads(data.decode("utf-8")))
        if not retry:
            break
        time.sleep(0.005)
    return None


def finish(queue_dir: Path, job: Job, ok: bool) -> None:
    running = _dir(queue_dir, "running")
    dest = _dir(queue_dir, "done" if ok else "failed")
    os.replace(running / f"{job.id}.json", dest / f"{job.id}.json")


def merge_candidates(per_chunk: list[list[Candidate]], top_n: int) -> list[Candidate]:
    everything = sorted((c for chunk in per_chunk for c in chunk), key=lambda c: c.score, reverse=True)
    kept: list[Candidate] = []
    for c in everything:
        if len(kept) >= top_n:
            break
        if any(c.start < k.end and c.end > k.start for k in kept):
            continue
        kept.append(c)
    return kept
