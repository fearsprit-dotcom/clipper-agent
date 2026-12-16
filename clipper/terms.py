"""Istilah khusus tiap video (nama, merek, kata Inggris) untuk membantu whisper dan koreksi kata."""
from __future__ import annotations

import re
from collections import Counter

from clipper.types import Segment

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9\-']{2,}")
_TITLE_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-']+")
_URL = re.compile(r"(?:https?://|www\.)\S+")
_TAG = re.compile(r"\[[^\]]*\]")
_MAX_TERM_LEN = 20
_SHOUT_SHARE = 0.4        # judul dengan >= sekian bagian kata kapital-semua dianggap berteriak, bukan istilah
_STOP = {"the", "and", "yang", "dan", "live", "part", "full", "hd", "for", "with", "ini", "itu"}
_MIN_CHAT_COUNT = 8       # istilah dari chat harus muncul sekurangnya sekian kali
_MIN_PROPER_SHARE = 0.6   # dan sebagian besar ditulis kapital (NMAX, Windah), bukan kata biasa


_ELONGATED = re.compile(r"(\w)\1{2,}|(\w{2,3}?)\2{2,}", re.IGNORECASE)   # NINJAAAAA, HAHAHAHA


def _junk(tok: str) -> bool:
    """Bukan istilah: ID acak/potongan URL (UCkszU2WH9gy..., W8IfY, I2A-AY) atau teriakan memanjang."""
    flips = sum(1 for a, b in zip(tok, tok[1:]) if a.islower() and b.isupper())
    has_digit = any(c.isdigit() for c in tok)
    mixed = any(c.islower() for c in tok) and any(c.isupper() for c in tok)
    return (
        len(tok) > _MAX_TERM_LEN or flips >= 2
        or tok.startswith("-") or tok.endswith("-")
        or (has_digit and mixed and len(tok) >= 5)
        or (has_digit and "-" in tok)
        or bool(_ELONGATED.search(tok))
    )


def _proper_looking(tok: str) -> bool:
    return tok.isupper() or tok[:1].isupper() or any(c.isdigit() for c in tok)


def _from_title(title: str) -> list[str]:
    toks = [t for t in _TITLE_WORD.findall(title) if not _junk(t)]
    alpha = [t for t in toks if t.isalpha()]
    shouting = bool(alpha) and sum(t.isupper() for t in alpha) / len(alpha) >= _SHOUT_SHARE
    return [
        t for t in toks
        if _proper_looking(t) and t.lower() not in _STOP and not (shouting and t.isalpha() and t.isupper())
    ]


def _from_description(description: str) -> list[str]:
    """Hanya kata kapital semua/berangka atau kapital yang berulang; URL dan ID acak dibuang."""
    toks = [t for t in _WORD.findall(_URL.sub(" ", description)) if not _junk(t)]
    cnt = Counter(t for t in toks if t[:1].isupper())
    out = [t for t in toks if t.isupper() or any(c.isdigit() for c in t) or cnt[t] >= 2]
    return [t for t in out if t.lower() not in _STOP]


def _from_chat(chat_texts: list[str]) -> list[str]:
    forms: dict[str, Counter] = {}
    for text in chat_texts:
        for tok in _WORD.findall(text):
            if _junk(tok):
                continue
            forms.setdefault(tok.lower(), Counter())[tok] += 1
    scored: list[tuple[int, str]] = []
    for low, c in forms.items():
        total = sum(c.values())
        form, top = c.most_common(1)[0]
        if total >= _MIN_CHAT_COUNT and _proper_looking(form) and top / total >= _MIN_PROPER_SHARE:
            if low not in _STOP:
                scored.append((total, form))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [form for _, form in scored]


def mine_terms(
    title: str, description: str, tags: list[str], chat_texts: list[str],
    glossary: dict[str, str], max_terms: int = 30,
) -> list[str]:
    """Daftar istilah untuk `hotwords` whisper.

    Urutan: tujuan glosarium (ejaan yang sudah pasti benar), judul, tag, chat (terbanyak dulu), deskripsi.
    """
    out: list[str] = []
    seen: set[str] = set()
    for group in (
        list(dict.fromkeys(glossary.values())), _from_title(title),
        [t for t in tags if t.strip() and not _junk(t)], _from_chat(chat_texts), _from_description(description),
    ):
        for term in group:
            key = term.lower()
            if key not in seen:
                seen.add(key)
                out.append(term)
    return out[:max_terms]


def window_caption(segments: list[Segment], start: float, end: float) -> str:
    """Teks caption YouTube yang beririsan dengan [start, end], tanpa penanda seperti [musik]."""
    texts = [s.text for s in segments if s.end > start and s.start < end]
    return " ".join(_TAG.sub(" ", " ".join(texts)).split())
