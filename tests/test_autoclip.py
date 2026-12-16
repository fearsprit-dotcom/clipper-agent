from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from clipper.autoclip import auto_clip, section_for
from clipper.config import load_machine, load_scoring, load_style
from clipper.types import Word

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
CFG = ROOT / "config"


def test_section_for_pads_and_clamps() -> None:
    assert section_for(100, 110, 600) == (80.0, 135.0)
    s, e = section_for(0, 10, 600)
    assert s == 0.0 and 20 <= e - s <= 60
    s, e = section_for(590, 600, 600)
    assert e == 600.0 and 20 <= e - s <= 60


def _fixtures(tmp_path: Path) -> Path:
    meta = tmp_path / "meta"
    meta.mkdir()
    shutil.copy(FIX / "info.json", meta / "abc.info.json")
    shutil.copy(FIX / "chat.jsonl", meta / "abc.live_chat.json")
    return meta


def test_auto_clip_end_to_end_with_fake_network_and_whisper(tmp_path: Path) -> None:
    meta = _fixtures(tmp_path)
    calls: dict[str, list] = {"download": [], "transcribe": []}

    def fetcher(url, out):
        return meta / "abc.info.json"

    def downloader(url, start, end, out):
        calls["download"].append((start, end))
        out.parent.mkdir(parents=True, exist_ok=True)
        dur = end - start
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s=640x360:r=25:d={dur}",
             "-f", "lavfi", "-i", f"sine=f=440:d={dur}", "-shortest", "-pix_fmt", "yuv420p", str(out)],
            check=True,
        )
        return out

    def transcriber(media):
        calls["transcribe"].append(media)
        return [Word(f"kata{i}", i * 0.4, i * 0.4 + 0.3) for i in range(60)]

    machine = load_machine(CFG / "machine.example.yaml")
    ready = tmp_path / "ready"
    dirs = auto_clip(
        "https://youtu.be/abc", tmp_path / "work", ready, machine,
        load_scoring(CFG / "scoring.yaml"), load_style(CFG / "style.yaml"),
        fetcher=fetcher, downloader=downloader, transcriber=transcriber, max_clips=1,
    )
    assert len(dirs) == 1 and len(calls["download"]) == 1
    assert (dirs[0] / "clip.mp4").is_file() and (dirs[0] / "post.txt").is_file()
    assert dirs[0].parent == ready
    start, end = calls["download"][0]
    assert 20 <= end - start <= 60
