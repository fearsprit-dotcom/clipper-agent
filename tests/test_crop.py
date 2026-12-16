import numpy as np

from clipper import crop


def fake_frames(n, w=480, h=270):
    return [np.zeros((h, w), dtype=np.uint8) for _ in range(n)]


def test_face_boxes_normalizes_and_picks_largest(monkeypatch):
    monkeypatch.setattr(crop, "sample_gray_frames", lambda *a, **k: fake_frames(2))
    calls = iter([
        [(48, 27, 24, 27), (240, 135, 60, 54)],  # dua wajah: ambil yang terbesar
        [],                                       # tak ada wajah
    ])
    monkeypatch.setattr(crop, "_detect_faces", lambda gray: next(calls))
    boxes = crop.face_boxes("v.mp4", 0.0, 2.0)
    assert boxes[1] is None
    cx, cy, w, h = boxes[0]
    assert (round(cx, 4), round(cy, 4), round(w, 4), round(h, 4)) == (0.5625, 0.6, 0.125, 0.2)


def test_face_box_median_ignores_misses(monkeypatch):
    monkeypatch.setattr(crop, "face_boxes", lambda *a, **k: [
        (0.8, 0.7, 0.1, 0.2), None, (0.9, 0.8, 0.1, 0.2), (0.85, 0.75, 0.1, 0.2), None,
    ])
    assert crop.face_box_median("v.mp4", 0.0, 5.0) == (0.85, 0.75, 0.1, 0.2)
    monkeypatch.setattr(crop, "face_boxes", lambda *a, **k: [None, None])
    assert crop.face_box_median("v.mp4", 0.0, 2.0) is None
