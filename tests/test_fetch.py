import inspect
import json
from pathlib import Path

from clipper.fetch import (
    extract_timestamps,
    parse_comments,
    parse_heatmap,
    parse_live_chat,
    parse_vtt,
)

FX = Path(__file__).parent / "fixtures"


def test_extract_timestamps_variants():
    assert extract_timestamps("lihat 12:34 dan 1:02:03") == [754.0, 3723.0]
    assert extract_timestamps("tidak ada timestamp") == []
    assert extract_timestamps("jam 12:75 salah") == []


def test_parse_live_chat_offsets_and_text():
    gen = parse_live_chat(FX / "chat.jsonl")
    assert inspect.isgenerator(gen)  # dibaca per baris, hemat memori
    msgs = [(m.t, m.author, m.text) for m in gen]
    assert msgs == [
        (12.5, "Budi", "wkwk 😂"),
        (13.0, "Ani", "mantap"),
        (14.0, "Cici", "gas"),  # superchat ikut; ticker dilewati
        (-5.0, "Dedi", "halo"),
    ]


def test_parse_comments_handles_null_likes():
    info = json.loads((FX / "info.json").read_text(encoding="utf-8"))
    cs = parse_comments(info)
    assert [(c.text[:5], c.likes) for c in cs] == [("Momen", 15), ("gak a", 2), ("balik", 0)]
    assert parse_comments({}) == []


def test_parse_heatmap_values():
    info = json.loads((FX / "info.json").read_text(encoding="utf-8"))
    assert parse_heatmap(info) == [(0.0, 30.0, 0.2), (30.0, 60.0, 1.0)]


def test_parse_heatmap_missing_returns_empty():
    assert parse_heatmap({}) == []
    assert parse_heatmap({"heatmap": None}) == []


def test_parse_vtt_dedupes_rolling_lines():
    segs = parse_vtt(FX / "sample.vtt")
    assert [(s.text, s.start, s.end) for s in segs] == [
        ("halo semua selamat", 1.0, 3.0),
        ("datang di podcast", 3.01, 5.0),
        ("akhir episode", 3600.0, 3602.5),
    ]
