"""Unit tests for grouping, parsing and rendering."""

import json

import pytest
from PIL import Image

from roman_urdu_captions.core import (
    CaptionStyle,
    Word,
    group_words,
    parse_srt,
    parse_word_json,
    render_captions,
    write_filter_script,
)


def _words(*specs):
    return [Word(text, start, end) for text, start, end in specs]


def test_group_words_respects_max_per_line():
    words = _words(
        ("ek", 0.0, 0.3), ("do", 0.3, 0.6), ("teen", 0.6, 0.9),
        ("chaar", 0.9, 1.2), ("paanch", 1.2, 1.5),
    )
    lines = group_words(words, max_words_per_line=2)
    assert [[w.text for w in line] for line in lines] == [
        ["ek", "do"], ["teen", "chaar"], ["paanch"],
    ]


def test_group_words_breaks_on_sentence_and_pause():
    words = _words(
        ("Ruko!", 0.0, 0.4), ("sunno", 0.4, 0.8),
        ("phir", 2.5, 2.9), ("chalo", 2.9, 3.3),
    )
    lines = group_words(words, max_words_per_line=4)
    assert [[w.text for w in line] for line in lines] == [
        ["Ruko!"], ["sunno"], ["phir", "chalo"],
    ]


def test_parse_srt_divides_cue_time_between_words():
    words = parse_srt(
        "1\n00:00:01,000 --> 00:00:03,000\nRuko ruko doston\n\n"
        "2\n00:00:03,500 --> 00:00:04,500\n<i>sunno</i> zara\n"
    )
    assert [w.text for w in words] == ["Ruko", "ruko", "doston", "sunno", "zara"]
    assert words[0].start == pytest.approx(1.0)
    assert words[2].end == pytest.approx(3.0)
    assert words[3].start == pytest.approx(3.5)


def test_parse_word_json_accepts_list_and_words_object():
    payload = [{"word": "Ruko", "start": 0.1, "end": 0.5},
               {"text": "ruko", "start": 0.5, "end": 0.9}]
    from_list = parse_word_json(json.dumps(payload))
    from_object = parse_word_json(json.dumps({"words": payload}))
    assert from_list == from_object
    assert [w.text for w in from_list] == ["Ruko", "ruko"]


def test_parse_word_json_rejects_bad_entries():
    with pytest.raises(ValueError):
        parse_word_json('[{"word": "Ruko", "start": 0.5, "end": 0.5}]')
    with pytest.raises(ValueError):
        parse_word_json("[]")


def test_render_captions_writes_full_frame_pngs(tmp_path):
    words = _words(("Ruko", 0.0, 0.4), ("ruko", 0.4, 0.9), ("doston", 0.9, 1.4))
    style = CaptionStyle(width=720, height=1280, max_words_per_line=3)
    rendered = render_captions(words, tmp_path, style)

    assert len(rendered) == 3
    for item in rendered:
        assert item.path.is_file()
        with Image.open(item.path) as image:
            assert image.size == (720, 1280)
            assert image.mode == "RGBA"
            # The caption text must actually be drawn somewhere.
            assert image.getchannel("A").getextrema()[1] == 255
    # Each state holds until the next word starts.
    assert rendered[0].end == pytest.approx(0.4)
    assert rendered[-1].end == pytest.approx(1.4)
    manifest = json.loads((tmp_path / "captions.json").read_text(encoding="utf-8"))
    assert [entry["active_index"] for entry in manifest] == [0, 1, 2]


def test_write_filter_script_overlays_every_frame(tmp_path):
    words = _words(("ek", 0.0, 0.3), ("do", 0.3, 0.6))
    rendered = render_captions(words, tmp_path)
    script = write_filter_script(rendered, tmp_path / "filter.txt")
    text = script.read_text(encoding="utf-8")
    assert text.count("overlay=0:0") == 2
    assert "between(t,0.000,0.300)" in text
