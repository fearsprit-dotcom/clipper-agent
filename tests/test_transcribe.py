from pathlib import Path
from clipper.transcribe import align_corrected, apply_glossary
from clipper.types import Word


def W(text, s, e):
    return Word(text, s, e)


def check_timeline(words):
    for a, b in zip(words, words[1:]):
        assert b.start >= a.start - 1e-9, "start harus menaik"
        assert a.end <= b.start + 1e-9, "tidak boleh tumpang tindih"
    for w in words:
        assert w.end >= w.start


def test_apply_glossary_whole_words_only():
    g = {"wa": "WhatsApp", "wa tsap": "WhatsApp"}
    assert apply_glossary("wa dan kawa", g) == "WhatsApp dan kawa"
    assert apply_glossary("Wa Tsap bagus", g) == "WhatsApp bagus"


def test_align_corrected_same_count_keeps_timing():
    words = [W("halo", 0.0, 0.5), W("dunia", 0.5, 1.0)]
    out = align_corrected(words, "Halo, Dunia!")
    assert [(w.text, w.start, w.end) for w in out] == [("Halo,", 0.0, 0.5), ("Dunia!", 0.5, 1.0)]


def test_align_corrected_replace_one_to_one_keeps_individual_timing():
    words = [W("halo", 0.0, 1.0), W("dunia", 1.0, 2.0)]
    out = align_corrected(words, "hai dunia")
    assert (out[0].text, out[0].start, out[0].end) == ("hai", 0.0, 1.0)


def test_align_corrected_word_count_mismatch():
    words = [W("saya", 0.0, 0.4), W("makan", 0.4, 0.9), W("nasi", 0.9, 1.3), W("lalu", 1.3, 1.6), W("tidur", 1.6, 2.0)]
    corrected = "aku sedang makan nasi goreng tidur"  # +2 kata, -1 kata ("lalu"), "saya"->"aku"
    out = align_corrected(words, corrected)
    assert [w.text for w in out] == corrected.split()
    check_timeline(out)
    assert out[0].start >= 0.0 - 1e-9 and out[-1].end <= 2.0 + 0.5


def test_align_corrected_only_insertions_and_deletions():
    words = [W("a", 0.0, 1.0), W("b", 1.0, 2.0)]
    out = align_corrected(words, "a x y b")
    assert [w.text for w in out] == ["a", "x", "y", "b"]
    check_timeline(out)
    out2 = align_corrected(words, "b")
    assert [w.text for w in out2] == ["b"]
    check_timeline(out2)


def test_align_corrected_empty_text_returns_empty():
    assert align_corrected([W("a", 0.0, 1.0)], "   ") == []
    assert align_corrected([], "halo") == []


def test_transcribe_passes_hotwords(monkeypatch):
    import faster_whisper

    from clipper.transcribe import transcribe_clip

    seen = {}

    class Fake:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, media, **kw):
            seen.update(kw)
            return [], None

    monkeypatch.setattr(faster_whisper, "WhisperModel", Fake)
    transcribe_clip(Path("x.mp4"), "small", "id", hotwords=["have", "NMAX"])
    assert seen["hotwords"] == "have, NMAX" and seen["language"] == "id"
    transcribe_clip(Path("x.mp4"), "small", "id")
    assert seen["hotwords"] is None


def test_hotwords_are_capped_in_length(monkeypatch):
    import faster_whisper

    from clipper.transcribe import transcribe_clip

    seen = {}

    class Fake:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, media, **kw):
            seen.update(kw)
            return [], None

    monkeypatch.setattr(faster_whisper, "WhisperModel", Fake)
    transcribe_clip(Path("x.mp4"), "small", "id", hotwords=[f"istilah{i:02d}" for i in range(60)])
    assert len(seen["hotwords"]) <= 160
    assert not seen["hotwords"].endswith(("," , " ", "istilah"))  # tidak terpotong di tengah kata
    assert seen["hotwords"].startswith("istilah00, istilah01")
