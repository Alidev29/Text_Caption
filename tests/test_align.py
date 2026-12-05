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
