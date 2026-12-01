from pathlib import Path

from textcaption import whisperjson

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
