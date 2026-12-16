from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
needs_pwsh = pytest.mark.skipif(shutil.which("powershell") is None, reason="PowerShell tidak ada")


@needs_pwsh
def test_build_zip_excludes_secrets_and_data(tmp_path):
    (ROOT / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (ROOT / "machine.yaml").touch()
    try:
        out = tmp_path / "clipper-agent.zip"
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(ROOT / "scripts" / "build-zip.ps1"), "-Out", str(out)],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stderr
        names = [n.replace("\\", "/") for n in zipfile.ZipFile(out).namelist()]
    finally:
        (ROOT / ".env").unlink(missing_ok=True)
        if (ROOT / "machine.yaml").stat().st_size == 0:
            (ROOT / "machine.yaml").unlink()
    assert "scripts/install.ps1" in names
    assert not any(n == ".env" or n.endswith("/.env") or n == "machine.yaml" for n in names)
    assert not any(n.endswith(".mp4") or n.startswith("work/") or n.startswith(".venv/") for n in names)
