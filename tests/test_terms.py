from clipper.terms import mine_terms, window_caption
from clipper.types import Segment


def test_mine_terms_finds_names_in_title_and_chat():
    chat = ["NMAX bang"] * 10 + ["bang beli nmax"] * 2 + ["Windah lucu"] * 9 + ["gak seru bang"] * 50
    terms = mine_terms("Juragan Kosan Kos Simulator 3D", "", ["kos simulator"], chat, {})
    assert "NMAX" in terms and "Windah" in terms
    assert any("Juragan" in t for t in terms)


def test_mine_terms_skips_everyday_lowercase_words():
    terms = mine_terms("", "", [], ["gak seru bang"] * 50, {})
    assert not {"gak", "seru", "bang"} & {t.lower() for t in terms}


def test_mine_terms_puts_glossary_targets_first_and_caps():
    chat = [f"Nama{i}" for i in range(60) for _ in range(9)]
    terms = mine_terms("", "", [], chat, {"heif": "have"}, max_terms=10)
    assert terms[0] == "have" and len(terms) == 10
    assert len({t.lower() for t in terms}) == 10


def test_window_caption_keeps_overlap_and_drops_tags():
    segs = [Segment("sebelum", 0, 5), Segment("[musik] gue have", 9, 12), Segment("7 juta", 12, 15), Segment("sesudah", 30, 33)]
    assert window_caption(segs, 10, 14) == "gue have 7 juta"
