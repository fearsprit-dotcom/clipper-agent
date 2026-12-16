"""Penampil web lokal: lihat clip di folder `ready/` beserta subtitle, teks postingan, dan skor.

Hanya mendengarkan 127.0.0.1 dan hanya menyajikan `ready/<nama>/clip.mp4` (dengan dukungan Range
supaya video bisa di-seek).
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

_NAME_OK = re.compile(r"^[\w][\w.\- ]*$")
_VIDEO = "clip.mp4"


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def list_clips(root: Path) -> list[dict]:
    ready = Path(root) / "ready"
    if not ready.is_dir():
        return []
    out: list[dict] = []
    for d in sorted(p for p in ready.iterdir() if p.is_dir()):
        if not (d / _VIDEO).is_file():
            continue
        try:
            meta = json.loads(_read(d / "meta.json") or "{}")
            if not isinstance(meta, dict):
                meta = {}
        except json.JSONDecodeError:
            meta = {}
        out.append({
            "name": d.name,
            "video": f"/media/{d.name}/{_VIDEO}",
            "post": _read(d / "post.txt"),
            "subtitle": _read(d / "subtitle.txt"),
            "meta": meta,
        })
    return out


def _parse_range(header: str, size: int) -> tuple[int, int] | None:
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not m or (not m.group(1) and not m.group(2)):
        return None
    if m.group(1):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
    else:  # suffix: 2 byte terakhir = "-2"
        start = max(0, size - int(m.group(2)))
        end = size - 1
    end = min(end, size - 1)
    return (start, end) if 0 <= start <= end else None


def make_server(root: Path, port: int = 8765) -> ThreadingHTTPServer:
    root = Path(root).resolve()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # tenang
            pass

        def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _not_found(self):
            self._send(404, b"tidak ditemukan", "text/plain; charset=utf-8")

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                return self._send(200, INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
            if path == "/api/clips":
                body = json.dumps(list_clips(root), ensure_ascii=False).encode("utf-8")
                return self._send(200, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})
            parts = path.split("/")
            if len(parts) == 4 and parts[1] == "media" and parts[3] == _VIDEO and _NAME_OK.match(parts[2]):
                f = root / "ready" / parts[2] / _VIDEO
                if f.is_file():
                    return self._media(f)
            self._not_found()

        def _media(self, f: Path):
            size = f.stat().st_size
            rng = self.headers.get("Range")
            start, end, status = 0, size - 1, 200
            if rng:
                parsed = _parse_range(rng, size)
                if parsed is None:
                    return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
                start, end = parsed
                status = 206
            self.send_response(status)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            try:
                with open(f, "rb") as fh:
                    fh.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = fh.read(min(1 << 16, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # browser menutup koneksi (mis. saat seek)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(root: Path, port: int = 8765) -> None:
    srv = make_server(root, port)
    print(f"Clipper web: http://127.0.0.1:{srv.server_address[1]}  (Ctrl+C untuk berhenti)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


INDEX_HTML = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clipper</title>
<style>
  :root { --bg:#14161a; --panel:#1d2026; --line:#2c3038; --text:#e8eaee; --dim:#9aa1ad; --accent:#ffd400; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 system-ui,Segoe UI,sans-serif; }
  header { padding:14px 22px; border-bottom:1px solid var(--line); display:flex; gap:12px; align-items:baseline; }
  header h1 { font-size:18px; margin:0; letter-spacing:.2px; }
  header span { color:var(--dim); font-size:13px; }
  main { display:grid; grid-template-columns:260px 1fr; min-height:calc(100vh - 53px); }
  nav { border-right:1px solid var(--line); padding:10px; overflow:auto; }
  nav button { display:block; width:100%; text-align:left; background:none; border:1px solid transparent;
    color:var(--text); padding:10px 12px; border-radius:8px; cursor:pointer; font:inherit; }
  nav button:hover { background:var(--panel); }
  nav button[aria-current="true"] { background:var(--panel); border-color:var(--line); }
  nav small { display:block; color:var(--dim); }
  section { padding:22px; display:grid; grid-template-columns:minmax(260px,360px) 1fr; gap:26px; align-items:start; }
  video { width:100%; aspect-ratio:9/16; background:#000; border-radius:14px; border:1px solid var(--line); }
  h2 { font-size:13px; text-transform:uppercase; letter-spacing:1px; color:var(--dim); margin:0 0 6px; font-weight:600; }
  .box { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; margin-bottom:18px;
    white-space:pre-wrap; word-break:break-word; }
  .kv { display:flex; gap:22px; flex-wrap:wrap; }
  .kv b { display:block; font-size:22px; color:var(--accent); }
  .empty { color:var(--dim); padding:40px; }
  @media (max-width:820px){ main{grid-template-columns:1fr} nav{border-right:0;border-bottom:1px solid var(--line)} section{grid-template-columns:1fr} }
</style>
</head>
<body>
<header><h1>Clipper</h1><span id="count"></span></header>
<main>
  <nav id="list" aria-label="Daftar clip"></nav>
  <div id="detail"></div>
</main>
<script>
const fmt = s => { s = Math.round(s); return Math.floor(s/60) + ":" + String(s%60).padStart(2,"0"); };
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };

function show(clip, btn) {
  document.querySelectorAll("nav button").forEach(b => b.removeAttribute("aria-current"));
  btn.setAttribute("aria-current", "true");
  const d = document.getElementById("detail"); d.replaceChildren();
  const s = el("section");
  const v = el("video"); v.controls = true; v.src = clip.video; v.playsInline = true;
  const info = el("div");
  const m = clip.meta || {};
  const kv = el("div", null, "kv kvwrap");
  if (m.score != null) { const k = el("div"); k.append(el("b", Number(m.score).toFixed(1)), el("span", "skor")); kv.append(k); }
  if (m.start != null && m.end != null) { const k = el("div"); k.append(el("b", fmt(m.start) + "–" + fmt(m.end)), el("span", "posisi di video asli")); kv.append(k); }
  if (m.layout) { const k = el("div"); k.append(el("b", m.layout), el("span", "layout")); kv.append(k); }
  if (kv.children.length) { info.append(kv, el("div", null, "")); kv.style.marginBottom = "18px"; }
  if (m.source) { const h = el("h2", "Sumber"); info.append(h, el("div", m.source, "box")); }
  info.append(el("h2", "Teks postingan (post.txt)"), el("div", clip.post || "(belum ada)", "box"));
  info.append(el("h2", "Subtitle (subtitle.txt)"), el("div", clip.subtitle || "(belum ada)", "box"));
  s.append(v, info); d.append(s);
}

fetch("/api/clips", {cache:"no-store"}).then(r => r.json()).then(clips => {
  document.getElementById("count").textContent = clips.length + " clip";
  const nav = document.getElementById("list");
  if (!clips.length) { document.getElementById("detail").append(el("div", "Belum ada clip di folder ready/.", "empty")); return; }
  clips.forEach((c, i) => {
    const b = el("button"); b.append(el("span", c.name));
    if (c.meta && c.meta.score != null) b.append(el("small", "skor " + Number(c.meta.score).toFixed(1)));
    b.onclick = () => show(c, b); nav.append(b);
    if (i === 0) show(c, b);
  });
});
</script>
</body>
</html>
"""
