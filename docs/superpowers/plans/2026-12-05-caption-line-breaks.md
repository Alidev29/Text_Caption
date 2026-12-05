# Caption Line Breaks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A caption line in the `.srt` never ends with a connector word ("او", "لكن في", "مثل", "and", "the"…); such words move to the start of the next line.

**Architecture:** One change in `captions.split_lines`: wherever it closes a line, trailing connector words are taken off that line and start the next one. A small `is_connector(text)` helper matches the agreed list, ignoring hamza forms and punctuation stuck to the word.

**Tech Stack:** Python 3.11, pytest.

**Spec:** `docs/superpowers/specs/2026-12-05-caption-line-breaks-design.md`

## Global Constraints

- At most 42 characters per line (`MAX_CHARS`, unchanged); moved words count toward the next line's 42.
- Kept as they are: 6 s per line (`MAX_SECONDS`), a new line after a 0.6 s silence (`PAUSE`), the break after punctuation once the line is half full.
- No choosing break points from short pauses (owner).
- The list, exactly: او، و، لكن، بس، ثم، عشان، لان، اذا، لما، حتى، يعني، مثل، في، من، على، الى، عن، مع، بين، هذا، هذه، اللي. "اليوم" is not on it.
- English, any letter case: a, an, the, and, or, but, because, if, when, than, of, to, for, with, from, at, by, about, into, which, who. Not: in, on, so, this, that.
- Matching ignores hamza forms (أ إ آ → ا) and punctuation stuck to the word.

## Review Focus

1. **A whole word that only contains a connector** (`وممكن`, `مثلا`, `فيه`, `اللي` vs `اللين`): only exact words match. Pinned in Task 1.
2. **Two or three connectors in a row at the break** ("لكن في", "او من"): all move together. Pinned in Task 1.
3. **A line that is only connectors** (e.g. a pause right after "و في"): nothing moves; the line stays as it is. Pinned in Task 1.
4. **The very last line ends with a connector** (speech stops on "او"): it stays; there is no next line. Pinned in Task 1.
5. **English words between Arabic** ("mechanical engineering و electrical"): "و" mid-line is untouched; only the listed English words count. Pinned in Task 1.

---

### Task 1: No connector word at the end of a line

**Files:**
- Modify: `src/textcaption/captions.py`
- Test: `tests/test_captions.py`

**Interfaces:**
- Produces: `captions.CONNECTORS: frozenset[str]` (the list, in its no-hamza form); `captions.is_connector(text: str) -> bool`; `captions.split_lines(words: list[Word]) -> list[Line]` (unchanged signature).

- [ ] **Step 1: Write the failing tests**

Helper in the test file: `_words(text, step=0.3)` → one `Word` per space-separated token, back to back, `step` seconds each.

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest -q tests/test_captions.py`
Expected: FAIL (`is_connector` cannot be imported).

- [ ] **Step 3: Implement in `captions.py`**

`CONNECTORS` and `is_connector` as in Interfaces. In `split_lines`, both places that close a line (the limit check before adding a word, and the punctuation break after it) go through one helper `_close(current) -> list[Word]` that appends the line without its trailing connectors and returns the moved words as the start of the next line; if the line is only connectors, nothing moves.

- [ ] **Step 4: Run the full suite**

Run: `python -m pytest -q`
Expected: all pass (the existing caption tests too).

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: never end a caption line with a connector word"
```

---

## Before merging (owner)

Push `feat/line-breaks`, open a PR into `feat/full-app`. The owner publishes a pre-release on `feat/line-breaks` (CI attaches `TextCaption-portable.zip`) and checks, on the round 2 clip: right-click → كابشن (srt) → no line ends with او / لكن / في / مثل / من, and CapCut shows the lines in time.
