import json
from pathlib import Path

from textcaption import whisperjson
from textcaption.whisperjson import parse

DATA = Path(__file__).parent / "data"


def test_parse_mixed_words_and_language():
    t = whisperjson.parse((DATA / "whisper_mixed.json").read_bytes())
    assert t.language == "ar"
    assert [w.text for w in t.words][:5] == ["مرحبا", "يا", "جماعة،", "today", "we"]
    assert "project؟" in [w.text for w in t.words]
    assert all(w.text != "[BLANK_AUDIO]" for w in t.words)
    assert t.words[0].start == 0.0 and t.words[0].end == 0.42


def test_glued_punctuation_extends_the_word_end():
    t = whisperjson.parse((DATA / "whisper_mixed.json").read_bytes())
    word = next(w for w in t.words if w.text == "جماعة،")
    assert word.start == 0.6 and word.end == 1.01


def test_parse_survives_broken_utf8_byte():
    t = whisperjson.parse((DATA / "whisper_mixed.json").read_bytes())
    assert t.words[-1].text.endswith("�")


def test_parse_empty_transcription():
    t = whisperjson.parse((DATA / "whisper_empty.json").read_bytes())
    assert t.words == [] and t.language == "en"


def test_bracketed_tags_are_dropped():
    data = ('{"transcription": [{"offsets": {"from": 0, "to": 900}, "text": " [Music]"},'
            '{"offsets": {"from": 900, "to": 1000}, "text": " (music)"},'
            '{"offsets": {"from": 1000, "to": 1100}, "text": "[_TT_50]"},'
            '{"offsets": {"from": 1100, "to": 1200}, "text": " ok"}]}').encode()
    t = whisperjson.parse(data)
    assert [w.text for w in t.words] == ["ok"] and t.language == ""


def test_raw_control_character_in_a_word_is_accepted():
    data = b'{"transcription": [{"offsets": {"from": 0, "to": 10}, "text": " a\tb"}]}'
    assert whisperjson.parse(data).words[0].text == "a\tb"


def _doc(*texts: str) -> bytes:
    """whisper-cli JSON with one 0.5 s segment per text."""
    segs = [{"text": t, "offsets": {"from": i * 500, "to": i * 500 + 500}} for i, t in enumerate(texts)]
    return json.dumps({"result": {"language": "ar"}, "transcription": segs}, ensure_ascii=False).encode()


def test_tag_split_over_several_word_segments_is_dropped():
    t = parse(_doc(" مرحبا", " [Music", " playing]", " meeting"))
    assert [w.text for w in t.words] == ["مرحبا", "meeting"]


def test_round_bracket_tag_over_segments_is_dropped():
    t = parse(_doc(" (audience", " applause)", " شكرا"))
    assert [w.text for w in t.words] == ["شكرا"]


def test_music_notes_are_dropped():
    t = parse(_doc(" ♪", " ♪♪", " ♫ ", " يلا"))
    assert [w.text for w in t.words] == ["يلا"]


def test_unclosed_bracket_drops_at_most_5_segments():
    # a stray "[" in speech must not swallow the rest of a lecture
    words = [w.text for w in parse(_doc(" [oops", *[f" w{i}" for i in range(8)])).words]
    assert words == ["w4", "w5", "w6", "w7"]


def test_tag_closing_with_punctuation_ends_the_tag():
    t = parse(_doc(" [Music", " playing].", " يلا", " نبدأ"))
    assert [w.text for w in t.words] == ["يلا", "نبدأ"]
    t = parse(_doc(" (laughs", " loudly)،", " طيب"))
    assert [w.text for w in t.words] == ["طيب"]


def test_one_segment_tag_with_punctuation_does_not_swallow_the_next_words():
    t = parse(_doc(" [Music].", " يلا", " نبدأ"))
    assert [w.text for w in t.words] == ["يلا", "نبدأ"]


def test_parse_segments_reads_the_same_shape_as_the_json():
    data = (DATA / "whisper_mixed.json").read_bytes()
    doc = json.loads(data.decode("utf-8", errors="replace"), strict=False)
    assert whisperjson.parse_segments(doc["transcription"]).words == parse(data).words
