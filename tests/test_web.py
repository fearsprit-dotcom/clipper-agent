import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from clipper.web import list_clips, make_server


def make_clip(root: Path, name: str, video=b"0123456789ABCDEF", **files):
    d = root / "ready" / name
    d.mkdir(parents=True)
    if video is not None:
        (d / "clip.mp4").write_bytes(video)
    for fname, content in files.items():
        (d / fname.replace("_", ".")).write_text(content, encoding="utf-8")
    return d


def test_list_clips_reads_ready_folder(tmp_path):
    make_clip(tmp_path, "b-klip", post_txt="hook: halo", subtitle_txt="baris satu\n",
              meta_json=json.dumps({"score": 97.9, "start": 10.0, "end": 70.0}))
    make_clip(tmp_path, "a-klip")
    clips = list_clips(tmp_path)
    assert [c["name"] for c in clips] == ["a-klip", "b-klip"]  # urut nama
    b = clips[1]
    assert b["post"] == "hook: halo" and b["subtitle"] == "baris satu\n"
    assert b["meta"]["score"] == 97.9
    assert b["video"] == "/media/b-klip/clip.mp4"
    assert clips[0]["post"] == "" and clips[0]["meta"] == {}


def test_list_clips_skips_folders_without_video_and_bad_meta(tmp_path):
    make_clip(tmp_path, "tanpa-video", video=None, post_txt="x")
    make_clip(tmp_path, "meta-rusak", meta_json="{bukan json")
    assert [c["name"] for c in list_clips(tmp_path)] == ["meta-rusak"]
    assert list_clips(tmp_path)[0]["meta"] == {}
    assert list_clips(tmp_path / "tidak-ada") == []


@pytest.fixture
def server(tmp_path):
    make_clip(tmp_path, "a", post_txt="hook: halo")
    (tmp_path / "rahasia.txt").write_text("jangan bocor", encoding="utf-8")
    srv = make_server(tmp_path, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", srv
    srv.shutdown()
    srv.server_close()


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_server_binds_localhost_only(server):
    _, srv = server
    assert srv.server_address[0] == "127.0.0.1"


def test_index_and_api(server):
    base, _ = server
    status, headers, body = get(base + "/")
    assert status == 200 and "text/html" in headers["Content-Type"]
    assert b"Clipper" in body
    status, _, body = get(base + "/api/clips")
    assert status == 200
    assert json.loads(body)[0]["name"] == "a"


def test_media_supports_range_for_seeking(server):
    base, _ = server
    status, headers, body = get(base + "/media/a/clip.mp4")
    assert status == 200 and body == b"0123456789ABCDEF"
    assert headers["Accept-Ranges"] == "bytes"
    status, headers, body = get(base + "/media/a/clip.mp4", {"Range": "bytes=2-5"})
    assert status == 206 and body == b"2345"
    assert headers["Content-Range"] == "bytes 2-5/16"
    status, _, body = get(base + "/media/a/clip.mp4", {"Range": "bytes=10-"})
    assert status == 206 and body == b"ABCDEF"


def test_media_blocks_path_traversal_and_unknown_files(server):
    base, _ = server
    for path in ("/media/..%2f..%2frahasia.txt", "/media/a/../../rahasia.txt",
                 "/media/a/post.txt", "/media/tidak-ada/clip.mp4", "/media/a/clip.mp4/x"):
        status, _, body = get(base + path)
        assert status == 404, path
        assert b"jangan bocor" not in body


# ---------- analisis viral (tempel link) ----------
import shutil
import time

FIX = Path(__file__).parent / "fixtures"


def fake_fetcher(url, out):
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIX / "info.json", out / "abc.info.json")
    shutil.copy(FIX / "chat.jsonl", out / "abc.live_chat.json")
    shutil.copy(FIX / "sample.vtt", out / "abc.id-orig.vtt")
    return out / "abc.info.json"


def failing_fetcher(url, out):
    raise RuntimeError("yt-dlp gagal")


@pytest.fixture
def analyze_server(tmp_path):
    def start(fetcher):
        srv = make_server(tmp_path, port=0, fetcher=fetcher)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    servers = []
    yield start
    for s in servers:
        s.shutdown()
        s.server_close()


def post(url, payload, headers=None):
    h = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def wait_job(base, job_id):
    for _ in range(100):
        _, _, body = get(f"{base}/api/jobs/{job_id}")
        job = json.loads(body)
        if job["status"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("job tidak selesai")


def test_analyze_job_returns_analysis(analyze_server):
    base = analyze_server(fake_fetcher)
    status, body = post(base + "/api/analyze", {"url": "https://www.youtube.com/watch?v=abc"})
    assert status == 202
    job = wait_job(base, body["id"])
    assert job["status"] == "done"
    assert job["analysis"]["top_moments"]
    assert job["analysis"]["formula"]["weights"]["chat"] == 0.30


def test_analyze_reports_fetch_error(analyze_server):
    base = analyze_server(failing_fetcher)
    _, body = post(base + "/api/analyze", {"url": "https://youtu.be/abc"})
    job = wait_job(base, body["id"])
    assert job["status"] == "error" and "yt-dlp gagal" in job["error"]


def test_analyze_rejects_non_youtube_url(analyze_server):
    base = analyze_server(fake_fetcher)
    for bad in ("file:///etc/passwd", "http://evil.example/x", "bukan url", "", "https://youtube.com.evil.example/x"):
        status, _ = post(base + "/api/analyze", {"url": bad})
        assert status == 400, bad


def test_analyze_rejects_cross_site_origin(analyze_server):
    base = analyze_server(fake_fetcher)
    status, _ = post(base + "/api/analyze", {"url": "https://youtu.be/abc"}, {"Origin": "http://evil.example"})
    assert status == 403


def test_unknown_job_is_404(analyze_server):
    base = analyze_server(fake_fetcher)
    status, _, _ = get(base + "/api/jobs/tidak-ada")
    assert status == 404


# ---------- clip otomatis dari link ----------
def test_clip_job_runs_pipeline_and_reports_clips(tmp_path):
    seen = {}

    def fake_clipper(url, on_stage):
        seen["url"] = url
        on_stage("render")
        return [tmp_path / "ready" / "clip1"]

    srv = make_server(tmp_path, port=0, clipper=fake_clipper)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        status, body = post(base + "/api/clip", {"url": "https://youtu.be/abc"})
        assert status == 202
        job = wait_job(base, body["id"])
        assert job["status"] == "done" and job["clips"] == ["clip1"]
        assert seen["url"] == "https://youtu.be/abc"
        for bad in ("http://evil.example/x", ""):
            assert post(base + "/api/clip", {"url": bad})[0] == 400
        assert post(base + "/api/clip", {"url": "https://youtu.be/abc"}, {"Origin": "http://evil.example"})[0] == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_clip_job_reports_error(tmp_path):
    def boom(url, on_stage):
        raise RuntimeError("tidak ada momen")

    srv = make_server(tmp_path, port=0, clipper=boom)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        _, body = post(base + "/api/clip", {"url": "https://youtu.be/abc"})
        job = wait_job(base, body["id"])
        assert job["status"] == "error" and "tidak ada momen" in job["error"]
    finally:
        srv.shutdown()
        srv.server_close()
