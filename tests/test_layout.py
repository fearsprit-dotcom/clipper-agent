from pathlib import Path

from clipper.config import Layout, load_layout, load_style
from clipper.render import build_split_cmd, resolve_layout, split_geometry
from clipper.subtitles import build_ass
from clipper.types import Word

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = Layout(mode="split", game_pct=0.5, cam_zoom=2.0)


def inside(rect, px, py):
    x, y, w, h = rect
    return x <= px <= x + w and y <= py <= y + h


def test_load_layout_defaults():
    lay = load_layout(ROOT / "config" / "style.yaml")
    assert (lay.mode, lay.game_pct, lay.cam_zoom) == ("split", 0.5, 2.0)


def test_split_geometry_contains_face_and_stays_in_frame():
    g = split_geometry(1920, 1080, (0.88, 0.80, 0.07, 0.12), LAYOUT)
    assert (g["game_h"], g["cam_h"]) == (960, 960)
    assert g["game_crop"] == (352, 0, 1214, 1080)  # tengah, rasio 1080:960
    x, y, w, h = g["cam_crop"]
    assert (w, h) == (540, 480)
    assert 0 <= x and x + w <= 1920 and 0 <= y and y + h <= 1080
    assert x % 2 == 0 and y % 2 == 0
    assert inside(g["cam_crop"], 0.88 * 1920, 0.80 * 1080)


def test_split_geometry_face_at_corner_is_clamped():
    for cx, cy in ((0.99, 0.99), (0.05, 0.05), (0.5, 0.0)):
        g = split_geometry(1920, 1080, (cx, cy, 0.05, 0.08), LAYOUT)
        x, y, w, h = g["cam_crop"]
        assert 0 <= x and x + w <= 1920 and 0 <= y and y + h <= 1080
        assert inside(g["cam_crop"], cx * 1920, cy * 1080)


def test_resolve_layout_falls_back_without_face():
    assert resolve_layout("split", None) == "follow_face"
    assert resolve_layout("split", (0.5, 0.5, 0.1, 0.1)) == "split"
    assert resolve_layout("follow_face", (0.5, 0.5, 0.1, 0.1)) == "follow_face"


def test_build_split_cmd_has_vstack_and_ass():
    g = split_geometry(1920, 1080, (0.88, 0.80, 0.07, 0.12), LAYOUT)
    cmd = build_split_cmd(Path("in.mp4"), Path(r"D:\a b\s.ass"), Path("out.mp4"), 10.0, 40.0, g, "libx264")
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "vstack=inputs=2" in fc
    assert fc.count("crop=") == 2 and "scale=1080:960" in fc
    assert "ass='D\\:/a b/s.ass'" in fc
    assert cmd[cmd.index("-map") + 1] == "[v]"
    assert "0:a?" in cmd
    assert cmd[cmd.index("-ss") + 1] == "10.0" and cmd[cmd.index("-t") + 1] == "30.0"
    assert cmd[-1] == "out.mp4"


def test_ass_margin_v_override():
    style = load_style(ROOT / "config" / "style.yaml")
    chunk = [Word("a", 0.0, 0.5), Word("b", 0.5, 1.0)]
    ass = build_ass([chunk], style, margin_v=984)
    st = next(ln for ln in ass.splitlines() if ln.startswith("Style:"))
    assert st[len("Style: "):].split(",")[21] == "984"


def test_split_cmd_forces_square_pixels():
    g = split_geometry(1920, 1080, (0.88, 0.80, 0.07, 0.12), LAYOUT)
    cmd = build_split_cmd(Path("in.mp4"), Path("s.ass"), Path("out.mp4"), 0.0, 5.0, g, "libx264")
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert fc.count("setsar=1") >= 2  # tiap panel, sebelum vstack
    assert fc.index("setsar=1") < fc.index("vstack")


def test_follow_face_cmd_forces_square_pixels():
    from clipper.render import build_ffmpeg_cmd

    cmd = build_ffmpeg_cmd(Path("in.mp4"), Path("s.ass"), Path("out.mp4"), 0.0, 5.0, [(0.0, 0.5)], "libx264")
    assert "setsar=1" in cmd[cmd.index("-vf") + 1]
