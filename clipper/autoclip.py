"""Clip otomatis dari link: analisis metadata -> unduh potongan puncak -> transkrip -> render -> ready/."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from clipper.analyze import analyze
from clipper.config import Machine, Scoring, Style
from clipper.crop import face_x_path, smooth_path
from clipper.post import PostText
from clipper.render import pick_encoder, render_clip
from clipper.runlocal import auto_post
from clipper.subtitles import build_ass_phrases, chunk_phrases
from clipper.types import Word
from clipper.upload import export_ready

_LEAD_S = 20.0    # mulai sekian detik sebelum jendela puncak
_TAIL_S = 25.0    # berakhir sekian detik setelah jendela puncak
_MIN_S, _MAX_S = 20.0, 60.0


def section_for(start: float, end: float, duration: float) -> tuple[float, float]:
    """Potongan video di sekitar jendela puncak [start, end], 20-60 detik, di dalam [0, duration]."""
    s = max(0.0, start - _LEAD_S)
    e = min(duration, end + _TAIL_S)
    if e - s < _MIN_S:  # dekat awal atau akhir video: lebarkan ke sisi yang masih ada
        if s == 0.0:
            e = min(duration, s + _MIN_S)
        else:
            s = max(0.0, e - _MIN_S)
    if e - s > _MAX_S:
        e = s + _MAX_S
    return float(s), float(e)


def auto_clip(
    url: str, work: Path, ready: Path, machine: Machine, scoring: Scoring, style: Style, *,
    fetcher: Callable, downloader: Callable, transcriber: Callable[[Path], list[Word]],
    max_clips: int | None = None, on_stage: Callable[[str], None] = lambda s: None,
) -> list[Path]:
    import json

    work = Path(work)
    on_stage("mengambil data video")
    info_file = Path(fetcher(url, work / "meta"))
    duration = float(json.loads(info_file.read_text(encoding="utf-8")).get("duration") or 0)
    if duration <= 0:
        raise RuntimeError("durasi video tidak diketahui")
    moments = analyze(info_file.parent, duration, scoring, top_n=scoring.top_n)["top_moments"]
    if not moments:
        raise RuntimeError("tidak ada momen menonjol di video ini (tanpa chat, komentar, atau most replayed)")

    encoder = pick_encoder(machine)
    chosen: list[tuple[float, float]] = []
    for m in moments:
        sec = section_for(m["start"], m["end"], duration)
        if all(sec[0] >= c[1] or sec[1] <= c[0] for c in chosen):
            chosen.append(sec)
        if len(chosen) >= (max_clips or machine.clips):
            break

    out: list[Path] = []
    for i, (s, e) in enumerate(chosen, start=1):
        d = work / f"clip{i}"
        d.mkdir(parents=True, exist_ok=True)
        on_stage(f"clip {i}/{len(chosen)}: mengunduh potongan")
        video = Path(downloader(url, s, e, d / "source.mp4"))
        on_stage(f"clip {i}/{len(chosen)}: transkrip")
        words = transcriber(video)
        phrases = chunk_phrases(words, style.max_words, style.max_chars) if words else []
        ass = d / "clip.ass"
        ass.write_text(build_ass_phrases(phrases, style), encoding="utf-8")
        on_stage(f"clip {i}/{len(chosen)}: render")
        render_clip(video, ass, d / "clip.mp4", 0.0, e - s, smooth_path(face_x_path(video, 0.0, e - s)), encoder)
        post: PostText = auto_post(words)
        out.append(export_ready(d / "clip.mp4", post, ready))
    return out
