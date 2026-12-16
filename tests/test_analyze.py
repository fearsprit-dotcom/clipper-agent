from __future__ import annotations

import shutil
from pathlib import Path

from clipper.analyze import analyze
from clipper.config import load_scoring

FIX = Path(__file__).parent / "fixtures"
CFG = load_scoring(Path(__file__).resolve().parents[1] / "config" / "scoring.yaml")


def _meta(tmp_path: Path) -> Path:
    shutil.copy(FIX / "info.json", tmp_path / "abc.info.json")
    shutil.copy(FIX / "chat.jsonl", tmp_path / "abc.live_chat.json")
    shutil.copy(FIX / "sample.vtt", tmp_path / "abc.id-orig.vtt")
    return tmp_path


def test_analyze_reports_formula_from_config(tmp_path: Path) -> None:
    out = analyze(_meta(tmp_path), 60.0, CFG)
    assert out["formula"]["weights"] == CFG.weights
    assert out["formula"]["window_s"] == CFG.window_s


def test_analyze_has_signal_curve_per_window(tmp_path: Path) -> None:
    out = analyze(_meta(tmp_path), 60.0, CFG)
    n = 6  # 60 dtk / jendela 10 dtk
    assert len(out["windows"]) == n
    w = out["windows"][0]
    assert {"start", "end", "score", "signals"} <= set(w)
    assert out["signals_present"]["chat"] is True


def test_analyze_top_moments_sorted_with_reason(tmp_path: Path) -> None:
    out = analyze(_meta(tmp_path), 60.0, CFG)
    top = out["top_moments"]
    assert top and top == sorted(top, key=lambda m: m["score"], reverse=True)
    assert top[0]["reason"]


def test_analyze_top_words_counts_caption_and_ignores_stopwords(tmp_path: Path) -> None:
    out = analyze(_meta(tmp_path), 60.0, CFG)
    words = {w["word"]: w["count"] for w in out["top_words"]}
    assert "podcast" in words
    assert "yang" not in words and "di" not in words


def test_analyze_podcast_without_chat_still_works(tmp_path: Path) -> None:
    (tmp_path / "x.info.json").write_text('{"duration": 60}', encoding="utf-8")
    out = analyze(tmp_path, 60.0, CFG)
    assert out["signals_present"]["chat"] is False
    assert len(out["windows"]) == 6


def test_analyze_marks_audio_and_content_unavailable_without_video(tmp_path: Path) -> None:
    out = analyze(_meta(tmp_path), 60.0, CFG)
    assert out["signals_present"]["audio"] is False
    assert out["signals_present"]["konten"] is False
