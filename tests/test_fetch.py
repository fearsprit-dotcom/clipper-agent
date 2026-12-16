import inspect
import json
from pathlib import Path

from clipper.fetch import (
    build_metadata_cmds,
    extract_timestamps,
    find_caption_file,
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


def test_metadata_commands_are_split_and_skip_translations():
    cmds = build_metadata_cmds("yt-dlp", "https://x", Path("out"))
    joined = [" ".join(c) for c in cmds]
    assert len(cmds) == 3  # info+komentar, caption asli, live chat: gagal satu tidak membatalkan yang lain
    assert not any("en.*" in j or "id.*" in j for j in joined)  # terjemahan otomatis memicu HTTP 429
    assert sum("--write-comments" in j for j in joined) == 1
    assert any(".*-orig" in j and "live_chat" not in j for j in joined)
    assert any("live_chat" in j and "--write-comments" not in j for j in joined)


def test_find_caption_file_follows_video_language(tmp_path):
    for n in ("v.en-orig.vtt", "v.id-orig.vtt", "v.id.vtt"):
        (tmp_path / n).write_text("WEBVTT", encoding="utf-8")
    assert find_caption_file(tmp_path, "id").name == "v.id-orig.vtt"
    assert find_caption_file(tmp_path, "id-ID").name == "v.id-orig.vtt"  # kode lokal dipotong
    assert find_caption_file(tmp_path, "fr").name == "v.en-orig.vtt"     # bahasa tak ada -> fallback


def test_find_caption_file_prefers_original(tmp_path):
    (tmp_path / "v.id.vtt").write_text("WEBVTT", encoding="utf-8")
    (tmp_path / "v.id-orig.vtt").write_text("WEBVTT", encoding="utf-8")
    assert find_caption_file(tmp_path).name == "v.id-orig.vtt"
    assert find_caption_file(tmp_path / "kosong") is None


def test_parse_vtt_dedupes_rolling_lines():
    segs = parse_vtt(FX / "sample.vtt")
    assert [(s.text, s.start, s.end) for s in segs] == [
        ("halo semua selamat", 1.0, 3.0),
        ("datang di podcast", 3.01, 5.0),
        ("akhir episode", 3600.0, 3602.5),
    ]
