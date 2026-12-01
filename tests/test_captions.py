from textcaption.captions import MAX_CHARS, MAX_SECONDS, split_lines
from textcaption.words import Line, Word


def w(s, e, t):
    return Word(s, e, t)


def test_breaks_at_long_pause():
    lines = split_lines([w(0, .4, "hello"), w(.5, .9, "there"), w(2.0, 2.4, "again")])
    assert [l.text for l in lines] == ["hello there", "again"]


def test_never_longer_than_max_chars_and_never_splits_a_word():
    ws = [w(i * .3, i * .3 + .25, "كلمة") for i in range(30)]
    lines = split_lines(ws)
    assert all(len(l.text) <= MAX_CHARS for l in lines)
    assert " ".join(l.text for l in lines) == " ".join(x.text for x in ws)


def test_never_longer_than_max_seconds():
    ws = [w(i * 1.0, i * 1.0 + .9, "a") for i in range(20)]
    assert all(l.end - l.start <= MAX_SECONDS for l in split_lines(ws))


def test_breaks_after_arabic_punctuation_once_half_full():
    ws = [w(0, .3, "السلام"), w(.3, .6, "عليكم"), w(.6, .9, "ورحمة"), w(.9, 1.2, "الله،"),
          w(1.2, 1.5, "today"), w(1.5, 1.8, "we")]
    assert split_lines(ws)[0].text == "السلام عليكم ورحمة الله،"


def test_overlong_single_word_is_its_own_line():
    assert split_lines([w(0, 1, "x" * 50)])[0].text == "x" * 50


def test_no_words_no_lines():
    assert split_lines([]) == []


def test_line_times_come_from_first_and_last_word():
    assert split_lines([w(0.2, .5, "a"), w(.6, 1.1, "b")]) == [Line(0.2, 1.1, "a b")]


def test_lines_never_overlap():
    ws = [w(0, .5, "x" * 30), w(.4, .9, "y" * 30)]  # second would overflow MAX_CHARS
    first, second = split_lines(ws)
    assert first.end <= second.start == .4
