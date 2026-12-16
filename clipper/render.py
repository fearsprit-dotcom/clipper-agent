"""Render clip vertikal 1080x1920 dengan subtitle ASS.

Semua waktu di ASS dan `crop_x` relatif terhadap awal clip (ffmpeg memakai -ss sebelum -i).
"""
from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

from clipper.config import Machine


@lru_cache(maxsize=None)
def _encoder_works(name: str) -> bool:
    """Coba encode 1 frame; daftar encoder saja tidak menjamin perangkat kerasnya ada."""
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=0.1",
         "-frames:v", "1", "-c:v", name, "-f", "null", "-"],
        capture_output=True,
    )
    return r.returncode == 0


def pick_encoder(machine: Machine) -> str:
    if machine.encoder != "libx264" and _encoder_works(machine.encoder):
        return machine.encoder
    return "libx264"


def ffmpeg_filter_path(p: Path) -> str:
    """Path aman di dalam ass='...' pada filtergraph ffmpeg (Windows: `D:\\a b\\x.ass`)."""
    return str(p).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def _keyframes(crop_x: list[tuple[float, float]], threshold: float = 0.06) -> list[tuple[float, float]]:
    kf = [crop_x[0]]
    for t, x in crop_x[1:]:
        if abs(x - kf[-1][1]) > threshold:
            kf.append((t, x))
    return kf


def _x_expr(crop_x: list[tuple[float, float]]) -> str:
    kf = _keyframes(crop_x)
    expr = f"{kf[0][1]:.4f}"
    for t, x in kf[1:]:
        expr = f"if(gte(t,{t:.2f}),{x:.4f},{expr})"
    return f"max(0,min(iw-ow,{expr}*iw-ow/2))"


def build_ffmpeg_cmd(
    src: Path, ass: Path, out: Path, start: float, end: float,
    crop_x: list[tuple[float, float]], encoder: str,
) -> list[str]:
    vf = (
        f"crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':x='{_x_expr(crop_x)}':y='(ih-oh)/2',"
        f"scale=1080:1920,ass='{ffmpeg_filter_path(ass)}'"
    )
    if encoder == "libx264":
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    else:
        enc = ["-c:v", encoder, "-global_quality", "23", "-preset", "veryfast", "-pix_fmt", "nv12"]
    return [
        "ffmpeg", "-y", "-v", "error",
        "-ss", str(start), "-t", str(end - start), "-i", str(src),
        "-vf", vf, *enc,
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        str(out),
    ]


def render_clip(
    src: Path, ass: Path, out: Path, start: float, end: float,
    crop_x: list[tuple[float, float]], encoder: str,
) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_ffmpeg_cmd(src, ass, out, start, end, crop_x, encoder)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg gagal ({r.returncode}): {r.stderr[-800:]}")
    return out
