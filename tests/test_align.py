import pytest

from textcaption.align import ScriptMismatch, align, plain
from textcaption.script import script_words
from textcaption.words import Word


def _heard(text, step=0.4, start=0.0):
    return [Word(start + i * step, start + (i + 1) * step, t) for i, t in enumerate(text.split())]


def _script(text):
    return script_words(text)


def test_plain_form():
    assert plain("أَنَّ") == plain("ان") and plain("المدرسة،") == plain("المدرسه") and plain("علىٰ") == "علي"
    assert plain("The") == "the" and plain("لـكن") == "لكن"


def test_exact_script_takes_the_heard_times():
    out = align(_script("السلام عليكم اليوم نتكلم"), _heard("السلام عليكم اليوم نتكلم"))
    assert [(w.text, round(t.start, 2)) for w, t in out] == [("السلام", 0.0), ("عليكم", 0.4), ("اليوم", 0.8), ("نتكلم", 1.2)]


def test_caption_keeps_the_script_spelling():
    out = align(_script("إنسان آلي يمشي"), _heard("انسان اهلي يمشي"))
    assert [t.text for _, t in out] == ["إنسان", "آلي", "يمشي"]


def test_rephrased_words_share_the_time_between_matches():
    # script says "اريد ان اشرح", owner says "ابغى اشرح"
    out = align(_script("اليوم اريد ان اشرح الفكرة"), _heard("اليوم ابغى اشرح الفكرة"))
    times = [t.start for _, t in out]
    assert len(out) == 5 and times == sorted(times)
    assert out[1][1].start >= out[0][1].end and out[2][1].end <= out[3][1].start + 1e-9


def test_skipped_sentence_is_dropped():
    script = _script("السلام عليكم هذه جملة ما قلتها ابدا في التسجيل اليوم نتكلم عن الروبوتات")
    out = align(script, _heard("السلام عليكم اليوم نتكلم عن الروبوتات"))
    assert "قلتها" not in [w.text for w, _ in out]


def test_skipped_run_at_the_start_and_end_is_dropped():
    out = align(_script("مقدمة طويلة ما انقالت ابدا السلام عليكم اليوم نتكلم خاتمة ما انقالت ابدا"),
                _heard("السلام عليكم اليوم نتكلم", start=2.0))
    assert [w.text for w, _ in out] == ["السلام", "عليكم", "اليوم", "نتكلم"]


def test_close_match_counts():
    out = align(_script("اللي الموضوع"), _heard("الي موضوع"))
    assert [round(t.start, 1) for _, t in out] == [0.0, 0.4]


def test_too_few_matches_is_a_mismatch():
    heard = _heard("بداية " + " ".join(f"شي{i}" for i in range(35)) + " نهاية")
    script = _script("بداية " + " ".join(f"كلمة{i}" for i in range(40)) + " نهاية")
    with pytest.raises(ScriptMismatch):  # 2 of 42 matched: under 20%
        align(script, heard)


def test_times_never_go_backwards_with_matches_every_few_words():
    # one match every 4 words (about 23%): just above MIN_MATCHED
    words = " ".join(("نقطة" if i % 4 == 0 else f"كلام{i}") for i in range(60))
    heard = " ".join(("نقطة" if i % 4 == 0 else f"قول{i}") for i in range(55))
    out = align(_script(words), _heard(heard))
    starts = [t.start for _, t in out]
    assert starts == sorted(starts) and all(t.end >= t.start for _, t in out)


def test_wrong_script_is_rejected():
    with pytest.raises(ScriptMismatch):
        align(_script("نص مختلف تماما عن هذا المقطع وما فيه شي مشترك"), _heard("السلام عليكم اليوم نتكلم عن الروبوتات"))


def test_english_script():
    out = align(_script("And so, my fellow Americans: ask not"), _heard("and so my fellow americans ask not"))
    assert [t.text for _, t in out][:2] == ["And", "so,"]


def test_empty_script_is_a_mismatch():
    with pytest.raises(ScriptMismatch):
        align([], _heard("السلام عليكم"))


def test_an_hour_long_unrelated_script_is_rejected_quickly():
    import time
    script = _script(" ".join(f"نص{i}" for i in range(6000)))
    heard = _heard(" ".join(f"كلام{i}" for i in range(6000)))
    t0 = time.perf_counter()
    with pytest.raises(ScriptMismatch):
        align(script, heard)
    assert time.perf_counter() - t0 < 10


def _at(text, start, step=0.4):
    return _heard(text, step=step, start=start)


def test_rephrased_words_are_not_shown_during_a_silence():
    # 8 s pause before the rephrased part: its words go where the speech is, not into the pause
    heard = _at("اليوم نتكلم", 0.0) + _at("ابغى اشرح لكم الفكرة", 10.0)
    out = align(_script("اليوم نتكلم اريد ان اوضح لكم الفكرة"), heard)
    rephrased = [t for w, t in out if w.text in ("اريد", "ان", "اوضح")]
    assert rephrased and min(t.start for t in rephrased) >= 10.0


def test_skipped_sentence_is_dropped_even_if_a_word_is_heard_there():
    skipped = " ".join(f"جملة{i}" for i in range(12))
    out = align(_script(f"السلام عليكم يا جماعة {skipped} اليوم نتكلم عن الروبوتات"),
                _heard("السلام عليكم يا جماعة طيب اليوم نتكلم عن الروبوتات"))
    assert not any(w.text.startswith("جملة") for w, _ in out)


def test_skipped_intro_is_dropped_even_after_a_greeting():
    intro = " ".join(f"مقدمة{i}" for i in range(12))
    out = align(_script(f"{intro} السلام عليكم اليوم نتكلم عن الروبوتات"),
                _heard("هلا والله السلام عليكم اليوم نتكلم عن الروبوتات"))
    assert not any(w.text.startswith("مقدمة") for w, _ in out)


def test_no_zero_length_caption_for_an_unheard_last_line():
    out = align(_script("اليوم نتكلم عن الروبوتات\n\nشكرا لكم"), _heard("اليوم نتكلم عن الروبوتات"))
    assert all(t.end > t.start for _, t in out)


def test_a_repeated_phrase_does_not_pull_the_alignment_to_the_wrong_place():
    # the closing phrase is also said at the very start; the longest-block-first match used to
    # anchor there and lose every word before it
    body = [f"كلمة{i}" for i in range(30)]
    script = _script(" ".join(body) + " لا تنسى الاشتراك في القناة")
    heard = _heard("لا تنسى الاشتراك في القناة " + " ".join(body) + " لا تنسى الاشتراك في القناة")
    out = align(script, heard)
    first = next(t for w, t in out if w.text == "كلمة0")
    assert first.start == pytest.approx(5 * 0.4)  # the body starts after the opening phrase


def test_match_share_counts_words_longer_than_two_letters():
    from textcaption.align import align_report
    report = align_report(_script("في من الروبوتات تشتغل بسرعة"), _heard("في من الروبوتات تمشي بسرعه"))
    assert report.matched_share == pytest.approx(2 / 3)  # الروبوتات, بسرعة of 3 long words


def test_persian_letter_forms_count_as_arabic():
    assert plain("ی") == plain("ي") and plain("کتاب") == plain("كتاب")
