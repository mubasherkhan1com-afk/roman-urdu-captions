"""Command-line interface: ``roman-urdu-captions render|burn``."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .burn import burn_captions
from .core import CaptionStyle, load_words, render_captions, write_filter_script


def _add_style_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--width", type=int, default=720, help="frame width (default 720)")
    parser.add_argument("--height", type=int, default=1280, help="frame height (default 1280)")
    parser.add_argument("--font-size", type=int, default=54, help="caption font size in px")
    parser.add_argument("--font", default=None, help="path to a bold .ttf font")
    parser.add_argument("--base-color", default="#FFFFFF", help="inactive word colour")
    parser.add_argument("--active-color", default="#FFD400", help="highlighted word colour")
    parser.add_argument("--outline-color", default="#000000", help="text outline colour")
    parser.add_argument("--outline-width", type=int, default=3, help="outline thickness in px")
    parser.add_argument(
        "--position",
        choices=("top", "center", "bottom"),
        default="bottom",
        help="caption placement (default bottom)",
    )
    parser.add_argument("--margin", type=int, default=180, help="px from the chosen edge")
    parser.add_argument(
        "--max-words", type=int, default=4, help="maximum words per caption line"
    )
    parser.add_argument(
        "--uppercase", action="store_true", help="render captions in UPPERCASE"
    )


def _style_from(args: argparse.Namespace) -> CaptionStyle:
    return CaptionStyle(
        width=args.width,
        height=args.height,
        font_size=args.font_size,
        font_path=args.font,
        base_color=args.base_color,
        active_color=args.active_color,
        outline_color=args.outline_color,
        outline_width=args.outline_width,
        position=args.position,
        margin=args.margin,
        max_words_per_line=args.max_words,
        uppercase=args.uppercase,
    )


def _cmd_render(args: argparse.Namespace) -> int:
    words = load_words(args.input)
    rendered = render_captions(words, args.out, _style_from(args))
    script = write_filter_script(rendered, Path(args.out) / "filter.txt")
    print(f"Rendered {len(rendered)} caption frames to {args.out}")
    print(f"Manifest: {Path(args.out) / 'captions.json'}")
    print(f"FFmpeg filter script: {script}")
    return 0


def _cmd_burn(args: argparse.Namespace) -> int:
    words = load_words(args.input)
    style = _style_from(args)
    if args.keep_frames:
        rendered = render_captions(words, args.keep_frames, style)
        output = burn_captions(args.video, rendered, args.output, crf=args.crf)
    else:
        with tempfile.TemporaryDirectory(prefix="roman-urdu-captions-") as tmp:
            rendered = render_captions(words, tmp, style)
            output = burn_captions(args.video, rendered, args.output, crf=args.crf)
    print(f"Burned {len(words)} word captions into {output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="roman-urdu-captions",
        description=(
            "Word-by-word karaoke captions for Roman Urdu / Hindi / English "
            "short-form videos. Renders transparent PNG caption frames with "
            "Pillow and burns them in with FFmpeg — no libass, no API keys."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    render = sub.add_parser(
        "render", help="render caption PNGs + an FFmpeg filter script"
    )
    render.add_argument("input", help="word timings: .json or .srt file")
    render.add_argument("-o", "--out", default="captions", help="output directory")
    _add_style_options(render)
    render.set_defaults(func=_cmd_render)

    burn = sub.add_parser("burn", help="render captions and burn them into a video")
    burn.add_argument("video", help="input video (mp4/mov/...)")
    burn.add_argument("input", help="word timings: .json or .srt file")
    burn.add_argument("-o", "--output", required=True, help="output .mp4 path")
    burn.add_argument("--crf", type=int, default=18, help="x264 quality (lower = better)")
    burn.add_argument(
        "--keep-frames",
        default=None,
        metavar="DIR",
        help="also keep the rendered PNG frames in DIR",
    )
    _add_style_options(burn)
    burn.set_defaults(func=_cmd_burn)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
