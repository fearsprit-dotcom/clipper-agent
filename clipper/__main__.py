from __future__ import annotations

import argparse
import sys
from pathlib import Path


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


if __name__ == "__main__":
    main()
