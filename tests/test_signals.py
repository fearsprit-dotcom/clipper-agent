import shutil
import subprocess
import time

import pytest

from clipper.signals import (
    audio_signal,
    chat_signal,
    comment_signal,
    parse_ebur128,
    rank_normalize,
    replay_signal,
)
from clipper.types import ChatMsg, Comment

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg tidak ada")


def baseline(n_windows=10, window_s=10):
    return [ChatMsg(w * window_s + 1.0, f"u{w}", "ok") for w in range(n_windows)]


def test_rank_normalize_basic_and_ties():
    assert rank_normalize([1, 5, 3]) == [0.0, 1.0, 0.5]
    assert rank_normalize([2, 2, 2]) == [0.0, 0.0, 0.0]
    out = rank_normalize([0, 0, 0, 9])
    assert out[3] == 1.0 and out[0] == out[1] == out[2] < 1.0
    assert rank_normalize([]) == []


def test_chat_spike_ranks_highest():
    msgs = baseline() + [ChatMsg(50.0 + i * 0.01, f"a{i}", "wow") for i in range(200)]
    sig = chat_signal(iter(msgs), 100.0, 10)
    assert len(sig) == 10
    assert sig[5] == 1.0
    assert all(v < 1.0 for i, v in enumerate(sig) if i != 5)


def test_chat_spam_single_author_scores_lower_than_many_authors():
    msgs = baseline()
    msgs += [ChatMsg(30.0 + i * 0.01, "spammer", "xxx") for i in range(100)]
    msgs += [ChatMsg(70.0 + i * 0.01, f"p{i}", "xxx") for i in range(100)]
    sig = chat_signal(iter(msgs), 100.0, 10)
    assert sig[7] > sig[3]


def test_chat_reaction_words_boost():
    msgs = baseline()
    msgs += [ChatMsg(30.0 + i * 0.01, f"a{i}", "biasa") for i in range(50)]
    msgs += [ChatMsg(70.0 + i * 0.01, f"b{i}", "WKWKWK anjir") for i in range(50)]
    sig = chat_signal(iter(msgs), 100.0, 10)
    assert sig[7] > sig[3]


def test_no_chat_returns_none():
    assert chat_signal(iter([]), 100.0, 10) is None
    assert chat_signal(iter([ChatMsg(-5.0, "a", "pre-stream")]), 100.0, 10) is None


def test_comment_timestamps_cluster():
    cs = [Comment("seru banget 1:05", 3)] * 5 + [Comment("awal 0:10", 0)]
    sig = comment_signal(cs, 100.0, 10)
    assert sig[6] == 1.0 and sig[1] < sig[6]
    assert comment_signal([Comment("tanpa waktu", 9)], 100.0, 10) is None


def test_replay_signal_uses_heatmap():
    sig = replay_signal([(0.0, 50.0, 0.2), (50.0, 100.0, 1.0)], 100.0, 10)
    assert sig[9] > sig[0]
    assert replay_signal([], 100.0, 10) is None


def test_parse_ebur128_sample():
    text = (
        "[Parsed_ebur128_0 @ 0000] t: 0.099999    TARGET:-23 LUFS    M:-120.7 S:-120.7     I: -70.0 LUFS       LRA:   0.0 LU\n"
        "[Parsed_ebur128_0 @ 0000] t: 0.2    TARGET:-23 LUFS    M: -30.5 S: -40.2     I: -35.0 LUFS       LRA:   0.0 LU\n"
        "[Parsed_ebur128_0 @ 0000] Summary:\n"
    )
    pts = parse_ebur128(text)
    assert [round(t, 3) for t, _ in pts] == [0.1, 0.2]
    assert [m for _, m in pts] == [-120.7, -30.5]


@needs_ffmpeg
def test_audio_signal_loud_second_half(tmp_path):
    wav = tmp_path / "a.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-filter_complex",
         "sine=frequency=440:d=15,volume=0.02[a];sine=frequency=440:d=15,volume=0.9[b];[a][b]concat=n=2:v=0:a=1",
         str(wav)], check=True)
    sig = audio_signal(wav, 30.0, 10)
    assert len(sig) == 3
    assert sig[0] < sig[1] and sig[0] < sig[2]


def test_signals_2h_video_scales():
    def gen():
        for i in range(700_000):
            yield ChatMsg(i * (7200.0 / 700_000), f"u{i % 5000}", "halo semua")

    t0 = time.perf_counter()
    sig = chat_signal(gen(), 7200.0, 10)
    assert time.perf_counter() - t0 < 5.0
    assert len(sig) == 720
