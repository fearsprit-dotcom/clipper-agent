from pathlib import Path

from clipper.config import load_style
from clipper.subtitles import build_ass, chunk_words, subtitle_sheet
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
