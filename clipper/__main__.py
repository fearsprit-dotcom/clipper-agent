from __future__ import annotations

import argparse
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="clipper")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="penampil web lokal untuk clip di ready/")
    s.add_argument("--root", default=".", help="folder proyek yang berisi ready/ (default: .)")
    s.add_argument("--port", type=int, default=8765)
    args = p.parse_args(argv)
    if args.cmd == "serve":
        from clipper.web import serve

        serve(Path(args.root), args.port)


if __name__ == "__main__":
    main()
