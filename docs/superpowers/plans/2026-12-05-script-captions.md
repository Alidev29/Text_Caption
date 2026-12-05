# Captions From a Ready Script Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Select a video/audio file and its `.txt` script → Send to → **كابشن من سكربت** → `<media>.srt` whose text is the script (minus `[notes]`), timed to the owner's speech, made with a small fast Whisper model.

**Architecture:** A small Whisper model gives heard words with times (same `whisper.run`, graphics first, CPU fallback). `align.py` matches script words to heard words in order (exact matches first, then close matches inside the gaps), gives every script word a time (its match's, or shared out between matches), and drops runs the owner skipped. The timed script words go through the existing `captions.split_lines`, one paragraph at a time. A Send to shortcut passes both files to one run; the job goes through the existing queue.

**Tech Stack:** Python 3.11 stdlib (`difflib`), whisper.cpp v1.9.6, pytest, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-05-script-captions-design.md`

## Global Constraints

- Entry: Send to item named `كابشن من سكربت` (a `.lnk` in `%APPDATA%\Microsoft\Windows\SendTo`), created on install/update, removed on uninstall; it runs `pythonw.exe run.py --script` and Windows appends the selected files.
- Selection: exactly one media file (`formats.SUPPORTED_EXTS`) and one `.txt`; anything else → toast `حدد ملف فيديو أو صوت واحد وملف سكربت txt واحد`, nothing queued.
- Caption text = script text as written, except `[ … ]` notes, which are removed. `( )` stays.
- Script encodings: UTF-8 (with/without BOM), UTF-16 (BOM), else cp1256.
- Skipped script parts are dropped; speech outside the script gets no captions; when unsure, a caption beats a missing one.
- Wrong script (too little matches) → toast `السكربت ما يطابق الكلام في المقطع`, no file.
- Output `<media stem>.srt` next to the media via `outputs.write_outputs` (never overwrite). Lines: existing rules (42 chars, 6 s, connectors). A new paragraph in the script always starts a new line.
- Test zip carries two models and writes `<stem> (base).srt`, `<stem> (small).srt` plus `<stem> (script timing).txt`; correct timing wins over speed. Speed target ≤ about 10 min per hour of speech.
- No network while processing; no new runtime dependencies.

## Review Focus

1. **A script saved by Notepad as "Unicode" (UTF-16) or "ANSI" (Arabic Windows):** read correctly, never mojibake. Pinned in Task 1.
2. **A skipped run at the very start or end of the script** (no match on one side): dropped, and no caption before the first or after the last spoken word. Pinned in Task 2.
3. **Long rephrased stretches** with only one match every 15-20 words: words get times shared between matches; times never go backwards. Pinned in Task 2.
4. **The wrong `.txt` for the video:** no `.srt`, the mismatch toast. Pinned in Task 2 and Task 4.
5. **Three files selected, or two videos:** the selection toast, no job queued. Pinned in Task 5.

---

### Task 1: Read the script

**Files:**
- Create: `src/textcaption/script.py`
- Test: `tests/test_script.py`

**Interfaces:**
- Produces:
  - `script.ScriptWord(text: str, paragraph: int)` (frozen dataclass; `paragraph` counts from 0).
  - `script.read_script(path: Path) -> str`: decoded text per the encodings rule.
  - `script.script_words(text: str) -> list[ScriptWord]`: `[ … ]` removed (also across a line end), split on whitespace; a blank line (or more) starts a new paragraph.
  - `script.WrongSelection(Exception)`; `script.pick_pair(paths: list[Path]) -> tuple[Path, Path]` → `(media, script)`; case-insensitive extensions.

- [ ] **Step 1: Write the failing tests**

```python
def test_reads_utf8_with_and_without_bom(tmp_path): ...       # "مرحبا meeting" both ways
def test_reads_notepad_unicode_utf16(tmp_path): ...           # text.encode("utf-16") → same text
def test_reads_windows_arabic_ansi(tmp_path): ...             # text.encode("cp1256") → same text
def test_notes_in_square_brackets_are_removed():
    words = script_words("اليوم بتكلم عن الروبوتات [لقطة شاشة للروبوت] وكيف تشتغل")
    assert [w.text for w in words] == ["اليوم", "بتكلم", "عن", "الروبوتات", "وكيف", "تشتغل"]
def test_round_brackets_stay():
    assert "(تقريبًا)" in [w.text for w in script_words("كانت (تقريبًا) سهلة")]
def test_blank_line_starts_a_new_paragraph():
    words = script_words("اول فقرة\nنفس الفقرة\n\n\nفقرة ثانية")
    assert [w.paragraph for w in words] == [0, 0, 0, 0, 1, 1]
def test_pick_pair_any_order_and_case(tmp_path):
    assert pick_pair([tmp_path / "s.TXT", tmp_path / "v.mp4"]) == (tmp_path / "v.mp4", tmp_path / "s.TXT")
def test_pick_pair_rejects_wrong_selections(tmp_path):
    for bad in (["a.mp4", "b.mp4"], ["a.mp4"], ["a.txt", "b.txt"], ["a.mp4", "b.txt", "c.txt"], ["a.docx", "b.mp4"]):
        with pytest.raises(WrongSelection):
            pick_pair([tmp_path / n for n in bad])
```

- [ ] **Step 2: Run to verify they fail** — `python -m pytest -q tests/test_script.py` → FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement `script.py`** with the interfaces above. UTF-16 is recognised by its BOM; UTF-8 is tried strictly (`utf-8-sig`); cp1256 is the fallback.
- [ ] **Step 4: Full suite** — `python -m pytest -q` → all pass.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: read a script (.txt), its notes and paragraphs"`

---

### Task 2: Match script words to heard words

**Files:**
- Create: `src/textcaption/align.py`
- Test: `tests/test_align.py`

**Interfaces:**
- Consumes: `ScriptWord` (Task 1), `words.Word`.
- Produces:
  - `align.plain(text: str) -> str`: no diacritics (U+064B–U+0652) or tatweel (U+0640), أ إ آ → ا, ة → ه, ى → ي, no punctuation, lower case.
  - `align.CLOSE = 0.75` (letter similarity for a close match, `difflib.SequenceMatcher.ratio` on plain forms); `align.MIN_MATCHED = 0.2`; `align.SKIP_MIN_WORDS = 3`.
  - `align.ScriptMismatch(Exception)`.
  - `align.align(script: list[ScriptWord], heard: list[Word]) -> list[tuple[ScriptWord, Word]]`: each kept script word with its time (a `Word` holding the script's text), in script order.

Algorithm (the part the signature does not fix):

```
1. anchors = exact matches of plain forms: SequenceMatcher(None, script_plain, heard_plain, autojunk=False).get_matching_blocks()
2. inside each gap between consecutive anchors (script i..k, heard j..l), add close matches
   (ratio >= CLOSE) in order, greedily, never crossing (each pick moves both pointers forward)
3. if anchors < MIN_MATCHED * len(script): raise ScriptMismatch
4. anchored words take their heard word's start/end
5. each unmatched run of script words between anchors A and B (or before the first / after the last):
   - heard words strictly between A and B (or before the first / after the last anchor):
       none and run length >= SKIP_MIN_WORDS  -> drop the run (skipped)
       otherwise -> the run shares the time from A.end (or the first heard word's start)
                    to B.start (or the last heard word's end) in proportion to len(text)
```

- [ ] **Step 1: Write the failing tests**

Helpers: `_heard(text, step=0.4, start=0.0)` → Words back to back; `_script(text)` → `script_words(text)`.

```python
def test_plain_form():
    assert plain("أَنَّ") == plain("ان") and plain("المدرسة،") == plain("المدرسه") and plain("علىٰ") == "علي"
    assert plain("The") == "the"

def test_exact_script_takes_the_heard_times():
    out = align(_script("السلام عليكم اليوم نتكلم"), _heard("السلام عليكم اليوم نتكلم"))
    assert [(w.text, t.start) for w, t in out] == [("السلام", 0.0), ("عليكم", 0.4), ("اليوم", 0.8), ("نتكلم", 1.2)]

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
```

- [ ] **Step 2: Run to verify they fail** — `python -m pytest -q tests/test_align.py` → FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement `align.py`** per the algorithm.
- [ ] **Step 4: Full suite** — `python -m pytest -q` → all pass.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: match script words to heard words"`

---

### Task 3: Caption lines from the timed script

**Files:**
- Modify: `src/textcaption/captions.py`
- Test: `tests/test_captions.py`

**Interfaces:**
- Consumes: `align.align` output (Task 2).
- Produces: `captions.script_lines(timed: list[tuple[ScriptWord, Word]]) -> list[Line]`: groups by `ScriptWord.paragraph`, runs `split_lines` on each group's `Word`s, concatenates (with the existing overlap fix across the joins).

- [ ] **Step 1: Write the failing tests**

```python
def test_script_paragraph_always_starts_a_new_line():
    timed = [(ScriptWord("اول", 0), Word(0, .3, "اول")), (ScriptWord("فقرة", 0), Word(.3, .6, "فقرة")),
             (ScriptWord("ثانية", 1), Word(.6, .9, "ثانية"))]
    assert [l.text for l in script_lines(timed)] == ["اول فقرة", "ثانية"]

def test_script_punctuation_breaks_lines():
    text = "هذي جملة اولى طويلة شوي عن الموضوع. وهذي جملة ثانية بعدها"
    timed = [(ScriptWord(t, 0), Word(i * .3, (i + 1) * .3, t)) for i, t in enumerate(text.split())]
    assert script_lines(timed)[0].text.endswith("الموضوع.")
```

- [ ] **Step 2: Run to verify they fail** — `python -m pytest -q tests/test_captions.py` → FAIL (`ImportError`).
- [ ] **Step 3: Implement `script_lines`.**
- [ ] **Step 4: Full suite** — `python -m pytest -q` → all pass.
- [ ] **Step 5: Commit** — `git commit -am "feat: caption lines from a timed script"`

---

### Task 4: The script job (two models for the test zip)

**Files:**
- Create: `src/textcaption/scriptjob.py`
- Modify: `src/textcaption/transcribe.py` (share the graphics-then-CPU run), `scripts/fetch.py` (two models)
- Test: `tests/test_scriptjob.py`, `tests/test_whisper_real.py`, `tests/test_fetch.py`

**Interfaces:**
- Consumes: Tasks 1-3; `transcribe._words` (rename to `transcribe.heard_words(tools, settings, wav, work, home, on_progress, on_cpu_fallback) -> RunResult`, behaviour unchanged); `outputs.check_writable`, `outputs.write_outputs`.
- Produces:
  - `scriptjob.SCRIPT_MODELS = {"base": "ggml-base-q8_0.bin", "small": "ggml-small-q8_0.bin"}` (test zip: both; the release keeps the owner's pick).
  - `scriptjob.caption_from_script(media: Path, script_path: Path, tools: Tools, models: Path, home: Path, work: Path, on_progress=lambda p: None, on_cpu_fallback=lambda: None) -> list[Path]`: checks the folder, reads the script, makes the WAV once, then for each model present in `models`: `heard_words` (no prompt, beam search, VAD) → `align` → `script_lines` → `srt.render`. With one model: writes `<stem>.srt`. With two: `<stem> (base).srt`, `<stem> (small).srt`, and `<stem> (script timing).txt` with one line per model: `base  12.3 s  9.5 min/hour  device=gpu`. Missing model files are skipped; none present → `ToolMissing`. Returns the written paths.
  - `transcribe.arabic_reason` also maps `ScriptMismatch` → `السكربت ما يطابق الكلام في المقطع` and an unreadable script (`UnicodeDecodeError`, `OSError` on the `.txt`) → `تعذّر قراءة ملف السكربت`.
  - `fetch.FILES["base"]`, `fetch.FILES["small"]` at `HF_WHISPER_COMMIT`; hashes pinned from a CI run of `python scripts/fetch.py --pins cache` (this container cannot reach Hugging Face).

- [ ] **Step 1: Write the failing tests** (fake whisper; `FAKE_WHISPER_JSON` = `tests/data/whisper_mixed.json`, script = that file's words with a `[note]` added)

```python
def test_one_model_writes_plain_srt_with_script_text(...):      # models dir holds only the base file → "<stem>.srt"; "[note]" text absent; srt has "-->"
def test_two_models_write_one_srt_each_and_a_timing_file(...):  # "<stem> (base).srt", "<stem> (small).srt", "<stem> (script timing).txt" with 2 lines
def test_wrong_script_writes_nothing(...):                      # unrelated script → ScriptMismatch; folder unchanged; arabic_reason → "السكربت ما يطابق الكلام في المقطع"
def test_unreadable_script_reason(...):                         # script path is a folder → arabic_reason → "تعذّر قراءة ملف السكربت"
def test_gpu_failure_falls_back_for_the_script_job_too(...):    # FAKE_WHISPER_FAIL=gpu → srt written, on_cpu_fallback called once
def test_no_script_model_is_an_incomplete_install(...):         # → ToolMissing
```

`test_whisper_real.py` (CI): `test_real_script_alignment_on_speech_sample` — tiny model, the jfk sample, script `"And so, my fellow Americans: ask not what your country can do for you, ask what you can do for your country."`; every aligned time is inside the audio, starts in order, and at least 80% of script words are kept.

`test_fetch.py`: `FILES` has `base` and `small`, both on `HF_WHISPER_COMMIT`, each hash 64 hex characters.

- [ ] **Step 2: Run to verify they fail** — `python -m pytest -q tests/test_scriptjob.py tests/test_fetch.py` → FAIL.
- [ ] **Step 3: Implement.** Pins: add both entries with an empty hash, push, read the hashes from the `tests` CI run's `--pins` output (add a temporary step that runs `python scripts/fetch.py --pins cache`), fill them in, remove the temporary step.
- [ ] **Step 4: Full suite** — `python -m pytest -q` → all pass.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: captions from a script with a small model"`

---

### Task 5: Send to, the queue and the package

**Files:**
- Create: `src/textcaption/sendto.py`
- Modify: `src/textcaption/jobqueue.py`, `src/textcaption/cli.py`, `scripts/build_portable.py`, `packaging/README-ar.txt`, `README.md`, `.github/workflows/windows.yml`
- Test: `tests/test_sendto.py`, `tests/test_cli.py`, `tests/test_jobqueue.py`, `tests/test_selfinstall.py`, `tests/test_build.py`

**Interfaces:**
- Consumes: `script.pick_pair`, `scriptjob.caption_from_script`.
- Produces:
  - `jobqueue.Job(path: str, output: str, script: str | None = None)`; the JSON gets `"script"` only when set; old job files without it still load.
  - `cli`: `--script` flag (mutually exclusive with `--install/--uninstall/--setup`); exactly the selected paths go to `pick_pair`; on `WrongSelection` → the selection toast, exit 1, nothing queued; else `Job(str(media), "script", str(script))`. The handler routes `output == "script"` to `caption_from_script`; toasts: start `جارٍ تجهيز الكابشن: <media name>`, progress as now, summary `تم: <first .srt name>`.
  - `sendto.NAME = "كابشن من سكربت"`; `sendto.shortcut_path() -> Path` (`%APPDATA%\Microsoft\Windows\SendTo\كابشن من سكربت.lnk`); `sendto.ps_command(target: Path, arguments: str, link: Path) -> str` (PowerShell: `WScript.Shell` `CreateShortcut`, quotes doubled); `sendto.install(launcher: list[Path])`, `sendto.uninstall()` (Windows only, like `shellmenu`). `cli._self_install` and `--install` call `sendto.install`; `--uninstall` calls `sendto.uninstall`.
  - `build_portable.MODELS` adds `ggml-base-q8_0.bin: "base"` and `ggml-small-q8_0.bin: "small"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_old_job_files_without_script_still_load(tmp_path): ...            # JSON {"path","output"} → Job(script=None)
def test_script_flag_queues_one_job_for_the_pair(env, ...): ...             # cli.main(["--script", video, txt]) → .srt next to video
def test_script_flag_rejects_a_wrong_selection(env): ...                    # 2 videos → toast "حدد ملف فيديو أو صوت واحد وملف سكربت txt واحد", exit 1, no jobs dir entries
def test_sendto_command_quotes_arabic_and_apostrophes():                   # ps_command(r"C:\O'Neil\python\pythonw.exe", ...) doubles "'" and contains "CreateShortcut"
def test_install_creates_and_uninstall_removes_the_sendto_item(portable): # monkeypatched sendto.install/uninstall are called by setup / --uninstall
def test_models_include_the_two_script_models(): ...                       # build_portable.MODELS
```

Windows CI (`windows.yml`), after the install step: assert `$env:APPDATA\Microsoft\Windows\SendTo\كابشن من سكربت.lnk` exists and its target is the installed `pythonw.exe`. After the right-click step: run `pythonw.exe run.py --script "<clip>" "<script>.txt"` (script = the jfk text above, saved as UTF-16 by PowerShell `Set-Content -Encoding Unicode`); assert `مقطع 1 (base).srt` and `مقطع 1 (small).srt` exist, contain `-->` and `fellow`. After uninstall: the `.lnk` is gone.

- [ ] **Step 2: Run to verify they fail** — `python -m pytest -q` → the new tests FAIL.
- [ ] **Step 3: Implement**, and add a "كابشن من سكربت" section to `packaging/README-ar.txt` and `README.md` (select both files → إرسال إلى → كابشن من سكربت; notes in `[ ]`; this test version writes two files, one per model, and a timing file: send the timing file and say which `.srt` is better).
- [ ] **Step 4: Full suite and CI** — `python -m pytest -q` → all pass; push; `tests` and `windows` green.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: Send to 'كابشن من سكربت', queue and package"`

---

## Before merging (owner)

Publish a pre-release on `feat/script-captions`. Owner steps: install; select a real video and its script (with one sentence skipped while recording, and a `[note]`) → Send to → كابشن من سكربت; import both `.srt` files into CapCut; send the timing file and say which is better. Then the release build keeps that model only (`SCRIPT_MODELS` and `build_portable.MODELS`), and the files are named `<stem>.srt`.
