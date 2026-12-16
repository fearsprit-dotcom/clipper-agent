"""Pemeriksa kualitas clip sebelum masuk ready/: durasi, batas kalimat, subtitle, dan keheningan."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from clipper.config import Style
from clipper.types import Word

_DURATION_RANGE = (20.0, 60.0)
_MIN_BOTTOM_MARGIN_PCT = 0.15
_MIN_RIGHT_MARGIN_PCT = 0.08
_MAX_SILENCE_RATIO = 0.4


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    fatal: bool


@dataclass(frozen=True)
class ClipMeta:
    start: float
    end: float
    starts_on_sentence: bool
    ends_on_sentence: bool
    chunks: list[list[Word]]
    style: Style
    silence_ratio: float


def _chunk_chars(chunk: list[Word]) -> int:
    return len(" ".join(w.text for w in chunk))


def check_clip(meta: ClipMeta) -> list[Issue]:
    issues: list[Issue] = []
    duration = meta.end - meta.start
    lo, hi = _DURATION_RANGE
    if not (lo <= duration <= hi):
        issues.append(Issue(
            "DURATION", f"durasi {duration:.1f}s di luar rentang {lo:.0f}-{hi:.0f}s", True,
        ))

    if not (meta.starts_on_sentence and meta.ends_on_sentence):
        issues.append(Issue(
            "CUT_MID_SENTENCE", "clip mulai atau berakhir di tengah kalimat", True,
        ))

    for chunk in meta.chunks:
        if len(chunk) > meta.style.max_words or _chunk_chars(chunk) > meta.style.max_chars:
            issues.append(Issue(
                "SUB_TOO_LONG",
                f"tampilan subtitle terlalu panjang ({len(chunk)} kata): {' '.join(w.text for w in chunk)}",
                False,
            ))
            break

    if meta.style.bottom_margin_pct < _MIN_BOTTOM_MARGIN_PCT or \
            meta.style.right_margin_pct < _MIN_RIGHT_MARGIN_PCT:
        issues.append(Issue(
            "SUB_OUT_OF_SAFE_ZONE",
            "margin subtitle terlalu dekat ke tepi bawah/kanan (area UI TikTok)", False,
        ))

    if meta.silence_ratio > _MAX_SILENCE_RATIO:
        issues.append(Issue(
            "TOO_MUCH_SILENCE", f"rasio diam {meta.silence_ratio:.0%} di atas ambang {_MAX_SILENCE_RATIO:.0%}", True,
        ))

    return issues


_SILENCE_RE = re.compile(
    r"silence_start:\s*([\d.]+)|silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)"
)


def _duration(media: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def silence_ratio(media: Path) -> float:
    """Proporsi durasi yang hening, lewat filter `silencedetect` ffmpeg."""
    total = _duration(media)
    if total <= 0:
        return 0.0
    r = subprocess.run(
        ["ffmpeg", "-nostats", "-loglevel", "info", "-i", str(media),
         "-af", "silencedetect=noise=-30dB:d=0.3", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    silent = 0.0
    for m in _SILENCE_RE.finditer(r.stderr):
        if m.group(3):
            silent += float(m.group(3))
    return min(1.0, silent / total)
