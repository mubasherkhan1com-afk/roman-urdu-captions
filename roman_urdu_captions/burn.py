"""Burn rendered caption PNGs into a video with FFmpeg.

Overlays are applied in chunks of at most ``CHUNK_SIZE`` per FFmpeg pass.
A single filter chain chaining 100+ ``overlay`` filters can silently drop
the later events on some FFmpeg builds (the early captions render, the
rest of the video has none), so chunking is the safe default for a
one-minute short, which easily has 120+ word states.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

from .core import RenderedCaption

CHUNK_SIZE = 40

__all__ = ["CHUNK_SIZE", "burn_captions"]


def _overlay_filter(chunk: Sequence[RenderedCaption]) -> str:
    parts: list[str] = []
    current = "0:v"
    for i, item in enumerate(chunk, start=1):
        label = f"v{i}"
        parts.append(
            f"[{current}][{i}:v]overlay=0:0:"
            f"enable='between(t,{item.start:.3f},{item.end:.3f})'[{label}]"
        )
        current = label
    return ";".join(parts)


def _run_pass(
    source: Path,
    chunk: Sequence[RenderedCaption],
    destination: Path,
    crf: int,
    preset: str,
) -> None:
    command = ["ffmpeg", "-y", "-v", "error", "-i", str(source)]
    for item in chunk:
        command += ["-i", str(item.path)]
    command += [
        "-filter_complex",
        _overlay_filter(chunk),
        "-map",
        f"[v{len(chunk)}]",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            "ffmpeg failed while burning captions:\n" + result.stderr.strip()
        )


def burn_captions(
    video: str | Path,
    rendered: Sequence[RenderedCaption],
    output: str | Path,
    *,
    crf: int = 18,
    preset: str = "medium",
) -> Path:
    """Overlay ``rendered`` caption PNGs onto ``video``, writing ``output``.

    The input video's audio track (if any) is copied through untouched.
    Returns the output path.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH; install FFmpeg to burn captions")
    video = Path(video)
    output = Path(output)
    if not video.is_file():
        raise FileNotFoundError(f"input video not found: {video}")
    if not rendered:
        raise ValueError("no rendered captions to burn")
    output.parent.mkdir(parents=True, exist_ok=True)

    chunks = [
        rendered[i : i + CHUNK_SIZE] for i in range(0, len(rendered), CHUNK_SIZE)
    ]
    if len(chunks) == 1:
        _run_pass(video, chunks[0], output, crf, preset)
        return output

    with tempfile.TemporaryDirectory(prefix="roman-urdu-captions-") as tmp:
        current = video
        for i, chunk in enumerate(chunks):
            last = i == len(chunks) - 1
            destination = output if last else Path(tmp) / f"pass_{i}.mp4"
            _run_pass(current, chunk, destination, crf, preset)
            current = destination
    return output
