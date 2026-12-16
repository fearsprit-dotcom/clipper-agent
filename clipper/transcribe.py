from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path

from clipper.types import Word

_MIN_WORD_S = 0.05


_HOTWORDS_MAX_CHARS = 160   # prompt whisper terbatas; daftar panjang membuatnya berputar/lambat


def _cap_hotwords(terms: list[str], limit: int = _HOTWORDS_MAX_CHARS) -> str | None:
    out: list[str] = []
    used = 0
    for t in terms:
        add = len(t) + (2 if out else 0)
        if used + add > limit:
            break
        out.append(t)
        used += add
    return ", ".join(out) or None


def transcribe_clip(
    media: Path, model: str, language: str | None = None, hotwords: list[str] | None = None
) -> list[Word]:
    """Transkrip per kata dengan faster-whisper (CPU, int8).

    `hotwords` (nama/istilah video) membiasakan ejaan yang benar; diuji lebih baik daripada `initial_prompt`.
    """
    from faster_whisper import WhisperModel

    wm = WhisperModel(model, device="cpu", compute_type="int8")
    segments, _ = wm.transcribe(
        str(media), language=language, word_timestamps=True, vad_filter=True,
        hotwords=_cap_hotwords(hotwords) if hotwords else None,
    )
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append(Word(text, float(w.start), float(w.end)))
    return words


def apply_glossary(text: str, glossary: dict[str, str]) -> str:
    """Ganti kata/frasa salah dengan yang benar; hanya kata utuh, tak peka huruf besar."""
    if not glossary:
        return text
    keys = sorted(glossary, key=len, reverse=True)
    pats = [r"\s+".join(re.escape(p) for p in k.split()) for k in keys]
    rx = re.compile(r"(?<!\w)(" + "|".join(pats) + r")(?!\w)", re.IGNORECASE)
    norm = {" ".join(k.lower().split()): v for k, v in glossary.items()}
    return rx.sub(lambda m: norm[" ".join(m.group(0).lower().split())], text)


def _norm(token: str) -> str:
    return re.sub(r"\W", "", token.lower())


def _monotonic(words: list[Word]) -> list[Word]:
    out: list[Word] = []
    for w in words:
        start = max(w.start, out[-1].start) if out else w.start
        if out:
            p = out[-1]
            out[-1] = Word(p.text, p.start, max(p.start, min(p.end, start)))
        out.append(Word(w.text, start, max(w.end, start)))
    return out


def align_corrected(words: list[Word], corrected: str) -> list[Word]:
    """Petakan teks yang sudah dikoreksi ke timing kata asli.

    Setiap token koreksi muncul tepat sekali; waktu mulai menaik dan tidak tumpang tindih.
    """
    tokens = corrected.split()
    if not tokens or not words:
        return []
    sm = SequenceMatcher(
        a=[_norm(w.text) for w in words], b=[_norm(t) for t in tokens], autojunk=False
    )
    out: list[Word] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        new = tokens[j1:j2]
        if not new:
            continue
        if tag == "equal" or (i2 - i1) == (j2 - j1):
            for k, t in enumerate(new):
                src = words[i1 + k]
                out.append(Word(t, src.start, src.end))
            continue
        n = len(new)
        if i2 > i1:
            a, b = words[i1].start, words[i2 - 1].end
        else:
            a = out[-1].end if out else words[min(i1, len(words) - 1)].start
            b = words[i1].start if i1 < len(words) else a
        need = _MIN_WORD_S * n
        if b - a < need and i2 == i1 and out:
            prev = out[-1]
            take = min(need - (b - a), 0.5 * (prev.end - prev.start))
            out[-1] = Word(prev.text, prev.start, prev.end - take)
            a = prev.end - take
            b = a + (b - prev.end) + take
        if b - a < need:
            b = a + need
        step = (b - a) / n
        for k, t in enumerate(new):
            out.append(Word(t, a + k * step, a + (k + 1) * step))
    return _monotonic(out)
