import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg tidak ada")


def run(*args):
    return subprocess.run([sys.executable, "-m", "clipper", *args], cwd=ROOT, capture_output=True, text=True)


def test_cli_serve_is_registered():
    r = run("serve", "--help")
    assert r.returncode == 0
    assert "--port" in r.stdout and "--root" in r.stdout


def test_cli_requires_a_subcommand():
    assert run().returncode != 0


def test_render_rejects_invented_words_before_rendering(tmp_path):
    import json

    (tmp_path / "bundle.json").write_text(json.dumps({
        "words": [["harga", 0, 0.4], ["7", 0.5, 0.8], ["juta", 0.9, 1.2]],
        "caption": "", "terms": [], "video": "tidak-ada.mp4", "start": 0, "duration": 2,
    }), encoding="utf-8")
    (tmp_path / "corrected.txt").write_text("harga 9 juta", encoding="utf-8")
    r = run("render", "--dir", str(tmp_path))
    assert r.returncode == 2 and "9" in r.stderr
    assert not (tmp_path / "clip.mp4").exists()


def test_cli_lists_all_subcommands():
    r = run("--help")
    assert r.returncode == 0
    for cmd in (
        "serve", "prep", "render", "fetch", "score", "transcribe",
        "review", "export", "report", "bench", "run-local",
    ):
        assert cmd in r.stdout, cmd


@needs_ffmpeg
def test_run_local_end_to_end(tmp_path):
    # Audio pelan-keras-pelan supaya ada satu jendela dengan kenyaringan jelas lebih tinggi
    # (sinyal audio datar akan menghasilkan skor nol semua, dan tidak ada kandidat terpilih).
    audio = tmp_path / "audio.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-filter_complex",
        "sine=frequency=440:d=25,volume=0.02[a];"
        "sine=frequency=440:d=20,volume=0.9[b];"
        "sine=frequency=440:d=25,volume=0.02[c];"
        "[a][b][c]concat=n=3:v=0:a=1",
        str(audio),
    ], check=True)
    video = tmp_path / "src.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=640x360:d=70:r=15",
        "-i", str(audio), "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-strict", "-2", str(video),
    ], check=True)

    # Bicara hampir terus-menerus dari 0 sampai 55 dtk supaya cakupan ucapan di kandidat clip cukup
    # (pick_candidates membuang kandidat yang sebagian besar senyap).
    words_json = tmp_path / "words.json"
    fake_words = []
    t = 0.0
    i = 0
    while t < 55.0:
        fake_words.append([f"kata{i}.", t, t + 0.3])
        t += 0.4
        i += 1
    words_json.write_text(json.dumps(fake_words), encoding="utf-8")

    out = tmp_path / "out"
    r = run("run-local", str(video), "--out", str(out), "--words", str(words_json))
    assert r.returncode == 0, r.stderr

    clips = list(out.glob("*/clip.mp4"))
    posts = list(out.glob("*/post.txt"))
    assert len(clips) >= 1
    assert len(posts) >= 1
    assert not (tmp_path / ".env").exists()


def test_cli_export_copies_clip_and_post(tmp_path):
    clip_dir = tmp_path / "clip1"
    clip_dir.mkdir()
    (clip_dir / "clip.mp4").write_bytes(b"fake-mp4")
    (clip_dir / "post.txt").write_text("hook: h\ntitle: t\ncaption: c\nhashtags: fyp\n", encoding="utf-8")
    ready = tmp_path / "ready"

    r = run("export", "--dir", str(clip_dir), "--ready", str(ready))
    assert r.returncode == 0, r.stderr

    copies = list(ready.glob("*/clip.mp4"))
    assert len(copies) == 1
    assert (copies[0].parent / "post.txt").exists()


def test_cli_export_never_overwrites(tmp_path):
    clip_dir = tmp_path / "clip1"
    clip_dir.mkdir()
    (clip_dir / "clip.mp4").write_bytes(b"fake-mp4")
    (clip_dir / "post.txt").write_text("hook: h\ntitle: t\ncaption: c\nhashtags: fyp\n", encoding="utf-8")
    ready = tmp_path / "ready"

    run("export", "--dir", str(clip_dir), "--ready", str(ready))
    run("export", "--dir", str(clip_dir), "--ready", str(ready))

    assert len(list(ready.glob("*/clip.mp4"))) == 2


def test_cli_report_prints_stage_timings(tmp_path):
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    (run_dir / "run.json").write_text(
        '{"source": "x", "stages": {"fetch": {"seconds": 1.5, "status": "ok"}}}', encoding="utf-8",
    )
    r = run("report", "--dir", str(run_dir))
    assert r.returncode == 0
    assert "fetch" in r.stdout and "1.5" in r.stdout


def test_cli_bench_writes_machine_yaml_from_example(tmp_path):
    out = tmp_path / "machine.yaml"
    r = run("bench", "--out", str(out))
    assert r.returncode == 0
    assert out.exists()
    assert "whisper_model" in out.read_text(encoding="utf-8")


def test_cli_enqueue_writes_pending_jobs(tmp_path):
    r = run("enqueue", "--queue", str(tmp_path), "--source", "video.mp4", "--duration", "7200")
    assert r.returncode == 0, r.stderr
    assert len(list((tmp_path / "pending").glob("*.json"))) == 2
