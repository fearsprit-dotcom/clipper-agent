"""Render clip vertikal 1080x1920 dengan subtitle ASS.

Semua waktu di ASS dan `crop_x` relatif terhadap awal clip (ffmpeg memakai -ss sebelum -i).
"""
from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

from clipper.config import Layout, Machine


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


# Penajaman hanya luma. Panel yang diperbesar (facecam, crop 9:16) kehilangan detail saat scale, jadi lebih kuat.
_SHARP_UPSCALED = "unsharp=5:5:0.9:5:5:0.0"
_SHARP_LIGHT = "unsharp=3:3:0.4:3:3:0.0"


def _enc_args(encoder: str) -> list[str]:
    if encoder == "libx264":
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    return ["-c:v", encoder, "-global_quality", "20", "-preset", "veryfast", "-pix_fmt", "nv12"]


def resolve_layout(mode: str, face: tuple[float, float, float, float] | None) -> str:
    """`split` butuh posisi facecam; tanpa wajah terdeteksi jatuh kembali ke `follow_face`."""
    return "follow_face" if mode == "split" and face is None else mode


def _even(v: float) -> int:
    return int(v) // 2 * 2


def split_geometry(
    src_w: int, src_h: int, face: tuple[float, float, float, float], layout: Layout,
    out_w: int = 1080, out_h: int = 1920,
) -> dict:
    """Area crop (x,y,w,h piksel genap) untuk panel game dan facecam diperbesar.

    `layout.cam_position` menentukan susunan; `seam_y` = batas panel atas dan bawah (piksel dari atas).
    """
    src_h = src_h - layout.trim_bottom_px   # tinggi sumber yang dipakai (tanpa taskbar di dasar)
    game_h = round(out_h * layout.game_pct)
    cam_h = out_h - game_h
    gw, gh = src_h * out_w / game_h, float(src_h)
    if gw > src_w:
        gw, gh = float(src_w), src_w * game_h / out_w
    gw, gh = _even(gw), _even(gh)
    gx, gy = _even((src_w - gw) / 2), _even((src_h - gh) / 2)

    cw = _even(out_w / layout.cam_zoom)
    ch = _even(cw * cam_h / out_w)
    x0 = _even(min(max(round(face[0] * src_w - cw / 2), 0), src_w - cw))
    y0 = _even(min(max(round(face[1] * src_h - 0.42 * ch), 0), src_h - ch))
    cam_top = layout.cam_position != "bottom"
    return {
        "game_crop": (gx, gy, gw, gh), "cam_crop": (x0, y0, cw, ch),
        "game_h": game_h, "cam_h": cam_h, "out_w": out_w, "out_h": out_h,
        "cam_top": cam_top, "seam_y": cam_h if cam_top else game_h,
    }


def split_subtitle_margin(geometry: dict, below_px: int = 110) -> int:
    """MarginV (dari tepi bawah) agar dasar teks `below_px` di bawah sambungan panel.

    Teks dua baris jadi menumpang di sambungan: menutupi bahu facecam dan tepi atas game, bukan wajah.
    """
    return geometry["out_h"] - geometry["seam_y"] - below_px


def build_split_cmd(
    src: Path, ass: Path, out: Path, start: float, end: float, geometry: dict, encoder: str,
) -> list[str]:
    gx, gy, gw, gh = geometry["game_crop"]
    cx, cy, cw, ch = geometry["cam_crop"]
    w, game_h, cam_h = geometry["out_w"], geometry["game_h"], geometry["cam_h"]
    order = "[cam][game]" if geometry.get("cam_top", True) else "[game][cam]"
    fc = (
        "[0:v]split=2[g][c];"
        f"[g]crop={gw}:{gh}:{gx}:{gy},scale={w}:{game_h}:flags=lanczos,setsar=1,{_SHARP_LIGHT}[game];"
        f"[c]crop={cw}:{ch}:{cx}:{cy},scale={w}:{cam_h}:flags=lanczos,setsar=1,{_SHARP_UPSCALED}[cam];"
        f"{order}vstack=inputs=2[stk];[stk]ass='{ffmpeg_filter_path(ass)}'[v]"
    )
    return [
        "ffmpeg", "-y", "-v", "error",
        "-ss", str(start), "-t", str(end - start), "-i", str(src),
        "-filter_complex", fc, "-map", "[v]", "-map", "0:a?", *_enc_args(encoder),
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        str(out),
    ]


def _exec(cmd: list[str], out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg gagal ({r.returncode}): {r.stderr[-800:]}")
    return out


def render_split(
    src: Path, ass: Path, out: Path, start: float, end: float, geometry: dict, encoder: str,
) -> Path:
    return _exec(build_split_cmd(src, ass, out, start, end, geometry, encoder), out)


def build_ffmpeg_cmd(
    src: Path, ass: Path, out: Path, start: float, end: float,
    crop_x: list[tuple[float, float]], encoder: str,
) -> list[str]:
    vf = (
        f"crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':x='{_x_expr(crop_x)}':y='(ih-oh)/2',"
        f"scale=1080:1920:flags=lanczos,setsar=1,{_SHARP_UPSCALED},ass='{ffmpeg_filter_path(ass)}'"
    )
    enc = _enc_args(encoder)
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
