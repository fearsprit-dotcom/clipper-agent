"""Gabungan sinyal -> skor per jendela -> kandidat clip yang dirapikan ke batas kalimat."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from clipper.config import Scoring
from clipper.types import Candidate, Segment

_GAP_S = 0.3          # jeda antar segmen yang dianggap batas kalimat
_MAX_SHIFT_S = 20.0   # snap ke batas kalimat tidak boleh menggeser lebih dari ini
_TAIL_AFTER_PEAK_S = 15.0
_MIN_SPEECH_COVERAGE = 0.3
_CLIP_RANGE = (20.0, 60.0)


def combine(
    signals: dict[str, list[float] | None], weights: dict[str, float], n: int = 0
) -> list[float]:
    """Jumlah berbobot; sinyal None dibuang dan bobot sisanya dibagi ulang. Semua None -> nol."""
    present = {k: v for k, v in signals.items() if v is not None and weights.get(k, 0.0) > 0}
    if not present:
        return [0.0] * n
    lengths = {len(v) for v in present.values()}
    if len(lengths) != 1:
        raise ValueError(f"panjang sinyal tidak sama: {sorted(lengths)}")
    length = lengths.pop()
    total_w = sum(weights[k] for k in present)
    return [
        sum(weights[k] * present[k][i] for k in present) / total_w for i in range(length)
    ]


def _sentences(segments: list[Segment]) -> tuple[list[float], list[float]]:
    starts: list[float] = []
    ends: list[float] = []
    for i, s in enumerate(segments):
        new = (
            i == 0
            or segments[i - 1].text.rstrip().endswith((".", "?", "!"))
            or s.start - segments[i - 1].end >= _GAP_S
        )
        if new:
            starts.append(s.start)
            if i > 0:
                ends.append(segments[i - 1].end)
    if segments:
        ends.append(segments[-1].end)
    return starts, ends


def snap_to_sentence(
    t: float, segments: list[Segment], direction: Literal["start", "end"],
    max_shift: float = _MAX_SHIFT_S,
) -> float:
    """Geser t ke awal kalimat sebelumnya (start) atau akhir kalimat berikutnya (end)."""
    starts, ends = _sentences(segments)
    if direction == "start":
        before = [s for s in starts if s <= t and t - s <= max_shift]
        return max(before) if before else t
    after = [e for e in ends if e >= t and e - t <= max_shift]
    return min(after) if after else t


def package_multiplier(duration: float, hook: float) -> float:
    lo, hi = _CLIP_RANGE
    dur_factor = 1.0 if lo <= duration <= hi else 0.6
    return dur_factor * (0.9 + 0.2 * hook)


def _coverage(segments: list[Segment], start: float, end: float) -> float:
    dur = end - start
    if dur <= 0:
        return 0.0
    spoken = sum(max(0.0, min(s.end, end) - max(s.start, start)) for s in segments)
    return spoken / dur


def _build(idx: int, segments: list[Segment], cfg: Scoring, n: int) -> tuple[float, float]:
    w = cfg.window_s
    lookback = (cfg.lookback_min + cfg.lookback_max) / 2.0
    start = snap_to_sentence(max(0.0, idx * w - lookback), segments, "start")
    end = snap_to_sentence((idx + 1) * w + _TAIL_AFTER_PEAK_S, segments, "end")
    _, ends = _sentences(segments)
    if end - start > cfg.clip_max:
        fits = [e for e in ends if start + cfg.clip_min <= e <= start + cfg.clip_max]
        end = max(fits) if fits else start + cfg.clip_max
    elif end - start < cfg.clip_min:
        fits = [e for e in ends if start + cfg.clip_min <= e <= start + cfg.clip_max]
        end = min(fits) if fits else start + cfg.clip_min
    return start, end


def pick_candidates(
    scores: list[float], segments: list[Segment], cfg: Scoring, top_n: int,
    hook: list[float] | None = None,
) -> list[Candidate]:
    if not segments:
        return []
    n = len(scores)
    out: list[Candidate] = []
    for idx in sorted(range(n), key=lambda i: scores[i], reverse=True):
        if len(out) >= top_n or scores[idx] <= 0:
            break
        start, end = _build(idx, segments, cfg, n)
        if _coverage(segments, start, end) < _MIN_SPEECH_COVERAGE:
            continue
        if any(start < c.end and end > c.start for c in out):
            continue
        h = hook[idx] if hook else 0.5
        out.append(Candidate(
            start=start, end=end,
            score=100.0 * scores[idx] * package_multiplier(end - start, h),
            signals={"window_score": scores[idx], "hook": h},
            reason=f"puncak di {idx * cfg.window_s}s",
        ))
    return sorted(out, key=lambda c: c.score, reverse=True)


def load_content_scores(path: Path, n: int) -> list[float] | None:
    """Baca content.json (dict indeks->skor atau list) hasil penilaian agent Momen."""
    p = Path(path)
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    out = [0.0] * n
    items = enumerate(data) if isinstance(data, list) else ((int(k), v) for k, v in data.items())
    for i, v in items:
        if 0 <= i < n:
            out[i] = float(v)
    return out
