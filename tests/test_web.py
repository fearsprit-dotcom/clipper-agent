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
