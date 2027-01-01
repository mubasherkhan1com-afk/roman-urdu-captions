"""Core caption model, input parsing and PNG rendering.

The renderer deliberately draws every caption *state* (one highlighted word)
to a full-frame transparent PNG with Pillow instead of asking FFmpeg/libass
to shape and render the text.  That keeps the output identical on machines
where libass renders nothing, where the available fonts cannot shape Urdu
script, or where ASS override tags are mangled by an intermediate tool.
FFmpeg is then only asked to composite pictures, which it does reliably.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

__all__ = [
    "CaptionStyle",
    "RenderedCaption",
    "Word",
    "group_words",
    "load_words",
    "parse_srt",
    "parse_word_json",
    "render_captions",
    "write_filter_script",
]

# Fonts tried, in order, when the user does not pass --font.  DejaVu Sans Bold
# ships with most Linux distributions and covers Latin + common punctuation;
# Arial/Helvetica cover macOS and Windows installs.
_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "DejaVuSans-Bold.ttf",
)

_SRT_TIME = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)
_TAG = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Word:
    """One spoken word with its start/end time in seconds."""

    text: str
    start: float
    end: float

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("word text must not be empty")
        if self.start < 0:
            raise ValueError(f"word {self.text!r} starts before 0")
        if self.end <= self.start:
            raise ValueError(
                f"word {self.text!r} must end after it starts "
                f"({self.start} -> {self.end})"
            )


@dataclass(frozen=True)
class CaptionStyle:
    """Visual style for the rendered caption frames."""

    width: int = 720
    height: int = 1280
    font_size: int = 54
    font_path: str | None = None
    base_color: str = "#FFFFFF"
    active_color: str = "#FFD400"
    outline_color: str = "#000000"
    outline_width: int = 3
    position: str = "bottom"  # top | center | bottom
    margin: int = 180  # px from the chosen edge (ignored for center)
    max_words_per_line: int = 4
    line_spacing: float = 1.15
    uppercase: bool = False

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("width and height must be positive")
        if self.position not in {"top", "center", "bottom"}:
            raise ValueError("position must be top, center or bottom")
        if self.max_words_per_line < 1:
            raise ValueError("max_words_per_line must be at least 1")
        for name in ("base_color", "active_color", "outline_color"):
            _parse_color(getattr(self, name))  # raises on a bad colour


@dataclass(frozen=True)
class RenderedCaption:
    """One rendered PNG plus the time window it should be visible for."""

    path: Path
    start: float
    end: float
    line: tuple[str, ...] = field(default_factory=tuple)
    active_index: int = 0


def _parse_color(value: str) -> tuple[int, int, int, int]:
    """Parse ``#RGB``, ``#RRGGBB`` or ``#RRGGBBAA`` into an RGBA tuple."""
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) == 6:
        text += "FF"
    if len(text) != 8:
        raise ValueError(f"invalid colour {value!r}; use #RRGGBB")
    try:
        return tuple(int(text[i : i + 2], 16) for i in range(0, 8, 2))  # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError(f"invalid colour {value!r}; use #RRGGBB") from exc


def parse_word_json(text: str) -> list[Word]:
    """Parse word timings from JSON.

    Accepts either a bare list ``[{"word": ..., "start": ..., "end": ...}]``
    (``text`` is also accepted instead of ``word``) or an object with a
    ``words`` key, which is the shape most speech-to-text tools export.
    """
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("words")
    if not isinstance(data, list) or not data:
        raise ValueError("expected a non-empty JSON list of word timings")
    words: list[Word] = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"entry {i} is not an object: {item!r}")
        label = item.get("word", item.get("text"))
        if label is None or "start" not in item or "end" not in item:
            raise ValueError(f"entry {i} needs word/text, start and end: {item!r}")
        words.append(Word(str(label), float(item["start"]), float(item["end"])))
    return _sorted(words)


def _srt_seconds(hours: str, minutes: str, seconds: str, millis: str) -> float:
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000


def parse_srt(text: str) -> list[Word]:
    """Parse an SRT subtitle file into word timings.

    SRT only carries cue-level timing, so each cue's duration is divided
    evenly between its words.  That is an approximation, but it is enough
    for the highlight to track the voice on short, punchy lines.
    """
    words: list[Word] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        match = _SRT_TIME.search(block)
        if not match:
            continue
        start = _srt_seconds(*match.groups()[:4])
        end = _srt_seconds(*match.groups()[4:])
        cue_text = _TAG.sub("", block[match.end() :]).replace("\n", " ").strip()
        tokens = cue_text.split()
        if not tokens or end <= start:
            continue
        step = (end - start) / len(tokens)
        for i, token in enumerate(tokens):
            words.append(Word(token, start + i * step, start + (i + 1) * step))
    if not words:
        raise ValueError("no subtitle cues found in SRT input")
    return _sorted(words)


def _sorted(words: Iterable[Word]) -> list[Word]:
    return sorted(words, key=lambda w: (w.start, w.end))


def load_words(path: str | Path) -> list[Word]:
    """Load word timings from a ``.json`` or ``.srt`` file."""
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    suffix = path.suffix.lower()
    if suffix == ".json":
        return parse_word_json(text)
    if suffix == ".srt":
        return parse_srt(text)
    # Unknown extension: sniff the content rather than failing outright.
    return parse_word_json(text) if text.lstrip().startswith(("[", "{")) else parse_srt(text)


def group_words(words: Sequence[Word], max_words_per_line: int) -> list[list[Word]]:
    """Group consecutive words into caption lines.

    A new line also starts after sentence-ending punctuation and after a
    pause longer than 0.8s, so a line never straddles two sentences or a
    long silence even when it has room for more words.
    """
    if max_words_per_line < 1:
        raise ValueError("max_words_per_line must be at least 1")
    lines: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current:
            previous = current[-1]
            long_pause = word.start - previous.end > 0.8
            sentence_end = previous.text.rstrip("\"'”’").endswith((".", "!", "?", "۔"))
            if len(current) >= max_words_per_line or long_pause or sentence_end:
                lines.append(current)
                current = []
        current.append(word)
    if current:
        lines.append(current)
    return lines


def _load_font(style: CaptionStyle) -> ImageFont.FreeTypeFont:
    candidates = (style.font_path,) if style.font_path else _FONT_CANDIDATES
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ImageFont.truetype(candidate, style.font_size)
        except OSError:
            continue
    raise FileNotFoundError(
        "no usable bold font found; pass --font /path/to/YourFont-Bold.ttf"
    )


def _display(word: Word, style: CaptionStyle) -> str:
    return word.text.upper() if style.uppercase else word.text


def _fit_font(
    draw: ImageDraw.ImageDraw, line: Sequence[Word], style: CaptionStyle
) -> ImageFont.FreeTypeFont:
    """Shrink the font until the whole line fits inside the frame width."""
    size = style.font_size
    max_width = style.width - 48  # keep a small safe margin on both sides
    while size > 18:
        font = _load_font(_with_size(style, size))
        text = " ".join(_display(w, style) for w in line)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 4
    return _load_font(_with_size(style, size))


def _with_size(style: CaptionStyle, size: int) -> CaptionStyle:
    return CaptionStyle(**{**asdict(style), "font_size": size})


def _render_state(
    line: Sequence[Word], active: int, style: CaptionStyle
) -> Image.Image:
    """Draw one caption state: the line, with word ``active`` highlighted."""
    image = Image.new("RGBA", (style.width, style.height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = _fit_font(draw, line, style)
    labels = [_display(w, style) for w in line]
    space = draw.textlength(" ", font=font)
    widths = [draw.textlength(label, font=font) for label in labels]
    total = sum(widths) + space * (len(labels) - 1)
    ascent, descent = font.getmetrics()
    text_height = ascent + descent

    if style.position == "top":
        y = style.margin
    elif style.position == "center":
        y = (style.height - text_height) // 2
    else:
        y = style.height - style.margin - text_height

    x = (style.width - total) / 2
    for i, (label, width) in enumerate(zip(labels, widths)):
        colour = style.active_color if i == active else style.base_color
        draw.text(
            (x, y),
            label,
            font=font,
            fill=_parse_color(colour),
            stroke_width=style.outline_width,
            stroke_fill=_parse_color(style.outline_color),
        )
        x += width + space
    return image


def render_captions(
    words: Sequence[Word], out_dir: str | Path, style: CaptionStyle | None = None
) -> list[RenderedCaption]:
    """Render one transparent PNG per word state into ``out_dir``.

    Each PNG shows its whole line with the current word highlighted and is
    visible from that word's start until the next word starts (or the line
    ends), so the highlight never flickers off between words.
    """
    style = style or CaptionStyle()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rendered: list[RenderedCaption] = []
    index = 0
    for line in group_words(words, style.max_words_per_line):
        for i, word in enumerate(line):
            # Hold the state until the next word begins; the last word of a
            # line holds until its own end time.
            end = line[i + 1].start if i + 1 < len(line) else word.end
            if end <= word.start:
                end = word.end
            path = out / f"caption_{index:04d}.png"
            _render_state(line, i, style).save(path)
            rendered.append(
                RenderedCaption(
                    path=path,
                    start=word.start,
                    end=end,
                    line=tuple(w.text for w in line),
                    active_index=i,
                )
            )
            index += 1
    if not rendered:
        raise ValueError("nothing to render: no words supplied")
    _write_manifest(rendered, out / "captions.json")
    return rendered


def _write_manifest(rendered: Sequence[RenderedCaption], path: Path) -> None:
    payload = [
        {
            "file": item.path.name,
            "start": round(item.start, 3),
            "end": round(item.end, 3),
            "line": list(item.line),
            "active_index": item.active_index,
        }
        for item in rendered
    ]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_filter_script(
    rendered: Sequence[RenderedCaption], path: str | Path
) -> Path:
    """Write an FFmpeg ``-filter_complex_script`` overlaying every PNG.

    Inputs are expected in order: ``[0:v]`` is the video and ``[1:v]``,
    ``[2:v]`` ... are the caption PNGs in manifest order.  For long videos
    prefer the built-in ``burn`` command, which applies the overlays in
    chunks (a single chain of 100+ overlays can silently drop late events
    on some FFmpeg builds).
    """
    if not rendered:
        raise ValueError("no rendered captions to write a filter for")
    parts: list[str] = []
    current = "0:v"
    for i, item in enumerate(rendered, start=1):
        label = f"v{i}"
        parts.append(
            f"[{current}][{i}:v]overlay=0:0:"
            f"enable='between(t,{item.start:.3f},{item.end:.3f})'[{label}]"
        )
        current = label
    path = Path(path)
    path.write_text(";\n".join(parts) + "\n", encoding="utf-8")
    return path
