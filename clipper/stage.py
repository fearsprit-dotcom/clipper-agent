"""Dua tahap agent Tampilan: `prep` (transkrip + bahan koreksi) dan `render` (periksa, subtitle, video)."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from clipper.config import load_glossary, load_layout, load_machine, load_scoring, load_style
from clipper.correct import check_correction, disagreements
from clipper.types import Word

CONFIG = Path(__file__).resolve().parents[1] / "config"


def prep(video: Path, meta: Path, start: float, duration: float, out: Path) -> Path:
    """`start` = posisi awal `video` (potongan) di video asli, untuk mencocokkan caption."""
    from clipper.fetch import find_caption_file, parse_live_chat, parse_vtt
    from clipper.terms import mine_terms, window_caption
    from clipper.transcribe import apply_glossary, transcribe_clip

    info_file = next(iter(sorted(meta.glob("*.info.json"))), None)
    info = json.loads(info_file.read_text(encoding="utf-8")) if info_file else {}
    chat_file = next(iter(sorted(meta.glob("*.live_chat.json"))), None)
    chat = [m.text for m in parse_live_chat(chat_file)] if chat_file else []
    lang = info.get("language")
    cap_file = find_caption_file(meta, lang)
    caption = window_caption(parse_vtt(cap_file), start, start + duration) if cap_file else ""
    glossary = load_glossary(CONFIG / "glossary.txt")
    terms = mine_terms(info.get("title") or "", info.get("description") or "", info.get("tags") or [], chat, glossary)

    machine_file = CONFIG.parent / "machine.yaml"
    machine = load_machine(machine_file if machine_file.exists() else CONFIG / "machine.example.yaml")
    words = [
        replace(w, text=apply_glossary(w.text, glossary))
        for w in transcribe_clip(video, machine.whisper_model, lang, hotwords=terms) if w.start < duration
    ]
    out.mkdir(parents=True, exist_ok=True)
    text = " ".join(w.text for w in words)
    bundle = {
        "video": str(video.resolve()), "start": start, "duration": duration, "title": info.get("title") or "",
        "whisper": text, "caption": caption, "disagreements": disagreements(words, caption), "terms": terms,
        "words": [[w.text, w.start, min(w.end, duration)] for w in words],
    }
    path = out / "bundle.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "corrected.txt").write_text(text + "\n", encoding="utf-8")
    return path


def render(out: Path, allow: list[str], trim_bottom: int | None = None) -> list[str]:
    """Render `out/clip.mp4`. Mengembalikan masalah koreksi; bila ada, tidak ada yang dirender."""
    b = json.loads((out / "bundle.json").read_text(encoding="utf-8"))
    words = [Word(t, s, e) for t, s, e in b["words"]]
    corrected = (out / "corrected.txt").read_text(encoding="utf-8")
    problems = check_correction(words, corrected, b["caption"], b["terms"], allow)
    if problems:
        return problems

    from clipper import render as rd
    from clipper.crop import _probe_size, face_box_median, face_x_path, smooth_path
    from clipper.subtitles import build_ass, build_ass_phrases, chunk_phrases, chunk_words, subtitle_sheet
    from clipper.transcribe import align_corrected

    video, dur = Path(b["video"]), float(b["duration"])
    style, layout = load_style(CONFIG / "style.yaml"), load_layout(CONFIG / "style.yaml")
    if trim_bottom is not None:
        layout = replace(layout, trim_bottom_px=trim_bottom)
    machine_file = CONFIG.parent / "machine.yaml"
    machine = load_machine(machine_file if machine_file.exists() else CONFIG / "machine.example.yaml")
    encoder = rd.pick_encoder(machine)
    fixed = align_corrected(words, corrected)
    face = face_box_median(video, 0.0, dur) if layout.mode == "split" else None
    split = rd.resolve_layout(layout.mode, face) == "split"
    geo = rd.split_geometry(*_probe_size(video), face, layout) if split else None
    margin = rd.split_subtitle_margin(geo) if split else None
    if style.subtitle_mode == "word":
        ass_text = build_ass(chunk_words(fixed), style, margin_v=margin)
    else:
        kw = set(load_scoring(CONFIG / "scoring.yaml").reaction_words)
        ass_text = build_ass_phrases(
            chunk_phrases(fixed, style.max_words, style.max_chars), style, margin_v=margin, keywords=kw)
    ass = out / "clip.ass"
    ass.write_text(ass_text, encoding="utf-8")
    (out / "subtitle.txt").write_text(subtitle_sheet(fixed), encoding="utf-8")
    if split:
        rd.render_split(video, ass, out / "clip.mp4", 0.0, dur, geo, encoder)
    else:
        rd.render_clip(video, ass, out / "clip.mp4", 0.0, dur, smooth_path(face_x_path(video, 0.0, dur)), encoder)
    return []
