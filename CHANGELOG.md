# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2027-01-01

### Added

- `render` command: word-timing JSON or SRT in, transparent PNG caption
  frames plus a `captions.json` manifest and an FFmpeg filter script out.
- `burn` command: renders captions and overlays them onto a video with
  FFmpeg, applying overlays in chunks of 40 so long videos do not lose
  late caption events on builds with fragile filter chains.
- Line grouping that breaks on sentence punctuation and long pauses.
- Style options: resolution (720x1280 default), font size/path, base and
  active colours, outline, top/center/bottom position, words per line,
  uppercase.
- Examples (`examples/sample_words.json`, `examples/sample.srt`) and a
  unit-test suite covering grouping, SRT/JSON parsing and PNG rendering.
