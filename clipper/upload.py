"""Ekspor clip yang lolos Reviewer ke `ready/` untuk dilihat (`clipper serve`) dan diunggah (agent Upload)."""
from __future__ import annotations

import shutil
from pathlib import Path

from clipper.post import PostText, write_post


def export_ready(clip: Path, post: PostText, ready_dir: Path) -> Path:
    """Buat `ready_dir/<nama unik>/{clip.mp4,post.txt}`. Tidak pernah menimpa."""
    ready_dir.mkdir(parents=True, exist_ok=True)
    base = clip.parent.name or "clip"
    name, n = base, 0
    while (ready_dir / name).exists():
        n += 1
        name = f"{base}-{n}"
    dest = ready_dir / name
    dest.mkdir(parents=True)
    shutil.copy2(clip, dest / "clip.mp4")
    write_post(dest / "post.txt", post)
    return dest
