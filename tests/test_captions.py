from textcaption.captions import MAX_CHARS, MAX_SECONDS, is_connector, script_lines, split_lines
from textcaption.script import ScriptWord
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


def _words(text, step=0.3):
    """One Word per space-separated token, back to back, step seconds each."""
    return [Word(i * step, (i + 1) * step, t) for i, t in enumerate(text.split())]


def test_line_never_ends_with_a_connector():
    lines = split_lines(_words("تكون هذه المهام بسيطة مثل تحريك الاشياء او معقدة مثل اجراء العمليات الجراحية او استكشاف الفضاء"))
    assert lines[0].text == "تكون هذه المهام بسيطة مثل تحريك الاشياء"
    assert lines[1].text.startswith("او معقدة")
    assert all(not is_connector(l.text.split()[-1]) for l in lines[:-1])


def test_two_connectors_move_together():
    lines = split_lines(_words("انسان اهلي يمشي ويتكلم مثل البشر لكن في الواقع مفهوم الروبوتات اكبر بكثير من كذا"))
    assert lines[0].text == "انسان اهلي يمشي ويتكلم مثل البشر"
    assert lines[1].text.startswith("لكن في الواقع")


def test_moved_words_count_toward_the_next_line():
    lines = split_lines(_words("انسان اهلي يمشي ويتكلم مثل البشر لكن في الواقع مفهوم الروبوتات اكبر بكثير من كذا الروبوتات هو"))
    assert all(len(l.text) <= MAX_CHARS for l in lines)


def test_hamza_and_punctuation_forms_are_connectors():
    assert is_connector("أو") and is_connector("إلى") and is_connector("لأن،") and is_connector("في")
    assert not is_connector("وممكن") and not is_connector("مثلا") and not is_connector("فيه")
    assert not is_connector("اليوم") and not is_connector("in")


def test_english_connectors_any_case():
    assert is_connector("and") and is_connector("The") and is_connector("OF,") and is_connector("because")
    for word in ("in", "on", "so", "this", "that", "android", "theory"):
        assert not is_connector(word)


def test_english_line_never_ends_with_a_connector():
    lines = split_lines(_words("today we are going to talk about one of the most exciting fields in technology and robotics"))
    assert all(not is_connector(l.text.split()[-1]) for l in lines[:-1])
    assert all(len(l.text) <= MAX_CHARS for l in lines)


def test_line_of_only_connectors_is_not_emptied():
    words = [Word(0.0, 0.2, "و"), Word(0.2, 0.4, "في"), Word(2.0, 2.3, "البيت")]  # 1.6 s silence after "في"
    assert [l.text for l in split_lines(words)] == ["و في", "البيت"]


def test_last_line_may_end_with_a_connector():
    assert split_lines(_words("نروح او"))[-1].text == "نروح او"


def test_english_words_and_mid_line_و_are_untouched():
    lines = split_lines(_words("مثل mechanical engineering و electrical engineering و computer science"))
    assert [l.text for l in lines] == ["مثل mechanical engineering و electrical", "engineering و computer science"]


def test_timing_follows_the_moved_word():
    lines = split_lines(_words("تكون هذه المهام بسيطة مثل تحريك الاشياء او معقدة"))
    assert lines[1].start == lines[0].end  # "او" now starts line 2 at its own time


def test_connector_before_a_long_silence_stays_on_its_line():
    # moving it would show the next line during the silence (and over 6 s)
    words = [w(0.0, 0.3, "انا"), w(0.3, 0.6, "رايح"), w(0.6, 0.9, "الى"), w(9.0, 9.5, "البيت")]
    lines = split_lines(words)
    assert [l.text for l in lines] == ["انا رايح الى", "البيت"]
    assert all(l.end - l.start <= MAX_SECONDS for l in lines)


def test_connector_before_a_short_hesitation_pause_stays_too():
    words = _words("انا ما كنت متأكد يعني") + [w(3.0, 3.3, "بس"), w(3.3, 3.6, "قلت"), w(3.6, 3.9, "اجرب")]
    assert split_lines(words)[1].start == 3.0  # the next line starts when the speech does


def test_word_ending_a_sentence_is_not_a_connector():
    assert not is_connector("من؟") and not is_connector("هذا.") and not is_connector("who?")
    assert is_connector("لكن،") and is_connector("OF,")
    lines = split_lines(_words("والله ما كنت اعرف عن هذا. بعدين عرفت كل شي من صاحبي"))
    assert lines[0].text == "والله ما كنت اعرف عن هذا."


def test_punctuated_connector_does_not_flash_on_its_own_line():
    words = _words("الموضوع كان سهل وواضح جدا لكن،") + [w(5.1, 5.4, "في"), w(5.4, 5.7, "الواقع")]
    assert "لكن،" not in [l.text for l in split_lines(words)]


def test_moving_words_pushes_the_rest_onto_the_next_line():
    # "او" moves down, so line 2 fills up one word earlier than it would have
    lines = split_lines(_words("تكون هذه المهام بسيطة مثل تحريك الاشياء او معقدة مثل اجراء العمليات الجراحية او استكشاف الفضاء"))
    assert [l.text for l in lines] == ["تكون هذه المهام بسيطة مثل تحريك الاشياء",
                                       "او معقدة مثل اجراء العمليات الجراحية",
                                       "او استكشاف الفضاء"]


def test_script_paragraph_always_starts_a_new_line():
    timed = [(ScriptWord("اول", 0), Word(0, .3, "اول")), (ScriptWord("فقرة", 0), Word(.3, .6, "فقرة")),
             (ScriptWord("ثانية", 1), Word(.6, .9, "ثانية"))]
    assert [l.text for l in script_lines(timed)] == ["اول فقرة", "ثانية"]


def test_script_punctuation_breaks_lines():
    text = "هذي جملة اولى طويلة شوي عن الموضوع. وهذي جملة ثانية بعدها"
    timed = [(ScriptWord(t, 0), Word(i * .3, (i + 1) * .3, t)) for i, t in enumerate(text.split())]
    assert script_lines(timed)[0].text.endswith("الموضوع.")


def test_script_lines_never_overlap_across_paragraphs():
    timed = [(ScriptWord("اول", 0), Word(0, .5, "اول")), (ScriptWord("ثاني", 1), Word(.4, .8, "ثاني"))]
    lines = script_lines(timed)
    assert lines[0].end <= lines[1].start


def test_line_length_can_be_shorter_for_phone_videos():
    words = _words("السلام عليكم ورحمة الله وبركاته اليوم اتكلم معكم عن موضوع جديد")
    assert all(len(l.text) <= 30 for l in split_lines(words, max_chars=30))
    assert any(len(l.text) > 30 for l in split_lines(words))


def test_connectors_with_diacritics_or_tatweel():
    assert is_connector("فِي") and is_connector("لـكن") and is_connector("مِنْ")
