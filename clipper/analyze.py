"""Analisis viral untuk tampilan saja: rumus skor, kurva sinyal per jendela, momen teratas, kata tersering."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from clipper.config import Scoring
from clipper.fetch import find_caption_file, parse_comments, parse_heatmap, parse_live_chat, parse_vtt
from clipper.scoring import combine
from clipper.signals import chat_signal, comment_signal, replay_signal

_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
# ID channel/emoji YouTube (mis. "UCkszU2WH9gy1mb0dV-11UJg/KsIfY6LzFoLM6AKanYDQAg") kadang bocor ke teks
# chat mentah; itu satu blok alfanumerik+-/ sepanjang 15+ karakter yang mengandung digit. Dibuang utuh
# sebelum dipecah _WORD, sebab setelah terpecah oleh digit, potongannya sendiri tak lagi mengandung digit.
_ID_BLOB = re.compile(r"(?=[A-Za-z0-9_/-]*\d)[A-Za-z0-9_/-]{15,}")
_STOP = frozenset(
    "yang dan di ke dari ini itu itu untuk dengan pada adalah juga atau tidak nggak gak enggak aja saja sih deh "
    "dong nih lho kok banget udah sudah bisa ada jadi kalau kalo karena tapi tetapi sama lagi mau akan saya aku "
    "kamu gue lu lo kita kami mereka dia nya yaitu seperti the and for with that this you are was not have but "
    "from they his her she him has had its our out all can will just like what when who how one".split()
)
_REASONS = {
    "chat": "lonjakan chat (banyak penonton bereaksi bersamaan)",
    "komentar": "banyak komentar bertimestamp menunjuk ke bagian ini",
    "replay": "bagian ini paling sering ditonton ulang (most replayed)",
    "audio": "kenyaringan suara paling tinggi",
    "konten": "isi bicara kuat (hook, pay-off, emosi)",
}
_LABEL = {"chat": "Chat", "komentar": "Komentar", "replay": "Replay", "audio": "Audio", "konten": "Isi"}


def _first(meta: Path, pattern: str) -> Path | None:
    return next(iter(sorted(meta.glob(pattern))), None)


def _top_words(texts: list[str], limit: int) -> list[dict]:
    c: Counter[str] = Counter()
    for t in texts:
        for w in _WORD.findall(_ID_BLOB.sub(" ", t).lower()):
            if w not in _STOP:
                c[w] += 1
    return [{"word": w, "count": n} for w, n in c.most_common(limit)]


def analyze(meta: Path, duration: float, cfg: Scoring, top_n: int = 5, top_words: int = 30) -> dict:
    meta = Path(meta)
    info_file = _first(meta, "*.info.json")
    info = json.loads(info_file.read_text(encoding="utf-8")) if info_file else {}
    chat_file = _first(meta, "*.live_chat.json")
    chat = list(parse_live_chat(chat_file)) if chat_file else []
    comments = parse_comments(info)
    cap_file = find_caption_file(meta, info.get("language"))
    segments = parse_vtt(cap_file) if cap_file else []

    signals = {
        "chat": chat_signal(chat, duration, cfg.window_s, cfg.reaction_words) if chat else None,
        "komentar": comment_signal(comments, duration, cfg.window_s),
        "replay": replay_signal(parse_heatmap(info), duration, cfg.window_s),
    }
    n = max((len(v) for v in signals.values() if v is not None), default=0)
    if n == 0:
        n = max(1, -(-int(duration) // cfg.window_s))
    scores = combine(signals, cfg.weights, n)
    present = {k: v is not None for k, v in signals.items()}
    present.update({"audio": False, "konten": False})  # butuh video / penilaian agent, bukan dari link saja
    total_w = sum(cfg.weights[k] for k, p in present.items() if p) or 1.0

    windows = []
    for i in range(n):
        start = i * cfg.window_s
        sig = {k: (v[i] if v is not None else None) for k, v in signals.items()}
        windows.append({
            "start": start, "end": min(start + cfg.window_s, duration),
            "score": scores[i], "signals": sig,
        })

    def reason(w: dict) -> str:
        parts = [(cfg.weights[k] / total_w * v, k) for k, v in w["signals"].items() if v is not None]
        if not parts or max(parts)[0] <= 0:
            return "tidak ada sinyal menonjol"
        return _REASONS[max(parts)[1]]

    ranked = sorted(windows, key=lambda w: w["score"], reverse=True)
    top = [
        {"start": w["start"], "end": w["end"], "score": w["score"], "reason": reason(w)}
        for w in ranked[:top_n] if w["score"] > 0
    ]
    texts = [s.text for s in segments] + [m.text for m in chat] + [c.text for c in comments]
    return {
        "title": info.get("title") or "",
        "duration": duration,
        "formula": {
            "weights": dict(cfg.weights), "window_s": cfg.window_s,
            "lookback": [cfg.lookback_min, cfg.lookback_max], "clip": [cfg.clip_min, cfg.clip_max],
            "reaction_words": list(cfg.reaction_words),
            "text": "Skor = 100 × (" + " + ".join(f"{w:.2f}·{_LABEL[k]}" for k, w in cfg.weights.items())
                    + ") × pengali_kemasan × (1 − penalti)",
        },
        "signals_present": present,
        "windows": windows,
        "top_moments": top,
        "top_words": _top_words(texts, top_words),
    }
