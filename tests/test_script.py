from pathlib import Path

import pytest

from textcaption.script import WrongSelection, pick_pair, read_script, script_words

TEXT = "مرحبا meeting\nسطر ثاني"


def test_reads_utf8_with_and_without_bom(tmp_path):
    for i, encoding in enumerate(("utf-8", "utf-8-sig")):
        f = tmp_path / f"s{i}.txt"
        f.write_bytes(TEXT.encode(encoding))
        assert read_script(f) == TEXT


def test_reads_notepad_unicode_utf16(tmp_path):
    f = tmp_path / "s.txt"
    f.write_bytes(TEXT.encode("utf-16"))  # Notepad's "Unicode": UTF-16 with a BOM
    assert read_script(f) == TEXT


def test_reads_windows_arabic_ansi(tmp_path):
    f = tmp_path / "s.txt"
    f.write_bytes(TEXT.encode("cp1256"))  # Notepad's "ANSI" on an Arabic Windows
    assert read_script(f) == TEXT


def test_notes_in_square_brackets_are_removed():
    words = script_words("اليوم بتكلم عن الروبوتات [لقطة شاشة للروبوت] وكيف تشتغل")
    assert [w.text for w in words] == ["اليوم", "بتكلم", "عن", "الروبوتات", "وكيف", "تشتغل"]


def test_a_note_across_a_line_end_is_removed():
    assert [w.text for w in script_words("قبل [ملاحظة\nطويلة] بعد")] == ["قبل", "بعد"]


def test_round_brackets_stay():
    assert "(تقريبًا)" in [w.text for w in script_words("كانت (تقريبًا) سهلة")]


def test_blank_line_starts_a_new_paragraph():
    words = script_words("اول فقرة\nنفس الفقرة\n\n\nفقرة ثانية")
    assert [w.paragraph for w in words] == [0, 0, 0, 0, 1, 1]


def test_windows_line_ends_count_as_blank_lines():
    assert [w.paragraph for w in script_words("اول\r\n\r\nثاني")] == [0, 1]


def test_pick_pair_any_order_and_case(tmp_path):
    assert pick_pair([tmp_path / "s.TXT", tmp_path / "v.mp4"]) == (tmp_path / "v.mp4", tmp_path / "s.TXT")


def test_pick_pair_rejects_wrong_selections(tmp_path):
    for bad in (["a.mp4", "b.mp4"], ["a.mp4"], ["a.txt", "b.txt"], ["a.mp4", "b.txt", "c.txt"], ["a.docx", "b.mp4"]):
        with pytest.raises(WrongSelection):
            pick_pair([tmp_path / n for n in bad])


def test_pick_pair_works_out_full_paths_first(tmp_path, monkeypatch):
    # Explorer may pass short 8.3 names for long paths ("VIDEO~1.WEB"): resolve them first
    long_video, long_script = tmp_path / "فيديو طويل.webm", tmp_path / "سكربت.txt"
    short = {str(tmp_path / "VIDEO~1.WEB"): long_video, str(tmp_path / "SCRIPT~1.TXT"): long_script}
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: short.get(str(self), self))
    assert pick_pair([tmp_path / "VIDEO~1.WEB", tmp_path / "SCRIPT~1.TXT"]) == (long_video, long_script)
