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
    names = ["Andi", "Budi", "Citra", "Dewi", "Eko", "Fajar", "Gita", "Hadi", "Indra", "Joko", "Kiki", "Lina"]
    chat = [n for n in names for _ in range(9)]
    terms = mine_terms("", "", [], chat, {"heif": "have"}, max_terms=10)
    assert terms[0] == "have" and len(terms) == 10
    assert len({t.lower() for t in terms}) == 10


def test_window_caption_keeps_overlap_and_drops_tags():
    segs = [Segment("sebelum", 0, 5), Segment("[musik] gue have", 9, 12), Segment("7 juta", 12, 15), Segment("sesudah", 30, 33)]
    assert window_caption(segs, 10, 14) == "gue have 7 juta"


def test_mine_terms_ignores_urls_and_random_ids():
    desc = "Subscribe https://youtube.com/channel/UCkszU2WH9gy1mb0dV-11UJg UCkszU2WH9gy1mb0dV-11UJg KsIfY6LzFoLM6AKanYDQAg"
    chat = ["bGlzdGVuIGhlcmU9Z3J1cHM"] * 20  # token acak berulang di chat pun bukan istilah
    terms = mine_terms("", desc, ["p2w"], chat, {})
    assert all(len(t) <= 20 for t in terms)
    assert not any("UCksz" in t or "KsIfY" in t or "bGlz" in t for t in terms)
    assert "p2w" in terms  # tag yang wajar tetap dipakai


def test_mine_terms_ignores_shouted_title_words():
    terms = mine_terms("AKU BIKIN KOS KOSAN DI INDONESIA.... Juragan Kosan Kos Simulator 3D", "", [], [], {})
    assert "Juragan" in terms and "Simulator" in terms and "3D" in terms
    assert not {"AKU", "BIKIN", "INDONESIA"} & set(terms)


def test_mine_terms_keeps_caps_in_normal_title():
    assert "GTA" in mine_terms("Main GTA V Hari Ini", "", [], [], {})


def test_mine_terms_drops_short_id_fragments_and_elongations():
    desc = "lihat I2A-AY dan W8IfY juga A8MfY- gF1Xp serta GTA"
    chat = ["NINJAAAAA"] * 12 + ["HAHAHAHA"] * 12 + ["NMAX"] * 12
    terms = mine_terms("", desc, [], chat, {})
    assert "NMAX" in terms and "GTA" in terms
    assert not {"I2A-AY", "W8IfY", "A8MfY-", "gF1Xp", "NINJAAAAA", "HAHAHAHA"} & set(terms)


def test_mine_terms_puts_tags_before_chat():
    chat = ["Windah"] * 12
    terms = mine_terms("", "", ["kos simulator"], chat, {})
    assert terms.index("kos simulator") < terms.index("Windah")
