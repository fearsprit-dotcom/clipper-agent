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
    assert (lay.mode, lay.cam_position) == ("split", "top")
    assert 0.4 <= lay.game_pct <= 0.7 and lay.cam_zoom >= 1.0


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


def _fc(position):
    from dataclasses import replace

    g = split_geometry(1920, 1080, (0.88, 0.80, 0.07, 0.12), replace(LAYOUT, cam_position=position, game_pct=0.6))
    cmd = build_split_cmd(Path("in.mp4"), Path("s.ass"), Path("out.mp4"), 0.0, 5.0, g, "libx264")
    return g, cmd[cmd.index("-filter_complex") + 1]


def test_face_panel_goes_on_top():
    g, fc = _fc("top")
    assert (g["game_h"], g["cam_h"], g["seam_y"]) == (1152, 768, 768)
    assert "[cam][game]vstack=inputs=2" in fc


def test_face_panel_can_go_bottom():
    g, fc = _fc("bottom")
    assert g["seam_y"] == 1152
    assert "[game][cam]vstack=inputs=2" in fc


def test_split_subtitle_straddles_the_seam():
    from clipper.render import split_subtitle_margin

    g, _ = _fc("top")
    assert split_subtitle_margin(g, below_px=110) == 1920 - 768 - 110


def test_upscaled_panels_are_sharpened():
    from clipper.render import build_ffmpeg_cmd

    _, fc = _fc("top")
    cam_chain = next(c for c in fc.split(";") if c.endswith("[cam]"))
    assert "unsharp=" in cam_chain
    cmd = build_ffmpeg_cmd(Path("in.mp4"), Path("s.ass"), Path("out.mp4"), 0.0, 5.0, [(0.0, 0.5)], "libx264")
    assert "unsharp=" in cmd[cmd.index("-vf") + 1]


def test_x264_quality_is_high():
    from clipper.render import _enc_args

    args = _enc_args("libx264")
    assert int(args[args.index("-crf") + 1]) <= 18


def test_trim_bottom_excludes_taskbar_from_both_panels():
    from dataclasses import replace

    g = split_geometry(1920, 1080, (0.88, 0.80, 0.07, 0.12), replace(LAYOUT, trim_bottom_px=40))
    for key in ("game_crop", "cam_crop"):
        x, y, w, h = g[key]
        assert y + h <= 1040, key
    assert inside(g["cam_crop"], 0.88 * 1920, 0.78 * 1080)


def test_trim_bottom_default_changes_nothing():
    a = split_geometry(1920, 1080, (0.88, 0.80, 0.07, 0.12), LAYOUT)
    assert a["game_crop"][1] + a["game_crop"][3] == 1080
