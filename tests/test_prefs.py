from textcaption.prefs import DEFAULTS_TEXT, Prefs, ensure_file, load


def test_defaults_when_there_is_no_file(tmp_path):
    assert load(tmp_path) == Prefs(line_length=42, fast=False)


def test_ensure_file_writes_the_defaults_once(tmp_path):
    path = ensure_file(tmp_path)
    assert path == tmp_path / "settings.txt" and path.read_text("utf-8") == DEFAULTS_TEXT
    path.write_text("line_length = 30\n", encoding="utf-8")
    ensure_file(tmp_path)  # never overwrites the owner's settings
    assert path.read_text("utf-8") == "line_length = 30\n"
    assert load(tmp_path) == Prefs(line_length=30, fast=False)


def test_the_default_file_loads_as_the_defaults(tmp_path):
    ensure_file(tmp_path)
    assert load(tmp_path) == Prefs()


def test_yes_no_in_arabic_and_english(tmp_path):
    for value, fast in (("نعم", True), ("yes", True), ("1", True), ("لا", False), ("False", False)):
        (tmp_path / "settings.txt").write_text(f"fast = {value}\n", encoding="utf-8")
        assert load(tmp_path).fast is fast


def test_wrong_values_fall_back_to_the_defaults(tmp_path, caplog):
    (tmp_path / "settings.txt").write_text("line_length = كثير\nfast = ربما\nunknown = 1\n", encoding="utf-8")
    assert load(tmp_path) == Prefs()
    assert "line_length" in caplog.text and "fast" in caplog.text


def test_line_length_is_kept_between_20_and_80(tmp_path):
    (tmp_path / "settings.txt").write_text("line_length = 5\n", encoding="utf-8")
    assert load(tmp_path).line_length == 20
    (tmp_path / "settings.txt").write_text("line_length = 500\n", encoding="utf-8")
    assert load(tmp_path).line_length == 80


def test_notepad_bom_and_comments_are_fine(tmp_path):
    (tmp_path / "settings.txt").write_bytes("\ufeff# تعليق\nline_length=30 # للجوال\n".encode("utf-8"))
    assert load(tmp_path).line_length == 30


def test_settings_saved_by_notepad_as_unicode_or_ansi(tmp_path):
    for encoding in ("utf-16", "cp1256"):
        (tmp_path / "settings.txt").write_bytes("# تعليق\nline_length = 30\nfast = نعم\n".encode(encoding))
        assert load(tmp_path) == Prefs(line_length=30, fast=True)


def test_keys_ignore_letter_case_and_clamping_is_logged(tmp_path, caplog):
    (tmp_path / "settings.txt").write_text("Line_Length = 5\nFAST = نعم\n", encoding="utf-8")
    assert load(tmp_path) == Prefs(line_length=20, fast=True)
    assert "line_length" in caplog.text and "20" in caplog.text
