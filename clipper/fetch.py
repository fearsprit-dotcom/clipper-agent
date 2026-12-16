"""Pengambilan dan parser sumber data (yt-dlp): chat replay, komentar, most replayed, caption."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Iterator

from clipper.types import ChatMsg, Comment, Segment


# ---------- parser murni (diuji dengan fixture) ----------

def _runs_text(runs) -> str:
    parts: list[str] = []
    for r in runs or []:
        if "text" in r:
            parts.append(r["text"])
        elif "emoji" in r:
            e = r["emoji"]
            parts.append(e.get("emojiId") or (e.get("shortcuts") or [""])[0])
    return "".join(parts)


def parse_live_chat(path: Path) -> Iterator[ChatMsg]:
    """Baca `.live_chat.json` (JSONL) per baris; hanya pesan teks dan superchat."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            rep = obj.get("replayChatItemAction") or {}
            off = rep.get("videoOffsetTimeMsec", obj.get("videoOffsetTimeMsec"))
            if off is None:
                continue
            t = int(off) / 1000.0
            for act in rep.get("actions", []):
                item = (act.get("addChatItemAction") or {}).get("item") or {}
                for key in ("liveChatTextMessageRenderer", "liveChatPaidMessageRenderer"):
                    r = item.get(key)
                    if not r:
                        continue
                    text = _runs_text((r.get("message") or {}).get("runs"))
                    author = (r.get("authorName") or {}).get("simpleText", "")
                    if text:
                        yield ChatMsg(t, author, text)


def parse_comments(info: dict) -> list[Comment]:
    return [
        Comment(c.get("text", ""), int(c.get("like_count") or 0))
        for c in (info.get("comments") or [])
    ]


_TS = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\d:])")


def extract_timestamps(text: str) -> list[float]:
    out: list[float] = []
    for m in _TS.finditer(text):
        h = int(m.group(1)) if m.group(1) else 0
        mi, s = int(m.group(2)), int(m.group(3))
        if s >= 60 or (m.group(1) and mi >= 60):
            continue
        out.append(float(h * 3600 + mi * 60 + s))
    return out


def parse_heatmap(info: dict) -> list[tuple[float, float, float]]:
    return [
        (float(h["start_time"]), float(h["end_time"]), float(h["value"]))
        for h in (info.get("heatmap") or [])
    ]


_VTT_TIME = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})\.(\d{3})")


def _vtt_seconds(s: str) -> float:
    m = _VTT_TIME.fullmatch(s.strip())
    h, mi, sec, ms = int(m.group(1) or 0), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return ((h * 3600 + mi * 60 + sec) * 1000 + ms) / 1000.0


def parse_vtt(path: Path) -> list[Segment]:
    """Caption YouTube (VTT): buang tag dan baris yang berulang di cue bergulir."""
    text = Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")
    segs: list[Segment] = []
    prev: set[str] = set()
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip("\n").split("\n")
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        a, b = lines[idx].split("-->")
        start, end = _vtt_seconds(a), _vtt_seconds(b.split()[0])
        cleaned: list[str] = []
        for ln in lines[idx + 1:]:
            ln = " ".join(re.sub(r"<[^>]+>", "", ln).split())
            if ln:
                cleaned.append(ln)
        for ln in cleaned:
            if ln not in prev:
                segs.append(Segment(ln, start, end))
        prev = set(cleaned)
    return segs


# ---------- pembungkus yt-dlp (jaringan; tidak diuji unit) ----------

def _ytdlp() -> str:
    exe = shutil.which("yt-dlp")
    if not exe:
        raise RuntimeError("yt-dlp tidak ditemukan di PATH")
    return exe


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"yt-dlp gagal ({r.returncode}): {r.stderr[-800:]}")


def build_metadata_cmds(exe: str, url: str, out: Path) -> list[list[str]]:
    """Tiga panggilan terpisah supaya satu kegagalan (mis. HTTP 429 caption) tidak membatalkan yang lain.

    Hanya caption asli (`*-orig`): pola bahasa seperti `en.*` ikut mengunduh terjemahan otomatis
    dan memicu 429 dari YouTube.
    """
    o = str(out / "%(id)s.%(ext)s")
    base = [exe, "--skip-download", "-o", o]
    return [
        base + ["--write-info-json", "--write-comments",
                "--extractor-args", "youtube:max_comments=300,all,0,0;comment_sort=top", url],
        base + ["--write-auto-subs", "--write-subs", "--sub-langs", ".*-orig",
                "--sub-format", "vtt", url],
        base + ["--write-subs", "--sub-langs", "live_chat", url],
    ]


def find_caption_file(dir: Path, lang: str | None = None) -> Path | None:
    """Pilih caption: bahasa video (`*.{lang}-orig.vtt`), lalu `*-orig.vtt` mana pun, lalu VTT apa pun.

    YouTube kadang menebak bahasa caption otomatis salah (mis. `en-orig` untuk video Indonesia),
    jadi `lang` dari info.json (`info["language"]`) menentukan.
    """
    d = Path(dir)
    if not d.is_dir():
        return None
    if lang:
        base = lang.split("-")[0].lower()
        hit = sorted(d.glob(f"*.{base}-orig.vtt"))
        if hit:
            return hit[0]
    orig = sorted(d.glob("*-orig.vtt"))
    anyvtt = sorted(d.glob("*.vtt"))
    return (orig or anyvtt or [None])[0]


def fetch_metadata(url: str, out: Path) -> Path:
    """Ambil info+komentar (wajib), caption dan live chat (sebisanya). Mengembalikan info.json."""
    out.mkdir(parents=True, exist_ok=True)
    first, *optional = build_metadata_cmds(_ytdlp(), url, out)
    _run(first)
    warnings: list[str] = []
    for cmd in optional:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            warnings.append(r.stderr[-400:])
    if warnings:
        (out / "fetch_warnings.txt").write_text("\n---\n".join(warnings), encoding="utf-8")
    infos = sorted(out.glob("*.info.json"), key=lambda p: p.stat().st_mtime)
    if not infos:
        raise RuntimeError("info.json tidak dihasilkan")
    return infos[-1]


def download_section(url: str, start: float, end: float, out: Path) -> Path:
    """Unduh hanya potongan [start, end] detik (hemat waktu untuk video panjang)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    _run([
        _ytdlp(), "--download-sections", f"*{start}-{end}", "--force-keyframes-at-cuts",
        "-f", "bv*[height<=1080]+ba/b", "--merge-output-format", "mp4", "-o", str(out), url,
    ])
    return out
