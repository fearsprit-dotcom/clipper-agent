from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "config"


def _machine_path() -> Path:
    p = CONFIG.parent / "machine.yaml"
    return p if p.exists() else CONFIG / "machine.example.yaml"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="clipper")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="penampil web lokal untuk clip di ready/")
    s.add_argument("--root", default=".", help="folder proyek yang berisi ready/ (default: .)")
    s.add_argument("--port", type=int, default=8765)
    s = sub.add_parser("prep", help="transkrip potongan video dan siapkan bahan koreksi kata")
    s.add_argument("--video", required=True, help="potongan video clip")
    s.add_argument("--meta", required=True, help="folder info.json, caption, dan live chat")
    s.add_argument("--start", type=float, required=True, help="detik awal potongan di video asli")
    s.add_argument("--duration", type=float, required=True)
    s.add_argument("--dir", required=True, help="folder kerja clip (bundle.json, corrected.txt)")
    s = sub.add_parser("render", help="periksa corrected.txt lalu render clip.mp4")
    s.add_argument("--dir", required=True, help="folder kerja hasil prep")
    s.add_argument("--allow", action="append", default=[], help="kata/angka tanpa sumber yang sudah dipastikan benar")
    s.add_argument("--trim-bottom", type=int, default=None, help="piksel taskbar yang dibuang dari dasar sumber")

    s = sub.add_parser("fetch", help="unduh metadata (info, komentar, caption, live chat) lewat yt-dlp")
    s.add_argument("--url", required=True)
    s.add_argument("--out", required=True, help="folder tujuan info.json dkk")

    s = sub.add_parser("score", help="hitung sinyal dan kandidat clip dari folder metadata")
    s.add_argument("--meta", required=True, help="folder berisi info.json, caption, live chat")
    s.add_argument("--duration", type=float, required=True, help="durasi video sumber (detik)")
    s.add_argument("--media", default=None, help="file video/audio untuk sinyal audio (opsional)")
    s.add_argument("--out", required=True, help="file JSON kandidat hasil")

    s = sub.add_parser("transcribe", help="transkrip satu file media dengan faster-whisper")
    s.add_argument("--media", required=True)
    s.add_argument("--language", default=None)
    s.add_argument("--hotwords", default=None, help="daftar istilah dipisah koma")
    s.add_argument("--out", required=True, help="file JSON daftar kata [[teks,start,end],...]")

    s = sub.add_parser("review", help="periksa clip hasil render (durasi, subtitle, keheningan)")
    s.add_argument("--dir", required=True, help="folder clip hasil render (bundle.json, clip.mp4)")

    s = sub.add_parser("export", help="salin clip.mp4 + post.txt yang lolos review ke ready/")
    s.add_argument("--dir", required=True, help="folder clip berisi clip.mp4 dan post.txt")
    s.add_argument("--ready", required=True, help="folder ready/ tujuan")

    s = sub.add_parser("report", help="tampilkan waktu tiap tahap dari run.json")
    s.add_argument("--dir", required=True, help="folder run (run.json)")

    s = sub.add_parser("bench", help="siapkan machine.yaml untuk komputer ini")
    s.add_argument("--out", default=None, help="tujuan machine.yaml (default: machine.yaml di folder proyek)")
    s.add_argument("--force", action="store_true", help="timpa machine.yaml yang sudah ada")

    s = sub.add_parser("enqueue", help="pecah video panjang per jam dan antrekan job (lokal per mesin)")
    s.add_argument("--queue", required=True, help="folder antrian (pending/, running/, done/, failed/)")
    s.add_argument("--source", required=True, help="URL atau file video")
    s.add_argument("--duration", type=float, required=True, help="durasi video (detik)")
    s.add_argument("--only", type=int, nargs="*", default=None, help="nomor potongan (1-based) yang diantrekan")

    s = sub.add_parser("run-local", help="seluruh alur untuk file video lokal, tanpa jaringan")
    s.add_argument("video")
    s.add_argument("--out", required=True, help="folder tujuan clip1/, clip2/, ...")
    s.add_argument(
        "--words", default=None,
        help="file JSON [[teks,start,end],...] pengganti transkrip whisper (wajib untuk uji tanpa model)",
    )

    args = p.parse_args(argv)
    if args.cmd == "serve":
        from clipper.web import serve

        serve(Path(args.root), args.port)
    elif args.cmd == "prep":
        from clipper.stage import prep

        print(prep(Path(args.video), Path(args.meta), args.start, args.duration, Path(args.dir)))
    elif args.cmd == "render":
        from clipper.stage import render

        problems = render(Path(args.dir), args.allow, args.trim_bottom)
        if problems:
            print("Koreksi ditolak:\n- " + "\n- ".join(problems), file=sys.stderr)
            sys.exit(2)
        print(Path(args.dir) / "clip.mp4")
    elif args.cmd == "fetch":
        from clipper.fetch import fetch_metadata

        print(fetch_metadata(args.url, Path(args.out)))
    elif args.cmd == "score":
        _cmd_score(args)
    elif args.cmd == "transcribe":
        from clipper.transcribe import transcribe_clip

        hotwords = args.hotwords.split(",") if args.hotwords else None
        words = transcribe_clip(Path(args.media), _load_machine().whisper_model, args.language, hotwords=hotwords)
        Path(args.out).write_text(
            json.dumps([[w.text, w.start, w.end] for w in words], ensure_ascii=False), encoding="utf-8",
        )
        print(args.out)
    elif args.cmd == "review":
        _cmd_review(args)
    elif args.cmd == "export":
        from clipper.post import read_post
        from clipper.upload import export_ready

        d = Path(args.dir)
        dest = export_ready(d / "clip.mp4", read_post(d / "post.txt"), Path(args.ready))
        print(dest)
    elif args.cmd == "report":
        from clipper.run import Run

        run = Run.load(Path(args.dir))
        for name, seconds in run.timings().items():
            print(f"{name}: {seconds:.1f}s")
    elif args.cmd == "bench":
        from clipper.bench import detect_settings, write_machine

        out = Path(args.out) if args.out else CONFIG.parent / "machine.yaml"
        if out.exists() and not args.force:
            print(f"{out} sudah ada (pakai --force untuk menimpa)")
        else:
            write_machine(out, detect_settings())
        print(out)
    elif args.cmd == "enqueue":
        from clipper.queue import enqueue

        for job in enqueue(Path(args.queue), args.source, args.duration, args.only):
            print(f"{job.id} {job.start:.0f}-{job.end:.0f}")
    elif args.cmd == "run-local":
        _cmd_run_local(args)


def _load_machine():
    from clipper.config import load_machine

    return load_machine(_machine_path())


def _cmd_score(args: argparse.Namespace) -> None:
    import json as _json

    from clipper.config import load_scoring
    from clipper.fetch import find_caption_file, parse_comments, parse_heatmap, parse_live_chat, parse_vtt
    from clipper.scoring import combine, load_content_scores, pick_candidates
    from clipper.signals import audio_signal, chat_signal, comment_signal, replay_signal
    from dataclasses import asdict

    meta = Path(args.meta)
    cfg = load_scoring(CONFIG / "scoring.yaml")
    info_file = next(iter(sorted(meta.glob("*.info.json"))), None)
    info = _json.loads(info_file.read_text(encoding="utf-8")) if info_file else {}
    chat_file = next(iter(sorted(meta.glob("*.live_chat.json"))), None)
    chat = list(parse_live_chat(chat_file)) if chat_file else []
    cap_file = find_caption_file(meta, info.get("language"))
    segments = parse_vtt(cap_file) if cap_file else []

    signals = {
        "chat": chat_signal(chat, args.duration, cfg.window_s, cfg.reaction_words) if chat else None,
        "komentar": comment_signal(parse_comments(info), args.duration, cfg.window_s),
        "replay": replay_signal(parse_heatmap(info), args.duration, cfg.window_s),
    }
    n = max((len(v) for v in signals.values() if v is not None), default=0)
    if args.media:
        signals["audio"] = audio_signal(Path(args.media), args.duration, cfg.window_s)
        n = len(signals["audio"])
    signals["konten"] = load_content_scores(meta / "content.json", n) if n else None

    scores = combine(signals, cfg.weights, n)
    candidates = pick_candidates(scores, segments, cfg, cfg.top_n)
    Path(args.out).write_text(
        _json.dumps([asdict(c) for c in candidates], ensure_ascii=False, indent=1), encoding="utf-8",
    )
    print(args.out)


def _cmd_review(args: argparse.Namespace) -> None:
    from clipper.config import load_style
    from clipper.reviewer import ClipMeta, check_clip, silence_ratio
    from clipper.subtitles import chunk_phrases
    from clipper.transcribe import align_corrected
    from clipper.types import Word

    d = Path(args.dir)
    b = json.loads((d / "bundle.json").read_text(encoding="utf-8"))
    words = [Word(t, s, e) for t, s, e in b["words"]]
    corrected = (d / "corrected.txt").read_text(encoding="utf-8")
    fixed = align_corrected(words, corrected)
    style = load_style(CONFIG / "style.yaml")
    chunks = chunk_phrases(fixed, style.max_words, style.max_chars) if fixed else []
    ratio = silence_ratio(d / "clip.mp4") if (d / "clip.mp4").exists() else 0.0
    meta = ClipMeta(
        start=0.0, end=float(b["duration"]), starts_on_sentence=True, ends_on_sentence=True,
        chunks=chunks, style=style, silence_ratio=ratio,
    )
    issues = check_clip(meta)
    if not issues:
        print("Tidak ada masalah.")
        return
    for issue in issues:
        print(f"{issue.code}: {issue.message}" + (" [fatal]" if issue.fatal else ""))
    if any(i.fatal for i in issues):
        sys.exit(2)


def _cmd_run_local(args: argparse.Namespace) -> None:
    from clipper.config import load_scoring, load_style
    from clipper.runlocal import run_local
    from clipper.types import Word

    if not args.words:
        print("--words wajib: belum ada transkrip otomatis tanpa izin unduh model (lihat CLAUDE.md).",
              file=sys.stderr)
        sys.exit(2)
    raw = json.loads(Path(args.words).read_text(encoding="utf-8"))
    words = [Word(t, s, e) for t, s, e in raw]
    machine = _load_machine()
    scoring = load_scoring(CONFIG / "scoring.yaml")
    style = load_style(CONFIG / "style.yaml")
    dirs = run_local(Path(args.video), Path(args.out), machine, scoring, style, words)
    for d in dirs:
        print(d)


if __name__ == "__main__":
    main()
