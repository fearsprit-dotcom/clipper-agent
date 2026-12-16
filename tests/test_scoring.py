import dataclasses
import json
from pathlib import Path

import pytest

from clipper.config import load_scoring
from clipper.scoring import (
    combine,
    load_content_scores,
    package_multiplier,
    pick_candidates,
    snap_to_sentence,
)
from clipper.types import Segment

ROOT = Path(__file__).resolve().parents[1]
CFG = load_scoring(ROOT / "config" / "scoring.yaml")


def sentences(n=30):
    """n kalimat: mulai 8*i, selesai 8*i+7.5 (jeda 0.5 s)."""
    return [Segment(f"kalimat {i}.", 8.0 * i, 8.0 * i + 7.5) for i in range(n)]


def peaks(n=24, **at):
    s = [0.0] * n
    for k, v in at.items():
        s[int(k[1:])] = v
    return s


def test_combine_renormalizes_missing_signal():
    sig = {"chat": None, "komentar": [1.0, 0.0], "replay": [0.0, 1.0], "audio": [0.5, 0.5], "konten": [1.0, 1.0]}
    out = combine(sig, CFG.weights)
    assert out[0] == pytest.approx((0.15 * 1 + 0.15 * 0 + 0.10 * 0.5 + 0.30 * 1) / 0.70)
    ones = {k: ([1.0, 1.0] if k != "chat" else None) for k in CFG.weights}
    assert combine(ones, CFG.weights) == pytest.approx([1.0, 1.0])


def test_combine_all_missing_is_zero_not_crash():
    assert combine({"chat": None}, {"chat": 1.0}, n=5) == [0.0] * 5
    assert combine({}, {}, n=0) == []


def test_combine_length_mismatch_raises():
    with pytest.raises(ValueError):
        combine({"chat": [0.1, 0.2], "audio": [0.1]}, {"chat": 0.5, "audio": 0.5})


def test_snap_to_sentence_directions():
    segs = [
        Segment("Halo semua.", 0.0, 2.0),
        Segment("Ini podcast kita", 2.1, 4.0),
        Segment("hari ini seru.", 4.1, 6.0),
        Segment("Besok lagi", 7.0, 8.0),
    ]
    assert snap_to_sentence(5.0, segs, "start") == 2.1  # kalimat ke-2 dimulai di 2.1
    assert snap_to_sentence(5.0, segs, "end") == 6.0
    assert snap_to_sentence(5.0, [], "end") == 5.0


def test_pick_candidates_snaps_to_sentence_boundaries():
    segs = sentences()
    starts = {s.start for s in segs}
    ends = {s.end for s in segs}
    cands = pick_candidates(peaks(i10=1.0), segs, CFG, 5)
    assert len(cands) == 1
    c = cands[0]
    assert c.start in starts and c.end in ends
    assert c.start <= 100.0 and c.end >= 110.0  # jendela puncak ikut masuk
    assert CFG.clip_min <= c.end - c.start <= CFG.clip_max


def test_pick_candidates_enforces_duration_bounds():
    segs = sentences()
    c = pick_candidates(peaks(i0=1.0), segs, CFG, 5)[0]
    assert c.start == 0.0 and CFG.clip_min <= c.end - c.start <= CFG.clip_max
    long_cfg = dataclasses.replace(CFG, clip_min=40)
    c2 = pick_candidates(peaks(i0=1.0), segs, long_cfg, 5)[0]
    assert 40 <= c2.end - c2.start <= CFG.clip_max


def test_pick_candidates_non_overlapping_and_sorted():
    segs = sentences()
    cands = pick_candidates(peaks(i10=1.0, i11=0.9, i20=0.8), segs, CFG, 5)
    assert len(cands) == 2  # i11 tumpang tindih dengan i10
    assert cands[0].score >= cands[1].score
    a, b = sorted(cands, key=lambda c: c.start)
    assert a.end <= b.start


def test_silence_returns_fewer_clips():
    assert pick_candidates([0.0] * 24, sentences(), CFG, 5) == []
    assert pick_candidates([1.0] * 24, [], CFG, 5) == []  # musik/tanpa ucapan
    only_start = [Segment("hanya awal.", 0.0, 30.0)]
    cands = pick_candidates(peaks(i1=1.0, i15=1.0), only_start, CFG, 5)
    assert len(cands) == 1 and cands[0].start == 0.0  # i15 jatuh di area tanpa ucapan


def test_package_multiplier_prefers_strong_hook_and_good_duration():
    assert package_multiplier(40.0, 0.9) > package_multiplier(40.0, 0.1)
    assert package_multiplier(10.0, 0.5) < package_multiplier(40.0, 0.5)


def test_load_content_scores(tmp_path):
    f = tmp_path / "content.json"
    f.write_text(json.dumps({"2": 0.9, "0": 0.1}), encoding="utf-8")
    assert load_content_scores(f, 4) == [0.1, 0.0, 0.9, 0.0]
    f.write_text(json.dumps([0.5, 0.5]), encoding="utf-8")
    assert load_content_scores(f, 3) == [0.5, 0.5, 0.0]
    assert load_content_scores(tmp_path / "tidak-ada.json", 3) is None
