"""Sinyal per jendela waktu. Tiap sinyal dinormalkan 0-1 berdasarkan peringkat dalam video itu."""
from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path
from typing import Iterable

import numpy as np

from clipper.fetch import extract_timestamps
from clipper.types import ChatMsg, Comment

DEFAULT_REACTIONS = (
    "wkwk", "haha", "anjir", "gila", "klip", "clip", "lol", "lmao", "mantap", "wow",
)


def _n_windows(duration: float, window_s: int) -> int:
    return max(1, math.ceil(duration / window_s))


def rank_normalize(values: list[float]) -> list[float]:
    """Peringkat 0-1 (nilai kembar berbagi peringkat rata-rata). Deret datar -> semua 0."""
    a = np.asarray(values, dtype=float)
    n = len(a)
    if n == 0:
        return []
    if np.ptp(a) == 0:
        return [0.0] * n
    order = np.argsort(a, kind="stable")
    sorted_a = a[order]
    ranks_sorted = np.arange(n, dtype=float)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sorted_a[j + 1] == sorted_a[i]:
            j += 1
        ranks_sorted[i:j + 1] = (i + j) / 2.0
        i = j + 1
    ranks = np.empty(n)
    ranks[order] = ranks_sorted
    return (ranks / (n - 1)).tolist()


def chat_signal(
    msgs: Iterable[ChatMsg], duration: float, window_s: int,
    reaction_words: Iterable[str] = DEFAULT_REACTIONS,
) -> list[float] | None:
    """Lonjakan chat (z-score robust) x rasio chatter unik x kata reaksi. None bila tak ada pesan."""
    n = _n_windows(duration, window_s)
    counts = np.zeros(n)
    react = np.zeros(n)
    authors: list[set[str]] = [set() for _ in range(n)]
    words = [re.escape(w) for w in reaction_words]
    rx = re.compile("|".join(words), re.IGNORECASE) if words else None
    total = 0
    for m in msgs:  # satu lintasan; aman untuk ratusan ribu pesan
        i = int(m.t // window_s)
        if i < 0 or i >= n:
            continue
        counts[i] += 1
        authors[i].add(m.author)
        if rx is not None and rx.search(m.text):
            react[i] += 1
        total += 1
    if total == 0:
        return None
    med = float(np.median(counts))
    mad = float(np.median(np.abs(counts - med)))
    scale = max(1.4826 * mad, 1.0)
    z = np.clip((counts - med) / scale, 0.0, None)
    uniq = np.array([len(s) for s in authors]) / np.maximum(counts, 1)
    r = react / np.maximum(counts, 1)
    return rank_normalize((z * (0.5 + 0.5 * uniq) * (1.0 + r)).tolist())


def comment_signal(comments: list[Comment], duration: float, window_s: int) -> list[float] | None:
    n = _n_windows(duration, window_s)
    raw = np.zeros(n)
    found = False
    for c in comments:
        for t in extract_timestamps(c.text):
            i = int(t // window_s)
            if 0 <= i < n:
                raw[i] += 1.0 + math.log1p(c.likes)
                found = True
    return rank_normalize(raw.tolist()) if found else None


def replay_signal(
    heatmap: list[tuple[float, float, float]], duration: float, window_s: int
) -> list[float] | None:
    if not heatmap:
        return None
    n = _n_windows(duration, window_s)
    vals = np.zeros(n)
    for i in range(n):
        w0, w1 = i * window_s, min((i + 1) * window_s, duration)
        acc = wsum = 0.0
        for s, e, v in heatmap:
            ov = min(e, w1) - max(s, w0)
            if ov > 0:
                acc += v * ov
                wsum += ov
        vals[i] = acc / wsum if wsum else 0.0
    return rank_normalize(vals.tolist())


_EBU = re.compile(r"t:\s*(-?\d+(?:\.\d+)?)\s+TARGET:.*?\bM:\s*(-?\d+(?:\.\d+)?|-?inf)")


def parse_ebur128(text: str) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for line in text.splitlines():
        m = _EBU.search(line)
        if m:
            out.append((float(m.group(1)), float(m.group(2))))
    return out


def audio_signal(media: Path, duration: float, window_s: int) -> list[float]:
    """Kenyaringan (momentary LUFS) tertinggi per jendela, lewat filter ebur128 ffmpeg."""
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(media), "-vn", "-af", "ebur128",
         "-f", "null", "-"],
        capture_output=True, text=True,
    )
    n = _n_windows(duration, window_s)
    best = np.full(n, -120.0)
    for t, m in parse_ebur128(r.stderr):
        i = int(t // window_s)
        if 0 <= i < n and math.isfinite(m):
            best[i] = max(best[i], m)
    return rank_normalize(best.tolist())
