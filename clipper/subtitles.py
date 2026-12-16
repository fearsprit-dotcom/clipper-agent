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


def _split_index(tokens: list[str], limit: int = _MAX_LINE_CHARS) -> int | None:
    """Indeks kata pertama baris ke-2, atau None bila cukup satu baris."""
    if len(tokens) < 2 or len(" ".join(tokens)) <= limit:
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


_SENTENCE_END = (".", "?", "!")
_PHRASE_LINE_CHARS = 18
_HOLD_S = 0.25
_UNITS = {"juta", "jt", "ribu", "rb", "miliar", "milyar", "triliun", "ratus", "persen", "%"}


def chunk_phrases(
    words: list[Word], max_words: int = 6, max_chars: int = 30, pause_s: float = 0.4
) -> list[list[Word]]:
    """Kelompokkan kata jadi frasa: ikuti akhir kalimat, koma, dan jeda dulu; bagi rata bila terlalu panjang."""
    def chars(ws: list[Word]) -> int:
        return len(" ".join(w.text for w in ws))

    def fits(ws: list[Word]) -> bool:
        return len(ws) <= max_words and chars(ws) <= max_chars

    units: list[list[Word]] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        cur.append(w)
        if i + 1 == len(words):
            break
        gap = words[i + 1].start - w.end
        if w.text.endswith(_SENTENCE_END) or (
            len(cur) >= 2 and (w.text.endswith((",", ";", ":")) or gap > pause_s)
        ):
            units.append(cur)
            cur = []
    if cur:
        units.append(cur)

    merged: list[list[Word]] = []
    for u in units:  # kata tunggal ("Nggak.") menempel ke frasa berikutnya
        if merged and len(merged[-1]) == 1 and fits(merged[-1] + u):
            merged[-1] = merged[-1] + u
        else:
            merged.append(u)
    if len(merged) >= 2 and len(merged[-1]) == 1 and fits(merged[-2] + merged[-1]):
        merged[-2] = merged[-2] + merged.pop()

    out: list[list[Word]] = []
    for u in merged:
        if fits(u):
            out.append(u)
            continue
        n = max(-(-len(u) // max_words), -(-chars(u) // max_chars))
        while True:
            base, extra = divmod(len(u), n)
            parts, k = [], 0
            for j in range(n):
                size = base + (1 if j < extra else 0)
                parts.append(u[k:k + size])
                k += size
            if all(fits(p) for p in parts) or n >= len(u):
                break
            n += 1
        out.extend(parts)
    return out


def _emphasis(tokens: list[str], keywords: set[str]) -> list[bool]:
    """Angka, satuan setelah angka (juta, ribu, ...), dan kata kunci disorot; selebihnya putih."""
    out: list[bool] = []
    for i, tok in enumerate(tokens):
        bare = "".join(c for c in tok.lower() if c.isalnum() or c == "%")
        is_num = any(c.isdigit() for c in tok)
        after_num = i > 0 and out[i - 1] and any(c.isdigit() for c in tokens[i - 1]) and bare in _UNITS
        out.append(is_num or after_num or bare in keywords)
    return out


def build_ass_phrases(
    phrases: list[list[Word]], style: Style, width: int = 1080, height: int = 1920,
    margin_v: int | None = None, margin_lr: int = 60, keywords: set[str] | frozenset[str] = frozenset(),
) -> str:
    """Satu Dialogue per frasa: muncul dengan animasi pop kecil; hanya angka dan kata kunci yang kuning."""
    primary = _bgr(style.primary)
    hl_tag = "{\\c&H" + _bgr(style.highlight) + "&}"
    reset_tag = "{\\c&H" + primary + "&}"
    margin_v = round(height * style.bottom_margin_pct) if margin_v is None else margin_v
    kw = {k.lower() for k in keywords}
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
        f"Style: Default,{style.font},{style.size},&H00{primary},&H00{primary},&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,{style.outline},3,2,{margin_lr},{margin_lr},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events: list[str] = []
    for n, phrase in enumerate(phrases):
        tokens = [_clean(w.text) for w in phrase]
        split = _split_index(tokens, _PHRASE_LINE_CHARS)
        lines = [tokens] if split is None else [tokens[:split], tokens[split:]]
        longest = max(len(" ".join(ln)) for ln in lines)
        size = style.size
        if longest > _PHRASE_LINE_CHARS:
            size = max(int(style.size * 0.62), int(style.size * _PHRASE_LINE_CHARS / longest))
        emph = _emphasis(tokens, kw)
        parts: list[str] = []
        for j, tok in enumerate(tokens):
            if j > 0:
                parts.append("\\N" if j == split else " ")
            parts.append(f"{hl_tag}{tok}{reset_tag}" if emph[j] else tok)
        start = phrase[0].start
        end = phrase[-1].end + _HOLD_S
        if n + 1 < len(phrases):
            end = min(end, phrases[n + 1][0].start)
        end = max(end, start + 0.1)
        pop = "{\\fad(60,0)\\fscx82\\fscy82\\t(0,130,\\fscx100\\fscy100)" + (f"\\fs{size}" if size != style.size else "") + "}"
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{pop}{''.join(parts)}"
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
