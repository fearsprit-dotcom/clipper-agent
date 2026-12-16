from __future__ import annotations

import shutil
import subprocess

import pytest

from clipper.config import Style
from clipper.reviewer import ClipMeta, check_clip, silence_ratio
from clipper.types import Word

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg tidak ada")


def _style(**over) -> Style:
    base = dict(
        font="Arial", size=64, primary="#FFFFFF", highlight="#FFD600", outline=4,
        bottom_margin_pct=0.22, right_margin_pct=0.15,
    )
    base.update(over)
    return Style(**base)


def _chunk(words: list[str], start: float = 0.0) -> list[Word]:
    out = []
    t = start
    for w in words:
        out.append(Word(w, t, t + 0.3))
        t += 0.4
    return out


def _clean_meta(**over) -> ClipMeta:
    base = dict(
        start=10.0, end=40.0, starts_on_sentence=True, ends_on_sentence=True,
        chunks=[_chunk(["halo", "semua"])], style=_style(), silence_ratio=0.1,
    )
    base.update(over)
    return ClipMeta(**base)


def test_clean_clip_has_no_issues() -> None:
    assert check_clip(_clean_meta()) == []


def test_duration_issue_outside_bounds() -> None:
    meta = _clean_meta(start=10.0, end=20.0)
    codes = [i.code for i in check_clip(meta)]
    assert "DURATION" in codes


def test_cut_mid_sentence_issue() -> None:
    meta = _clean_meta(starts_on_sentence=False)
    codes = [i.code for i in check_clip(meta)]
    assert "CUT_MID_SENTENCE" in codes


def test_sub_too_long_issue() -> None:
    long_chunk = _chunk(["satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan"])
    meta = _clean_meta(chunks=[long_chunk], style=_style(max_words=6, max_chars=30))
    codes = [i.code for i in check_clip(meta)]
    assert "SUB_TOO_LONG" in codes


def test_sub_out_of_safe_zone_issue() -> None:
    meta = _clean_meta(style=_style(bottom_margin_pct=0.05, right_margin_pct=0.02))
    codes = [i.code for i in check_clip(meta)]
    assert "SUB_OUT_OF_SAFE_ZONE" in codes


def test_too_much_silence_issue() -> None:
    meta = _clean_meta(silence_ratio=0.6)
    codes = [i.code for i in check_clip(meta)]
    assert "TOO_MUCH_SILENCE" in codes


@needs_ffmpeg
def test_silence_ratio_detects_mostly_silent_clip(tmp_path) -> None:
    wav = tmp_path / "mostly_silent.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-filter_complex",
         "sine=frequency=440:d=2,volume=0.9[a];anullsrc=d=8[b];[a][b]concat=n=2:v=0:a=1",
         str(wav)], check=True,
    )
    ratio = silence_ratio(wav)
    assert ratio > 0.5
