from pathlib import Path

from clipper.config import load_style
from clipper.subtitles import _bgr, build_ass, chunk_words, subtitle_sheet
from clipper.transcribe import align_corrected
from clipper.types import Word

ROOT = Path(__file__).resolve().parents[1]
STYLE = load_style(ROOT / "config" / "style.yaml")


def seq(texts, step=0.3, gap_after=None):
    out, t = [], 0.0
    for i, x in enumerate(texts):
        out.append(Word(x, t, t + step))
        t += step + ((gap_after or {}).get(i, 0.0))
    return out


def dialogues(ass):
    return [ln for ln in ass.splitlines() if ln.startswith("Dialogue:")]


def test_chunk_words_limits_2_to_4():
    words = seq([f"k{i}" for i in range(9)])
    sizes = [len(c) for c in chunk_words(words)]
    assert sum(sizes) == 9
    assert all(2 <= n <= 4 for n in sizes), sizes


def test_chunk_breaks_on_pause():
    words = seq(["a", "b", "c", "d"], gap_after={1: 0.6})
    assert [[w.text for w in c] for c in chunk_words(words)] == [["a", "b"], ["c", "d"]]


def test_chunk_breaks_on_punctuation():
    words = seq(["Halo", "dunia.", "Ini", "tes"])
    assert [[w.text for w in c] for c in chunk_words(words)] == [["Halo", "dunia."], ["Ini", "tes"]]


def test_ass_margins_match_safe_zone():
    ass = build_ass([seq(["a", "b"])], STYLE)
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    style = next(ln for ln in ass.splitlines() if ln.startswith("Style:"))
    f = style[len("Style: "):].split(",")
    assert f[21] == str(round(1920 * 0.22))  # MarginV
    assert f[20] == str(round(1080 * 0.15))  # MarginR
    assert f[17] == "4" or f[16] == "4"  # outline


def test_ass_highlights_each_word_in_time():
    chunk = [Word("Halo", 0.0, 0.5), Word("dunia", 0.5, 1.0)]
    ev = dialogues(build_ass([chunk], STYLE))
    assert len(ev) == 2
    hl = "&H00D4FF&"  # #FFD400 dalam BGR
    assert ev[0].split(",")[1] == "0:00:00.00" and ev[0].split(",")[2] == "0:00:00.50"
    assert ev[1].split(",")[1] == "0:00:00.50" and ev[1].split(",")[2] == "0:00:01.00"
    assert ev[0].index(hl) < ev[0].index("Halo")
    assert ev[1].index(hl) > ev[1].index("Halo")  # kata pertama tidak lagi disorot
    assert ev[1].index(hl) < ev[1].index("dunia")


def test_ass_never_exceeds_two_lines():
    chunk = seq(["internasional", "pembangunan", "berkelanjutan", "masyarakat"])
    for ev in dialogues(build_ass([chunk], STYLE)):
        assert ev.count("\\N") <= 1


def test_subtitle_sheet_roundtrips_through_align():
    words = [Word("Halo", 0.0, 0.5), Word("dunia.", 0.5, 1.0), Word("Ini", 1.2, 1.4), Word("tes", 1.4, 1.8)]
    sheet = subtitle_sheet(words)
    assert align_corrected(words, sheet) == words


def _w(*spec):
    """Kata berurutan: teks, atau (teks, jeda_sebelum). Tiap kata 0.3 dtk."""
    out, t = [], 0.0
    for item in spec:
        text, gap = item if isinstance(item, tuple) else (item, 0.0)
        t += gap
        out.append(Word(text, round(t, 2), round(t + 0.3, 2)))
        t += 0.3
    return out


def _phrase_style():
    return load_style(ROOT / "config" / "style.yaml")


def test_phrases_break_on_pause_and_sentence_end():
    from clipper.subtitles import chunk_phrases

    ph = chunk_phrases(_w("gue", "bukan", "sombong.", "tapi", "kayak", ("gak", 0.8), "seru"), 6, 30)
    assert [[w.text for w in p] for p in ph] == [["gue", "bukan", "sombong."], ["tapi", "kayak"], ["gak", "seru"]]


def test_phrases_cap_words_and_chars():
    from clipper.subtitles import chunk_phrases

    words = _w(*["kata"] * 13)
    ph = chunk_phrases(words, 6, 30)
    assert all(len(p) <= 6 for p in ph) and sum(len(p) for p in ph) == 13
    assert all(len(" ".join(w.text for w in p)) <= 30 for p in ph)
    assert min(len(p) for p in ph) >= 2  # tak ada kata yatim


def test_phrase_ass_shows_whole_phrase_once():
    from clipper.subtitles import build_ass_phrases

    phrase = _w("gue", "bukan", "orang", "sombong", "guys")
    ass = build_ass_phrases([phrase], _phrase_style(), margin_v=800)
    events = [ln for ln in ass.splitlines() if ln.startswith("Dialogue:")]
    assert len(events) == 1
    import re

    text = re.sub(r"{[^}]*}", "", events[0].split(",,0,0,0,,", 1)[1]).replace("\\N", " ")
    assert text.split() == ["gue", "bukan", "orang", "sombong", "guys"]
    assert "\\t(" in events[0]  # animasi muncul
    assert "&H" not in events[0].split(",,0,0,0,,", 1)[1]  # tak ada sorotan tanpa kata kunci
    st = next(ln for ln in ass.splitlines() if ln.startswith("Style:")).split(",")
    assert st[21] == "800" and st[19] == st[20] == "60"


def test_phrase_ass_highlights_numbers_and_keywords_only():
    from clipper.subtitles import build_ass_phrases

    ass = build_ass_phrases([_w("mahal", "7", "juta", "guys")], _phrase_style(), keywords={"mahal"})
    ev = next(ln for ln in ass.splitlines() if ln.startswith("Dialogue:"))
    hl = "{\\c&H" + _bgr(_phrase_style().highlight) + "&}"
    assert ev.count(hl) == 3  # mahal, 7, juta
    assert hl + "guys" not in ev


def test_phrase_ass_never_overlaps_next_phrase():
    from clipper.subtitles import build_ass_phrases

    a, b = _w("satu", "dua"), [Word("tiga", 0.65, 1.0), Word("empat", 1.0, 1.4)]
    ass = build_ass_phrases([a, b], _phrase_style())
    ev = [ln for ln in ass.splitlines() if ln.startswith("Dialogue:")]
    assert ev[0].split(",")[2] <= ev[1].split(",")[1]


def test_phrase_ass_shrinks_font_for_long_line():
    from clipper.subtitles import build_ass_phrases

    ass = build_ass_phrases([_w("berdasarkan-objektivitas-panjang")], _phrase_style())
    ev = next(ln for ln in ass.splitlines() if ln.startswith("Dialogue:"))
    import re

    assert int(re.search(r"\\fs(\d+)", ev).group(1)) < _phrase_style().size


def test_phrases_split_long_runs_into_balanced_parts():
    from clipper.subtitles import chunk_phrases

    sizes = [len(p) for p in chunk_phrases(_w(*["kata"] * 13), 6, 30)]
    assert sizes == [5, 4, 4]
    assert [len(p) for p in chunk_phrases(_w(*["kata"] * 12), 6, 30)] == [6, 6]


def test_phrases_follow_commas_before_word_count():
    from clipper.subtitles import chunk_phrases

    ws = _w("enggak", "necessary", "gitu,", "bukan", "orang", "have", "enggak,", "maksud", "gue", "itu")
    got = [[w.text for w in p] for p in chunk_phrases(ws, 6, 30)]
    assert got == [["enggak", "necessary", "gitu,"], ["bukan", "orang", "have", "enggak,"], ["maksud", "gue", "itu"]]


def test_one_word_sentence_joins_the_next_phrase():
    from clipper.subtitles import chunk_phrases

    got = [[w.text for w in p] for p in chunk_phrases(_w("Nggak.", "seru", "banget", "gak", "sih"), 6, 30)]
    assert got == [["Nggak.", "seru", "banget", "gak", "sih"]]
