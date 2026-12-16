import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clipper import render
from clipper.config import Machine, load_style
from clipper.crop import face_x_path, smooth_path
from clipper.render import build_ffmpeg_cmd, ffmpeg_filter_path, pick_encoder, render_clip
from clipper.subtitles import build_ass
from clipper.types import Word

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = shutil.which("ffmpeg")
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="ffmpeg tidak ada di PATH")


def machine(encoder):
    return Machine("small", encoder, 1, 5, {})


def make_video(path: Path, secs=3, size="1920x1080"):
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=gray:s={size}:d={secs}:r=25",
         "-f", "lavfi", "-i", f"sine=frequency=440:d={secs}", "-shortest",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)],
        check=True,
    )


def probe(path: Path) -> dict:
    out = subprocess.run(
        [shutil.which("ffprobe"), "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)


def test_ffmpeg_filter_path_escapes_drive_colon_and_backslashes():
    s = ffmpeg_filter_path(Path(r"D:\My Dir\a.ass"))
    assert s == r"D\:/My Dir/a.ass"


def test_pick_encoder_falls_back_to_libx264(monkeypatch):
    monkeypatch.setattr(render, "_encoder_works", lambda name: False)
    assert pick_encoder(machine("h264_qsv")) == "libx264"
    assert pick_encoder(machine("libx264")) == "libx264"
    monkeypatch.setattr(render, "_encoder_works", lambda name: True)
    assert pick_encoder(machine("h264_qsv")) == "h264_qsv"


def test_smooth_path_removes_jump_outlier():
    path = [(0.0, 0.5), (0.5, 0.5), (1.0, 0.95), (1.5, 0.5), (2.0, 0.5)]
    assert [x for _, x in smooth_path(path, window=5)] == [0.5] * 5


def test_build_ffmpeg_cmd_pieces():
    cmd = build_ffmpeg_cmd(Path("in.mp4"), Path(r"D:\a b\s.ass"), Path("out.mp4"), 10.0, 40.0,
                           [(0.0, 0.3), (10.0, 0.7)], "libx264")
    vf = cmd[cmd.index("-vf") + 1]
    assert "ass='D\\:/a b/s.ass'" in vf
    assert "scale=1080:1920" in vf and "crop=" in vf
    assert cmd[cmd.index("-ss") + 1] == "10.0" and cmd[cmd.index("-t") + 1] == "30.0"
    assert "libx264" in cmd and cmd[-1] == "out.mp4"


@needs_ffmpeg
def test_face_x_path_defaults_to_center_without_faces(tmp_path):
    v = tmp_path / "v.mp4"
    make_video(v, secs=3)
    path = face_x_path(v, 0.0, 3.0, every_s=0.5)
    assert len(path) >= 5
    assert all(abs(x - 0.5) < 1e-9 for _, x in path)


@needs_ffmpeg
def test_render_smoke_generated_clip_in_folder_with_space(tmp_path):
    d = tmp_path / "My Dir"
    d.mkdir()
    src, ass, out = d / "src.mp4", d / "s.ass", d / "out.mp4"
    make_video(src, secs=3)
    style = load_style(ROOT / "config" / "style.yaml")
    ass.write_text(build_ass([[Word("Halo", 0.0, 0.5), Word("dunia", 0.5, 1.0)]], style), encoding="utf-8")
    render_clip(src, ass, out, 0.5, 2.5, [(0.0, 0.5)], "libx264")
    info = probe(out)
    st = info["streams"][0]
    assert (st["width"], st["height"]) == (1080, 1920)
    assert abs(float(info["format"]["duration"]) - 2.0) < 0.25
