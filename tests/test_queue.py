from __future__ import annotations

import threading
from pathlib import Path

from clipper.queue import claim, enqueue, finish, merge_candidates, split_chunks
from clipper.types import Candidate


def test_split_chunks_2h() -> None:
    assert split_chunks(7200) == [(0, 3720), (3600, 7200)]


def test_split_short_video_single_chunk() -> None:
    assert split_chunks(1800) == [(0, 1800)]


def test_split_tiny_tail_merged() -> None:
    assert split_chunks(3800) == [(0, 3800)]


def test_enqueue_only_selected_chunks(tmp_path: Path) -> None:
    jobs = enqueue(tmp_path, "src.mp4", 7200, only=[2])
    assert len(jobs) == 1
    assert (jobs[0].start, jobs[0].end) == (3600, 7200)
    assert len(list((tmp_path / "pending").glob("*.json"))) == 1


def test_claim_is_exclusive_under_threads(tmp_path: Path) -> None:
    for _ in range(10):
        enqueue(tmp_path, "src.mp4", 7200)
    claimed: list[str] = []
    lock = threading.Lock()

    def worker(name: str) -> None:
        while True:
            job = claim(tmp_path, name)
            if job is None:
                return
            with lock:
                claimed.append(job.id)

    threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(claimed) == 20
    assert len(set(claimed)) == 20


def test_finish_moves_job_file(tmp_path: Path) -> None:
    enqueue(tmp_path, "src.mp4", 1800)
    job = claim(tmp_path, "w")
    assert job is not None
    finish(tmp_path, job, ok=True)
    assert (tmp_path / "done" / f"{job.id}.json").exists()
    assert not (tmp_path / "running" / f"{job.id}.json").exists()

    enqueue(tmp_path, "src2.mp4", 1800)
    job2 = claim(tmp_path, "w")
    finish(tmp_path, job2, ok=False)
    assert (tmp_path / "failed" / f"{job2.id}.json").exists()


def test_merge_candidates_drops_overlap_keeps_best() -> None:
    a = Candidate(start=3650, end=3700, score=50.0)
    b = Candidate(start=3660, end=3710, score=80.0)  # tumpang tindih dengan a, skor lebih tinggi
    c = Candidate(start=100, end=150, score=60.0)
    merged = merge_candidates([[a, c], [b]], top_n=5)
    assert b in merged and a not in merged and c in merged
    assert [x.score for x in merged] == [80.0, 60.0]


def test_claim_survives_transient_read_error_on_pending_file(tmp_path: Path, monkeypatch) -> None:
    """Windows bisa mengunci sesaat suatu berkas; baca harus dicoba ulang, job tidak boleh hilang."""
    import pathlib

    enqueue(tmp_path, "src.mp4", 1800)
    real_read_bytes = pathlib.Path.read_bytes
    calls = {"n": 0}

    def flaky_read_bytes(self, *a, **k):
        if self.suffix == ".json" and (tmp_path / "pending") in self.parents and calls["n"] == 0:
            calls["n"] += 1
            raise PermissionError("sharing violation sesaat")
        return real_read_bytes(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "read_bytes", flaky_read_bytes)
    job = claim(tmp_path, "w")
    assert job is not None
    assert (tmp_path / "running" / f"{job.id}.json").exists()


def test_claim_never_leaves_a_half_claimed_file_behind(tmp_path: Path, monkeypatch) -> None:
    """Bila baca gagal setelah berkas klaim dibuat, berkas kosong itu dibersihkan, bukan tertinggal selamanya."""
    import pathlib

    enqueue(tmp_path, "src.mp4", 1800)
    real_read_bytes = pathlib.Path.read_bytes

    def always_fails(self, *a, **k):
        if self.suffix == ".json" and (tmp_path / "pending") in self.parents:
            raise PermissionError("terkunci terus")
        return real_read_bytes(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "read_bytes", always_fails)
    assert claim(tmp_path, "w") is None
    assert list((tmp_path / "running").glob("*.json")) == []
