from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path
from statistics import median

import numpy as np

Box = tuple[float, float, float, float]  # cx, cy, w, h (ternormalisasi 0-1)


def _probe_size(video: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "csv=p=0:s=x", str(video)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    w, h = out.split("x")
    return int(w), int(h)


def sample_gray_frames(
    video: Path, start: float, end: float, every_s: float = 1.0, width: int = 640
) -> list[np.ndarray]:
    """Frame abu-abu beresolusi kecil tiap `every_s` detik lewat SATU proses ffmpeg (cepat; tanpa seek)."""
    w0, h0 = _probe_size(video)
    h = max(2, int(round(width * h0 / w0 / 2)) * 2)
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(end - start), "-i", str(video),
         "-vf", f"fps={1.0 / every_s:.6f},scale={width}:{h},format=gray", "-f", "rawvideo", "-"],
        capture_output=True,
    )
    data = r.stdout
    size = width * h
    return [
        np.frombuffer(data, dtype=np.uint8, count=size, offset=i * size).reshape(h, width)
        for i in range(len(data) // size)
    ]


@lru_cache(maxsize=1)
def _cascade():
    import cv2

    return cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


def _detect_faces(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    faces = _cascade().detectMultiScale(gray, 1.2, 5, minSize=(24, 24))
    return [tuple(int(v) for v in f) for f in faces]


def face_boxes(video: Path, start: float, end: float, every_s: float = 1.0) -> list[Box | None]:
    """Kotak wajah terbesar per sampel (ternormalisasi), None bila tak ada wajah."""
    out: list[Box | None] = []
    for gray in sample_gray_frames(video, start, end, every_s):
        faces = _detect_faces(gray)
        if not faces:
            out.append(None)
            continue
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        H, W = gray.shape
        out.append(((x + w / 2) / W, (y + h / 2) / H, w / W, h / H))
    return out


def face_box_median(video: Path, start: float, end: float, every_s: float = 1.0) -> Box | None:
    """Posisi wajah yang stabil (median) untuk layout split; None bila tak pernah terdeteksi."""
    found = [b for b in face_boxes(video, start, end, every_s) if b is not None]
    if not found:
        return None
    return tuple(float(median(b[i] for b in found)) for i in range(4))  # type: ignore[return-value]


def face_x_path(video: Path, start: float, end: float, every_s: float = 0.5) -> list[tuple[float, float]]:
    """Posisi-x wajah (0-1) per `every_s` detik, waktu relatif terhadap `start`.

    Tanpa wajah terdeteksi, bertahan di posisi terakhir (awal: tengah, 0.5).
    """
    out: list[tuple[float, float]] = []
    last = 0.5
    for i, box in enumerate(face_boxes(video, start, end, every_s)):
        if box is not None:
            last = box[0]
        out.append((i * every_s, last))
    return out or [(0.0, 0.5)]


def smooth_path(path: list[tuple[float, float]], window: int = 5) -> list[tuple[float, float]]:
    """Median bergerak pada posisi-x supaya lonjakan sesaat tidak menggeser crop."""
    half = window // 2
    xs = [x for _, x in path]
    out = []
    for i, (t, _) in enumerate(path):
        seg = xs[max(0, i - half): i + half + 1]
        out.append((t, float(median(seg))))
    return out
