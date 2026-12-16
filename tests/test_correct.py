from clipper.correct import check_correction, disagreements
from clipper.types import Word


def ws(text):
    return [Word(t, i * 0.5, i * 0.5 + 0.4) for i, t in enumerate(text.split())]


def test_disagreements_show_both_sources_with_time():
    d = disagreements(ws("bukan orang heif mahal 7 juta"), "bukan orang have mahal R juta")
    assert [(x["whisper"], x["caption"]) for x in d] == [("heif", "have"), ("7", "R")]
    assert d[0]["start"] == 1.0


def test_disagreements_ignore_informal_spelling_and_punctuation():
    assert disagreements(ws("gue gak tahu, kaya gitu"), "gua enggak tahu kayak gitu") == []


def test_disagreements_empty_without_caption():
    assert disagreements(ws("halo semua"), "") == []


def test_check_accepts_words_from_either_source_terms_or_small_spelling_fix():
    w = ws("bukan orang heif tetem mahal 7 juta enmac")
    assert check_correction(w, "bukan orang have tetep mahal, 7 juta NMAX", "bukan orang have tetap mahal R juta", ["NMAX"]) == []


def test_check_rejects_invented_word_and_number():
    w = ws("harga motor 7 juta murah sekali")
    p = check_correction(w, "harga motor 9 juta murah banget", "", [])
    assert any("9" in x for x in p) and any("banget" in x for x in p)
    assert check_correction(w, "harga motor 9 juta murah banget", "", [], allow=["9", "banget"]) == []


def test_check_rejects_dropped_or_empty_text():
    w = ws("satu dua tiga empat lima enam tujuh delapan")
    assert check_correction(w, "satu dua tiga", "", [])
    assert check_correction(w, "", "", [])
