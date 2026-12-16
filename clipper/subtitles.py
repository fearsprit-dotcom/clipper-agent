from __future__ import annotations

from clipper.config import Style
from clipper.types import Word

_BREAK_AFTER = (".", "?", "!", ",", ";", ":")
_MAX_LINE_CHARS = 16


def chunk_words(
    words: list[Word], min_words: int = 2, max_words: int = 4, pause_s: float = 0.4
) -> list[list[Word]]:
    """Kelompokkan 2-4 kata per tampilan, putus di tanda baca atau jeda."""
    chunks: list[list[Word]] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        brk = len(cur) >= max_words
        if nxt is not None and len(cur) >= min_words:
            if w.text.endswith(_BREAK_AFTER) or nxt.start - w.end > pause_s:
                brk = True
        if brk or nxt is None:
            chunks.append(cur)
            cur = []
    if len(chunks) >= 2 and len(chunks[-1]) < min_words:
        prev, last = chunks[-2], chunks[-1]
        if len(prev) + len(last) <= max_words:
            prev.extend(last)
            chunks.pop()
        else:
            while len(last) < min_words and len(prev) > min_words:
                last.insert(0, prev.pop())
    return chunks


def _ass_time(sec: float) -> str:
    cs = max(0, round(sec * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def _bgr(hex_rgb: str) -> str:
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"{b}{g}{r}".upper()


def _clean(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\\", "")


def _split_index(tokens: list[str]) -> int | None:
    """Indeks kata pertama baris ke-2, atau None bila cukup satu baris."""
    if len(tokens) < 2 or len(" ".join(tokens)) <= _MAX_LINE_CHARS:
        return None
    best, best_diff = 1, None
    for k in range(1, len(tokens)):
        diff = abs(len(" ".join(tokens[:k])) - len(" ".join(tokens[k:])))
        if best_diff is None or diff < best_diff:
            best, best_diff = k, diff
    return best


def build_ass(
    chunks: list[list[Word]], style: Style, width: int = 1080, height: int = 1920,
    margin_v: int | None = None,
) -> str:
    """`margin_v` (piksel dari tepi bawah) menimpa margin bawah, mis. agar teks duduk di sambungan split."""
    primary = _bgr(style.primary)
    hl_tag = "{\\c&H" + _bgr(style.highlight) + "&}"
    reset_tag = "{\\c&H" + primary + "&}"
    margin_v = round(height * style.bottom_margin_pct) if margin_v is None else margin_v
    margin_h = round(width * style.right_margin_pct)
    head = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{style.font},{style.size},&H00{primary},&H00{primary},&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,0,0,1,{style.outline},0,2,{margin_h},{margin_h},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events: list[str] = []
    for chunk in chunks:
        tokens = [_clean(w.text) for w in chunk]
        split = _split_index(tokens)
        for i, w in enumerate(chunk):
            start = w.start
            end = chunk[i + 1].start if i + 1 < len(chunk) else w.end
            end = max(end, start + 0.01)
            parts: list[str] = []
            for j, tok in enumerate(tokens):
                if j > 0:
                    parts.append("\\N" if j == split else " ")
                parts.append(f"{hl_tag}{tok}{reset_tag}" if j == i else tok)
            events.append(
                f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{''.join(parts)}"
            )
    return "\n".join(head + events) + "\n"


def subtitle_sheet(words: list[Word]) -> str:
    """Teks polos untuk disunting pengguna; baris baru setelah akhir kalimat."""
    lines: list[list[str]] = [[]]
    for w in words:
        lines[-1].append(w.text)
        if w.text.endswith((".", "?", "!")):
            lines.append([])
    return "\n".join(" ".join(ln) for ln in lines if ln) + "\n"
