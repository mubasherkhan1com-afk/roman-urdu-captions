# Examples

`sample_words.json` contains 18 Roman Urdu words with start/end timings
(seconds), the format produced by word-level speech-to-text tools such as
faster-whisper. `sample.srt` shows the same opening lines as plain SRT.

Render the caption frames:

```bash
python -m roman_urdu_captions render examples/sample_words.json -o /tmp/captions
ls /tmp/captions        # caption_0000.png ... caption_0017.png, captions.json, filter.txt
```

Burn them into a vertical video:

```bash
python -m roman_urdu_captions burn input.mp4 examples/sample_words.json -o output.mp4
```

Try a different look — big yellow-on-black style captions at the top:

```bash
python -m roman_urdu_captions burn input.mp4 examples/sample.srt -o output.mp4 \
    --position top --margin 120 --font-size 64 --active-color "#00E5FF" --uppercase
```
