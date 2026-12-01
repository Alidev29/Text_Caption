from textcaption.markdown import MAX_PARAGRAPH_CHARS, clock, paragraphs, render
from textcaption.words import Paragraph, Word


def test_paragraph_breaks_on_two_second_pause():
    ps = paragraphs([Word(0, 1, "اول"), Word(1.1, 2, "فقرة"), Word(4.5, 5, "ثانية")])
    assert ps == [Paragraph(0, "اول فقرة"), Paragraph(4.5, "ثانية")]


def test_long_paragraph_breaks_after_a_sentence_end():
    words = [Word(i * .5, i * .5 + .4, "word") for i in range(130)]
    words[125] = Word(62.5, 62.9, "end.")
    ps = paragraphs(words)
    assert len(ps) == 2 and ps[0].text.endswith("end.") and len(ps[0].text) > MAX_PARAGRAPH_CHARS


def test_long_paragraph_without_punctuation_stays_whole():
    words = [Word(i * .5, i * .5 + .4, "word") for i in range(200)]
    assert len(paragraphs(words)) == 1


def test_clock():
    assert clock(134.9) == "02:14"
    assert clock(3725) == "1:02:05"


def test_render():
    assert render("lecture", [Paragraph(0, "a"), Paragraph(134, "b")]) == \
        "# lecture\n\n[00:00] a\n\n[02:14] b\n\n"
    assert render("x", []) == "# x\n\n(no speech found)\n"
