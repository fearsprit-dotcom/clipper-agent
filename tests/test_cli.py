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
