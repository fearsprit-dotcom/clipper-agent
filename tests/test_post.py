from __future__ import annotations

from pathlib import Path

from clipper.post import PostText, read_post, write_post


def test_post_roundtrip_unicode_and_newlines(tmp_path: Path) -> None:
    post = PostText(
        hook="Nggak nyangka dia bilang gini 😱",
        title="Momen paling kocak di live tadi malam",
        caption="Baca sampai habis ya.\nIni beneran kejadian, bukan settingan.",
        hashtags=["fyp", "viral", "gaming"],
    )
    path = tmp_path / "post.txt"

    write_post(path, post)
    loaded = read_post(path)

    assert loaded == post


def test_post_not_in_video_pipeline() -> None:
    render_src = Path("clipper/render.py").read_text(encoding="utf-8")
    subtitles_src = Path("clipper/subtitles.py").read_text(encoding="utf-8")

    assert "import post" not in render_src
    assert "from clipper import post" not in render_src
    assert "import post" not in subtitles_src
    assert "from clipper import post" not in subtitles_src
