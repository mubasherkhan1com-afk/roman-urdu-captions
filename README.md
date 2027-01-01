# roman-urdu-captions

![roman-urdu-captions — word-by-word karaoke captions for shorts](docs/social-preview.png)

**Roman Urdu, Hindi aur English short videos ke liye word-by-word karaoke captions — ek command mein.**

Word-by-word karaoke-style captions for short-form video creators
(YouTube Shorts, TikTok, Instagram Reels). Give it word timings from any
speech-to-text tool — or a plain SRT file — and it renders each caption
state as a transparent PNG with [Pillow](https://python-pillow.org/), then
burns the captions into your video with FFmpeg. The word being spoken is
highlighted; the rest of the line stays visible, exactly like the caption
style used by viral Urdu/Hindi tech and story channels.

No API keys. No cloud. Pure Python + Pillow, FFmpeg only for the burn step.

## Why this exists

The usual route — ASS subtitles rendered by FFmpeg's libass — breaks in
ways that are painful to debug:

- On some FFmpeg builds the `ass`/`subtitles` filters parse the file,
  select a font, and then render **zero glyphs**: the command exits 0 and
  the video simply has no captions.
- ASS override tags (`{\c&H...&}` karaoke colours) are easily mangled by
  intermediate tools, and libass karaoke colour semantics are inverted on
  some builds.
- Urdu-script shaping in libass is unreliable, which is why most creators
  caption in Roman Urdu — but then they still need the word-by-word
  highlight.

This tool sidesteps all of it: every caption state is drawn to a
full-frame transparent PNG by Pillow (text rendering you can inspect),
and FFmpeg only composites pictures with `overlay=...:enable='between(...)'`.
What you see in the PNGs is exactly what lands in the video.

It also applies overlays **in chunks of 40 per FFmpeg pass**. A single
filter chain with 100+ overlays — a normal one-minute short — can
silently drop the later caption events on some builds, leaving the back
half of the video captionless while the front half looks fine.

## Features

- **Word-by-word highlight** — active word in a highlight colour
  (yellow by default), rest of the line in white, bold font, black outline.
- **Two input formats** — word-timing JSON
  (`[{"word": "Ruko", "start": 0.2, "end": 0.52}, ...]`, also accepts a
  `{"words": [...]}` object) or a plain **SRT** file (cue time is divided
  evenly between its words).
- **Smart line grouping** — max words per line (configurable), with breaks
  at sentence punctuation and long pauses.
- **Style options** — resolution (720x1280 default, any size works),
  font size and font file, base/active/outline colours, outline width,
  top/center/bottom position, margin, uppercase.
- **Auto-fit** — long lines shrink the font instead of running off-screen.
- **Inspectable output** — `render` writes the PNG frames, a
  `captions.json` manifest and an FFmpeg filter script you can reuse.
- **Audio untouched** — the burn step copies your audio track as-is.

## Install

Requires Python 3.10+, Pillow, and FFmpeg (only for `burn`).

```bash
git clone https://github.com/mubasherkhan1com-afk/roman-urdu-captions.git
cd roman-urdu-captions
pip install .
```

Or run it straight from the clone without installing:

```bash
pip install Pillow
python -m roman_urdu_captions --help
```

## Usage

### Burn captions into a video

```bash
roman-urdu-captions burn input.mp4 words.json -o output.mp4
```

### Render caption frames only

```bash
roman-urdu-captions render words.json -o captions/
# captions/caption_0000.png ... one PNG per word state
# captions/captions.json       manifest with timings
# captions/filter.txt          FFmpeg -filter_complex_script
```

### Style it

```bash
roman-urdu-captions burn input.mp4 words.srt -o output.mp4 \
    --position top --margin 120 \
    --font-size 64 --font /path/to/Anton-Regular.ttf \
    --base-color "#FFFFFF" --active-color "#00E5FF" \
    --max-words 3 --uppercase
```

| Option | Default | Meaning |
|---|---|---|
| `--width` / `--height` | `720` / `1280` | Frame size (match your video) |
| `--font-size` | `54` | Caption size in px (auto-shrinks to fit) |
| `--font` | system bold | Path to a bold `.ttf` |
| `--base-color` | `#FFFFFF` | Inactive word colour |
| `--active-color` | `#FFD400` | Highlighted word colour |
| `--outline-color` / `--outline-width` | `#000000` / `3` | Text outline |
| `--position` | `bottom` | `top`, `center` or `bottom` |
| `--margin` | `180` | Px from the chosen edge |
| `--max-words` | `4` | Maximum words per line |
| `--uppercase` | off | Render in UPPERCASE |
| `--crf` (burn) | `18` | x264 quality, lower is better |
| `--keep-frames DIR` (burn) | — | Also keep the PNG frames |

## Input format

Word timings in seconds, as exported by faster-whisper, WhisperX,
ElevenLabs Scribe and similar tools:

```json
[
  {"word": "Ruko",  "start": 0.20, "end": 0.52},
  {"word": "ruko!", "start": 0.56, "end": 0.98},
  {"word": "Ye",    "start": 1.02, "end": 1.34},
  {"word": "video", "start": 1.38, "end": 1.80}
]
```

See [`examples/sample_words.json`](examples/sample_words.json) and
[`examples/sample.srt`](examples/sample.srt) for runnable examples.

## How it works

1. Words are grouped into lines (max N words, sentence/pause breaks).
2. For every word, one full-frame transparent PNG is drawn: the whole
   line, with that word highlighted.
3. Each PNG is overlaid for its word's time window
   (`enable='between(t,start,end)'`), holding until the next word starts
   so the highlight never flickers off.
4. Overlays are applied in chunks of 40 per FFmpeg pass to avoid the
   long-filter-chain caption drop described above.

## Roadmap

- [ ] Two-line caption blocks (current line + next line preview)
- [ ] Highlight styles: background box behind the active word, scale pop
- [ ] Built-in transcription helper (faster-whisper) so SRT/JSON is optional
- [ ] ASS export for editors who prefer subtitle tracks
- [ ] Preset styles (`--preset motion60`, `--preset news`, ...)

## Contributing

Issues and pull requests are welcome — especially from creators captioning
in Roman Urdu, Hindi, Punjabi or other languages where subtitle tooling is
thin. Run the tests before submitting:

```bash
pip install -e ".[dev]"
pytest
```

## License

[MIT](LICENSE) © 2027 Mubasher Khan
