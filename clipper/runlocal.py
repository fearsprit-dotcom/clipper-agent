"""`run-local`: seluruh alur untuk file video lokal, tanpa jaringan (chat/komentar/heatmap YouTube tidak ada)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from clipper.config import Machine, Scoring, Style
from clipper.crop import face_x_path, smooth_path
from clipper.post import PostText, write_post
from clipper.render import pick_encoder, render_clip
from clipper.scoring import combine, pick_candidates
from clipper.signals import audio_signal
from clipper.subtitles import build_ass_phrases, chunk_phrases
from clipper.types import Candidate, Segment, Word

_SENTENCE_END = (".", "?", "!")
_GAP_S = 0.6


def probe_duration(media: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def segments_from_words(words: list[Word]) -> list[Segment]:
    """Kelompokkan kata jadi 'kalimat' sederhana: putus di tanda baca akhir atau jeda panjang."""
    segs: list[Segment] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        end_here = w.text.endswith(_SENTENCE_END) or (nxt is not None and nxt.start - w.end > _GAP_S)
        if end_here or nxt is None:
            segs.append(Segment(" ".join(x.text for x in cur), cur[0].start, cur[-1].end))
            cur = []
    return segs


def auto_post(words: list[Word]) -> PostText:
    """Teks postingan sederhana tanpa agent: dipakai hanya oleh `run-local` (otomatis penuh)."""
    text = " ".join(w.text for w in words).strip()
    head = " ".join(w.text for w in words[:8]).strip()
    return PostText(
        hook=head or "Momen ini.",
        title=(head[:60] or "Clip baru"),
        caption=text or "(tidak ada transkrip)",
        hashtags=["fyp", "viral"],
    )


def _words_in(words: list[Word], c: Candidate) -> list[Word]:
    return [
        Word(w.text, w.start - c.start, min(w.end, c.end) - c.start)
        for w in words if c.start <= w.start < c.end
    ]


def run_local(
    video: Path, out_root: Path, machine: Machine, scoring: Scoring, style: Style,
    words: list[Word],
) -> list[Path]:
    """Pilih kandidat dari sinyal audio saja (tanpa chat/komentar/heatmap), lalu render tiap clip + post.txt."""
    duration = probe_duration(video)
    segments = segments_from_words(words)
    audio = audio_signal(video, duration, scoring.window_s)
    scores = combine({"audio": audio}, scoring.weights, n=len(audio))
    candidates = pick_candidates(scores, segments, scoring, scoring.top_n)

    out_root.mkdir(parents=True, exist_ok=True)
    encoder = pick_encoder(machine)
    out_dirs: list[Path] = []
    for i, c in enumerate(candidates[: machine.clips], start=1):
        clip_dir = out_root / f"clip{i}"
        clip_dir.mkdir(parents=True, exist_ok=True)
        clip_words = _words_in(words, c)
        phrases = chunk_phrases(clip_words, style.max_words, style.max_chars) if clip_words else []
        ass_text = build_ass_phrases(phrases, style)
        ass_path = clip_dir / "clip.ass"
        ass_path.write_text(ass_text, encoding="utf-8")
        crop_x = smooth_path(face_x_path(video, c.start, c.end))
        render_clip(video, ass_path, clip_dir / "clip.mp4", c.start, c.end, crop_x, encoder)
        write_post(clip_dir / "post.txt", auto_post(clip_words))
        out_dirs.append(clip_dir)
    return out_dirs
