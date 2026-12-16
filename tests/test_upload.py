from __future__ import annotations

from pathlib import Path

from clipper.post import PostText, read_post
from clipper.upload import export_ready

ROOT = Path(__file__).resolve().parents[1]
POST = PostText(hook="h", title="t", caption="c", hashtags=["fyp"])


def _clip(tmp_path: Path) -> Path:
    clip = tmp_path / "clip1" / "clip.mp4"
    clip.parent.mkdir()
    clip.write_bytes(b"fake-mp4")
    return clip


def test_export_ready_creates_folder_with_both_files(tmp_path: Path) -> None:
    dest = export_ready(_clip(tmp_path), POST, tmp_path / "ready")
    assert (dest / "clip.mp4").read_bytes() == b"fake-mp4"
    assert read_post(dest / "post.txt") == POST


def test_export_ready_never_overwrites(tmp_path: Path) -> None:
    clip = _clip(tmp_path)
    a = export_ready(clip, POST, tmp_path / "ready")
    b = export_ready(clip, POST, tmp_path / "ready")
    assert a != b and a.exists() and b.exists()


def test_upload_agent_stops_before_post() -> None:
    text = (ROOT / ".claude" / "agents" / "upload.md").read_text(encoding="utf-8")
    assert "berhenti sebelum tombol Post" in text
    assert "password" in text and "CAPTCHA" in text
