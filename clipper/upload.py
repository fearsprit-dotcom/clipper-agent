"""Ekspor clip yang lolos Reviewer ke `ready/` untuk dilihat (lewat `clipper serve`) dan diunggah manual/semi-otomatis.

Hanya `export_ready` (dipakai CLI `export`, Task 12). Agent Upload (buka TikTok Studio di Chrome,
berhenti sebelum tombol Post) menyusul di Task 13.
"""
from __future__ import annotations

import shutil
from pathlib import Path


def export_ready(clip: Path, post: Path, ready_dir: Path) -> Path:
    """Salin `clip` dan `post` ke `ready_dir/<nama unik>/{clip.mp4,post.txt}`. Tidak pernah menimpa."""
    ready_dir.mkdir(parents=True, exist_ok=True)
    base = clip.parent.name or "clip"
    name, n = base, 0
    while (ready_dir / name).exists():
        n += 1
        name = f"{base}-{n}"
    dest = ready_dir / name
    dest.mkdir(parents=True)
    shutil.copy2(clip, dest / "clip.mp4")
    shutil.copy2(post, dest / "post.txt")
    return dest
