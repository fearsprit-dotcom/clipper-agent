from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PostText:
    hook: str
    title: str
    caption: str
    hashtags: list[str]


def write_post(path: Path, post: PostText) -> None:
    lines = [
        f"hook: {post.hook}",
        f"title: {post.title}",
        f"caption: {post.caption}",
        f"hashtags: {' '.join(post.hashtags)}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_post(path: Path) -> PostText:
    text = path.read_text(encoding="utf-8")
    values: dict[str, str] = {}
    current_key: str | None = None
    for line in text.split("\n"):
        matched = False
        for key in ("hook", "title", "caption", "hashtags"):
            prefix = f"{key}: "
            if line.startswith(prefix):
                values[key] = line[len(prefix):]
                current_key = key
                matched = True
                break
        if not matched and current_key is not None:
            values[current_key] += "\n" + line

    for key in ("hook", "title", "caption", "hashtags"):
        values.setdefault(key, "")

    if values["caption"].endswith("\n"):
        values["caption"] = values["caption"][:-1]
    if values["hashtags"].endswith("\n"):
        values["hashtags"] = values["hashtags"][:-1]

    hashtags = values["hashtags"].split() if values["hashtags"] else []
    return PostText(
        hook=values["hook"],
        title=values["title"],
        caption=values["caption"],
        hashtags=hashtags,
    )
