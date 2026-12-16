"""Tes integrasi lambat: menjalankan faster-whisper sungguhan (butuh model terunduh).

Jalankan dengan:  CLIPPER_SLOW=1 pytest tests/test_transcribe_integration.py
Menangkap ketidakcocokan versi PyAV/faster-whisper yang tidak terlihat di tes unit.
"""
import os
import shutil
import subprocess

import pytest

from clipper.transcribe import transcribe_clip

pytestmark = pytest.mark.skipif(
    not os.environ.get("CLIPPER_SLOW") or shutil.which("ffmpeg") is None,
    reason="set CLIPPER_SLOW=1 (dan ffmpeg di PATH) untuk menjalankan",
)


def test_transcribe_clip_decodes_audio_and_returns_word_list(tmp_path):
    wav = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:d=2", str(wav)],
        check=True,
    )
    words = transcribe_clip(wav, "small", "en")
    assert isinstance(words, list)
    assert all(w.end >= w.start for w in words)
