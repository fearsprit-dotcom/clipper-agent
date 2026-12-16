import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
