from __future__ import annotations

from pathlib import Path
from statistics import median


def face_x_path(video: Path, start: float, end: float, every_s: float = 0.5) -> list[tuple[float, float]]:
    """Posisi tengah wajah (0-1) tiap `every_s` detik; waktu relatif terhadap `start`.

    Tanpa wajah terdeteksi, bertahan di posisi terakhir (awal: tengah, 0.5).
    """
    import cv2

    cap = cv2.VideoCapture(str(video))
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    out: list[tuple[float, float]] = []
    last = 0.5
    t = start
    try:
        while t <= end + 1e-9:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            small = cv2.resize(frame, (320, max(1, int(h * 320 / w))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, 1.2, 5, minSize=(24, 24))
            if len(faces):
                fx, _, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                last = float((fx + fw / 2) / small.shape[1])
            out.append((t - start, last))
            t += every_s
    finally:
        cap.release()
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
