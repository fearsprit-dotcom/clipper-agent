from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Scoring:
    weights: dict[str, float]
    window_s: int
    lookback_min: int
    lookback_max: int
    clip_min: int
    clip_max: int
    top_n: int
    reaction_words: tuple[str, ...] = ()


@dataclass(frozen=True)
class Style:
    font: str
    size: int
    primary: str
    highlight: str
    outline: int
    bottom_margin_pct: float
    right_margin_pct: float
    subtitle_mode: str = "phrase"   # "phrase" (per frasa, satu tampilan) | "word" (karaoke per kata)
    max_words: int = 6
    max_chars: int = 30


@dataclass(frozen=True)
class Layout:
    mode: str          # "split" (facecam + game ditumpuk) | "follow_face" (crop 9:16 ikut wajah)
    game_pct: float    # tinggi area game dari tinggi output (split)
    cam_zoom: float    # perbesaran facecam (split): lebar crop = lebar output / zoom
    cam_position: str = "top"   # "top" = wajah di atas, game di bawah | "bottom"
    trim_bottom_px: int = 0     # buang sekian piksel dasar sumber (taskbar Windows yang ikut tertangkap)


@dataclass(frozen=True)
class Machine:
    whisper_model: str
    encoder: str
    parallel: int
    clips: int
    budgets: dict[str, float]


def _read(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_scoring(path: Path) -> Scoring:
    d = _read(path)
    return Scoring(
        weights={k: float(v) for k, v in d["weights"].items()},
        window_s=int(d["window_s"]),
        lookback_min=int(d["lookback_min"]),
        lookback_max=int(d["lookback_max"]),
        clip_min=int(d["clip_min"]),
        clip_max=int(d["clip_max"]),
        top_n=int(d["top_n"]),
        reaction_words=tuple(d.get("reaction_words", [])),
    )


def load_style(path: Path) -> Style:
    d = _read(path)
    sub = d.get("subtitle", {})
    return Style(
        font=d["font"],
        size=int(d["size"]),
        primary=d["primary"],
        highlight=d["highlight"],
        outline=int(d["outline"]),
        bottom_margin_pct=float(d["bottom_margin_pct"]),
        right_margin_pct=float(d["right_margin_pct"]),
        subtitle_mode=sub.get("mode", "phrase"),
        max_words=int(sub.get("max_words", 6)),
        max_chars=int(sub.get("max_chars", 30)),
    )


def load_layout(path: Path) -> Layout:
    d = _read(path).get("layout", {})
    return Layout(
        mode=d.get("mode", "split"),
        game_pct=float(d.get("game_pct", 0.58)),
        cam_zoom=float(d.get("cam_zoom", 1.6)),
        cam_position=d.get("cam_position", "top"),
        trim_bottom_px=int(d.get("trim_bottom_px", 0)),
    )


def load_machine(path: Path) -> Machine:
    d = _read(path)
    return Machine(
        whisper_model=d["whisper_model"],
        encoder=d["encoder"],
        parallel=int(d["parallel"]),
        clips=int(d["clips"]),
        budgets={k: float(v) for k, v in d["budgets"].items()},
    )


def load_glossary(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        wrong, right = line.split("=", 1)
        out[wrong.strip().lower()] = right.strip()
    return out
