"""Koreksi kata: bandingkan whisper dengan caption YouTube dan tolak koreksi yang mengarang."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from clipper.types import Word

# Ejaan santai yang setara; bukan salah dengar, jadi tidak dilaporkan sebagai perbedaan.
_SAME = {
    "gua": "gue", "gak": "enggak", "nggak": "enggak", "ngga": "enggak", "ga": "enggak",
    "kaya": "kayak", "tetap": "tetep", "dapat": "dapet", "teman": "temen",
}
_MIN_SIMILAR = 0.75
_MAX_LENGTH_CHANGE = 0.25


def _norm(token: str) -> str:
    t = re.sub(r"\W", "", token.lower())
    return _SAME.get(t, t)


def _tokens(text: str) -> list[str]:
    return [t for t in text.split() if _norm(t)]


def disagreements(words: list[Word], caption: str) -> list[dict]:
    """Bagian yang berbeda antara whisper dan caption, dengan waktunya. Kosong bila tak ada caption."""
    cap = _tokens(caption)
    ws = [w for w in words if _norm(w.text)]
    if not cap or not ws:
        return []
    sm = SequenceMatcher(a=[_norm(w.text) for w in ws], b=[_norm(t) for t in cap], autojunk=False)
    return [
        {
            "start": round(ws[min(i1, len(ws) - 1)].start, 2),
            "whisper": " ".join(w.text for w in ws[i1:i2]),
            "caption": " ".join(cap[j1:j2]),
        }
        for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"
    ]


def check_correction(
    words: list[Word], corrected: str, caption: str, terms: list[str], allow: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """Masalah pada teks koreksi (kosong = aman).

    Kata harus ada di whisper, caption, istilah, atau `allow`; perbaikan ejaan kecil dari kata yang
    terdengar juga boleh. Angka harus persis ada di salah satu sumber.
    """
    new = _tokens(corrected)
    if not new:
        return ["teks koreksi kosong"]
    problems: list[str] = []
    heard = {_norm(w.text) for w in words} | {_norm(t) for t in _tokens(caption)}
    known = heard | {_norm(t) for group in (terms, allow) for term in group for t in term.split()}
    n = sum(1 for w in words if _norm(w.text))
    if n and abs(len(new) - n) > max(2, n * _MAX_LENGTH_CHANGE):
        problems.append(f"jumlah kata berubah terlalu jauh: {n} menjadi {len(new)}")
    for tok in dict.fromkeys(new):
        t = _norm(tok)
        if t in known:
            continue
        if any(c.isdigit() for c in t):
            problems.append(f"angka tanpa sumber: {tok}")
        elif not any(SequenceMatcher(a=t, b=h).ratio() >= _MIN_SIMILAR for h in heard):
            problems.append(f"kata tanpa sumber: {tok}")
    return problems
