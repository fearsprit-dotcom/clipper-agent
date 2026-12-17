"""Penampil web lokal: lihat clip di folder `ready/` beserta subtitle, teks postingan, dan skor.

Hanya mendengarkan 127.0.0.1 dan hanya menyajikan `ready/<nama>/clip.mp4` (dengan dukungan Range
supaya video bisa di-seek).
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlsplit

_NAME_OK = re.compile(r"^[\w][\w.\- ]*$")
_VIDEO = "clip.mp4"
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
_MAX_BODY = 4096
_SCORING = Path(__file__).resolve().parents[1] / "config" / "scoring.yaml"


def valid_youtube_url(url: object) -> bool:
    if not isinstance(url, str) or len(url) > 300:
        return False
    parts = urlsplit(url.strip())
    return parts.scheme in ("http", "https") and (parts.hostname or "").lower() in _YOUTUBE_HOSTS


def _default_clipper(root: Path) -> Callable:
    def run(url: str, on_stage: Callable[[str], None]) -> list[Path]:
        from clipper.autoclip import auto_clip
        from clipper.config import load_machine, load_scoring, load_style
        from clipper.fetch import download_section, fetch_metadata
        from clipper.transcribe import transcribe_clip

        cfg = _SCORING.parent
        machine_file = cfg.parent / "machine.yaml"
        machine = load_machine(machine_file if machine_file.is_file() else cfg / "machine.example.yaml")
        return auto_clip(
            url, root / "work" / ("auto-" + uuid.uuid4().hex[:8]), root / "ready", machine,
            load_scoring(_SCORING), load_style(cfg / "style.yaml"),
            fetcher=fetch_metadata, downloader=download_section,
            transcriber=lambda m: transcribe_clip(m, machine.whisper_model), on_stage=on_stage,
        )
    return run


def _run_clip(job: dict, url: str, clipper: Callable) -> None:
    try:
        job["clips"] = [Path(p).name for p in clipper(url, lambda s: job.__setitem__("stage", s))]
        job["status"] = "done"
    except Exception as e:  # noqa: BLE001
        job["error"] = str(e) or type(e).__name__
        job["status"] = "error"


def _run_analysis(root: Path, job: dict, url: str, fetcher: Callable) -> None:
    from clipper.analyze import analyze
    from clipper.config import load_scoring

    try:
        out = root / "work" / "analisis" / job["id"]
        info_file = Path(fetcher(url, out))
        info = json.loads(info_file.read_text(encoding="utf-8"))
        duration = float(info.get("duration") or 0)
        if duration <= 0:
            raise RuntimeError("durasi video tidak diketahui")
        job["analysis"] = analyze(out, duration, load_scoring(_SCORING))
        job["status"] = "done"
    except Exception as e:  # noqa: BLE001 - dilaporkan ke halaman
        job["error"] = str(e) or type(e).__name__
        job["status"] = "error"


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


def make_server(root: Path, port: int = 8765, fetcher: Callable | None = None,
                clipper: Callable | None = None) -> ThreadingHTTPServer:
    root = Path(root).resolve()
    if fetcher is None:
        from clipper.fetch import fetch_metadata as fetcher
    jobs: dict[str, dict] = {}
    if clipper is None:
        clipper = _default_clipper(root)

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
            if len(parts) == 4 and parts[1] == "api" and parts[2] == "jobs":
                job = jobs.get(parts[3])
                if job is None:
                    return self._json(404, {"error": "job tidak ada"})
                return self._json(200, job)
            if len(parts) == 4 and parts[1] == "media" and parts[3] == _VIDEO and _NAME_OK.match(parts[2]):
                f = root / "ready" / parts[2] / _VIDEO
                if f.is_file():
                    return self._media(f)
            self._not_found()

        def _json(self, status: int, obj: dict):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

        def _same_origin(self) -> bool:
            port = self.server.server_address[1]
            allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
            origin = self.headers.get("Origin")
            return origin is None or origin in allowed

        def do_POST(self):
            route = urlsplit(self.path).path
            if route not in ("/api/analyze", "/api/clip"):
                return self._not_found()
            if not self._same_origin():
                return self._json(403, {"error": "asal permintaan ditolak"})
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._json(400, {"error": "harus JSON"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= _MAX_BODY:
                    raise ValueError
                url = json.loads(self.rfile.read(length)).get("url")
            except (ValueError, AttributeError):
                return self._json(400, {"error": "permintaan tidak valid"})
            if not valid_youtube_url(url):
                return self._json(400, {"error": "hanya link YouTube (youtube.com atau youtu.be)"})
            job = {"id": uuid.uuid4().hex[:10], "status": "running", "url": url.strip()}
            jobs[job["id"]] = job
            if route == "/api/clip":
                threading.Thread(target=_run_clip, args=(job, job["url"], clipper), daemon=True).start()
            else:
                threading.Thread(target=_run_analysis, args=(root, job, job["url"], fetcher), daemon=True).start()
            self._json(202, {"id": job["id"]})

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
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>
  :root { --bg:#f4e3cf; --panel:#ffffff; --panel2:#faf1e4; --line:#ece0cc; --text:#1a1a1a; --dim:#8c8378;
    --accent:#ff6a2b; --accent-text:#ffffff; --dark:#1a1a1a; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 Poppins,system-ui,Segoe UI,sans-serif; }
  header { padding:16px 24px; border-bottom:1px solid var(--line); display:flex; gap:12px; align-items:baseline; }
  header h1 { font-size:19px; margin:0; letter-spacing:.2px; font-weight:800; }
  header span { color:var(--dim); font-size:13px; }
  main { display:grid; grid-template-columns:260px 1fr; min-height:calc(100vh - 57px); }
  nav { border-right:1px solid var(--line); padding:12px; overflow:auto; }
  nav button { display:block; width:100%; text-align:left; background:var(--panel); border:1px solid var(--line);
    color:var(--text); padding:11px 14px; border-radius:16px; cursor:pointer; font:inherit;
    box-shadow:0 1px 3px rgba(26,20,10,.05); margin-bottom:8px; }
  nav button:hover { border-color:var(--accent); }
  nav button[aria-current="true"] { background:var(--dark); color:#fff; border-color:var(--dark); }
  nav button[aria-current="true"] small { color:#d8d3cc; }
  nav small { display:block; color:var(--dim); }
  section { padding:24px; display:grid; grid-template-columns:minmax(260px,360px) 1fr; gap:26px; align-items:start; }
  video { width:100%; aspect-ratio:9/16; background:#000; border-radius:24px; border:1px solid var(--line); }
  h2 { font-size:13px; text-transform:uppercase; letter-spacing:1px; color:var(--dim); margin:0 0 6px; font-weight:600; }
  .box { background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:12px 14px; margin-bottom:18px;
    white-space:pre-wrap; word-break:break-word; box-shadow:0 1px 3px rgba(26,20,10,.05); }
  .kv { display:flex; gap:22px; flex-wrap:wrap; }
  .kv b { display:block; font-size:24px; color:var(--accent); font-weight:800; }
  .empty { color:var(--dim); padding:40px; }
  .tabs { margin-left:auto; display:flex; gap:6px; }
  .tabs button, #go { background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:999px;
    padding:7px 18px; cursor:pointer; font:inherit; font-weight:600; }
  .tabs button[aria-pressed="true"], #go { background:var(--dark); color:#fff; border-color:var(--dark); }
  #analysis { padding:24px; max-width:1000px; }
  #analysis form { display:flex; gap:10px; margin-bottom:18px; }
  #analysis input { flex:1; background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:999px;
    padding:11px 18px; font:inherit; box-shadow:0 1px 3px rgba(26,20,10,.05); }
  #analysis input:focus { outline:none; border-color:var(--accent); }
  #mk { background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:999px;
    padding:11px 18px; font:inherit; font-weight:600; cursor:pointer; white-space:nowrap; }
  #mk:hover { border-color:var(--accent); color:var(--accent); }
  .bars { display:flex; align-items:flex-end; gap:3px; height:120px; margin-bottom:6px; }
  .bars div { flex:1; background:var(--accent); min-height:2px; border-radius:3px 3px 0 0; }
  .axis { display:flex; justify-content:space-between; color:var(--dim); font-size:12px; margin-bottom:18px; }
  .wrow { display:flex; align-items:center; gap:10px; margin:4px 0; }
  .wrow span { width:80px; color:var(--dim); } .wrow i { display:block; height:10px; background:var(--accent); border-radius:5px; }
  .chips { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:18px; }
  .chips span { background:var(--panel); border:1px solid var(--line); border-radius:999px; padding:3px 12px;
    box-shadow:0 1px 3px rgba(26,20,10,.05); }
  .chips small { color:var(--dim); margin-left:6px; }
  .err { color:#d8432a; }
  @media (max-width:820px){ main{grid-template-columns:1fr} nav{border-right:0;border-bottom:1px solid var(--line)} section{grid-template-columns:1fr} }
</style>
</head>
<body>
<header><h1>Clipper</h1><span id="count"></span>
  <div class="tabs"><button id="tab-clips" aria-pressed="true">Clip</button><button id="tab-analysis" aria-pressed="false">Analisis viral</button></div>
</header>
<div id="analysis" hidden>
  <form id="aform"><input id="url" type="url" placeholder="Tempel link YouTube..." required><button id="go">Analisis</button><button id="mk" type="button">Buat clip otomatis</button></form>
  <div id="astatus" class="empty"></div>
  <div id="aresult"></div>
</div>
<main id="clipsview">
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

function tab(name) {
  document.getElementById("analysis").hidden = name !== "analysis";
  document.getElementById("clipsview").hidden = name !== "clips";
  document.getElementById("tab-clips").setAttribute("aria-pressed", name === "clips");
  document.getElementById("tab-analysis").setAttribute("aria-pressed", name === "analysis");
}
document.getElementById("tab-clips").onclick = () => tab("clips");
document.getElementById("tab-analysis").onclick = () => tab("analysis");

const LABEL = {chat:"Chat", komentar:"Komentar", replay:"Replay", audio:"Audio", konten:"Isi"};
function renderAnalysis(a) {
  const r = document.getElementById("aresult"); r.replaceChildren();
  if (a.title) r.append(el("h2", "Video"), el("div", a.title + " (" + fmt(a.duration) + ")", "box"));
  r.append(el("h2", "Rumus skor"), el("div", a.formula.text, "box"));
  const wmax = Math.max(...Object.values(a.formula.weights));
  Object.entries(a.formula.weights).forEach(([k, w]) => {
    const row = el("div", null, "wrow"); const bar = el("i"); bar.style.width = (w / wmax * 220) + "px";
    const note = a.signals_present[k] === false ? " (tidak ada di video ini, bobot dibagi ulang)" : "";
    row.append(el("span", LABEL[k] || k), bar, el("small", w.toFixed(2) + note)); r.append(row);
  });
  r.append(el("div", "Jendela " + a.formula.window_s + " dtk. Clip mulai " + a.formula.lookback[0] + "-" + a.formula.lookback[1] +
    " dtk sebelum puncak, durasi " + a.formula.clip[0] + "-" + a.formula.clip[1] + " dtk.", "empty"));
  r.append(el("h2", "Skor per jendela waktu"));
  const bars = el("div", null, "bars"); const top = Math.max(...a.windows.map(w => w.score), 0.0001);
  a.windows.forEach(w => { const b = el("div"); b.style.height = Math.max(2, w.score / top * 100) + "%";
    b.title = fmt(w.start) + " skor " + w.score.toFixed(2); bars.append(b); });
  const axis = el("div", null, "axis"); axis.append(el("span", "0:00"), el("span", fmt(a.duration))); r.append(bars, axis);
  r.append(el("h2", "Momen paling berpotensi viral"));
  if (!a.top_moments.length) r.append(el("div", "Tidak ada sinyal menonjol (video tanpa chat, komentar, atau most replayed).", "box"));
  a.top_moments.forEach((m, i) => r.append(el("div", (i + 1) + ". " + fmt(m.start) + "-" + fmt(m.end) +
    "  skor " + m.score.toFixed(2) + "  -  " + m.reason, "box")));
  r.append(el("h2", "Kata yang paling sering muncul"));
  const chips = el("div", null, "chips");
  a.top_words.forEach(w => { const c = el("span", w.word); c.append(el("small", String(w.count))); chips.append(c); });
  r.append(chips);
}
document.getElementById("mk").onclick = async () => {
  const url = document.getElementById("url").value; const st = document.getElementById("astatus");
  if (!url) { st.className = "err"; st.textContent = "Tempel link dulu."; return; }
  if (!confirm("Ini akan mengunduh potongan video dari link dan, pada pemakaian pertama, model whisper. Lanjut?")) return;
  st.className = "empty"; st.textContent = "Memulai...";
  const res = await fetch("/api/clip", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({url})});
  const body = await res.json();
  if (!res.ok) { st.className = "err"; st.textContent = body.error; return; }
  for (;;) {
    await new Promise(ok => setTimeout(ok, 1500));
    const job = await (await fetch("/api/jobs/" + body.id, {cache:"no-store"})).json();
    if (job.status === "running") { st.textContent = job.stage || "memproses..."; continue; }
    if (job.status === "error") { st.className = "err"; st.textContent = "Gagal: " + job.error; return; }
    st.textContent = "Selesai: " + job.clips.length + " clip. Buka tab Clip dan muat ulang halaman."; return;
  }
};
document.getElementById("aform").onsubmit = async ev => {
  ev.preventDefault();
  const st = document.getElementById("astatus"); st.className = "empty"; st.textContent = "Mengambil data video...";
  document.getElementById("aresult").replaceChildren();
  const res = await fetch("/api/analyze", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({url: document.getElementById("url").value})});
  const body = await res.json();
  if (!res.ok) { st.className = "err"; st.textContent = body.error; return; }
  for (;;) {
    await new Promise(ok => setTimeout(ok, 1000));
    const job = await (await fetch("/api/jobs/" + body.id, {cache:"no-store"})).json();
    if (job.status === "running") continue;
    if (job.status === "error") { st.className = "err"; st.textContent = "Gagal: " + job.error; return; }
    st.textContent = ""; renderAnalysis(job.analysis); return;
  }
};
</script>
</body>
</html>
"""
