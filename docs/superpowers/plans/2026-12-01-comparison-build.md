# Text Caption — Comparison Build Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows zip the owner drops a 2–3 minute clip onto; it transcribes the clip four ways (models × graphics/CPU × prompt) and writes `.srt`, `.md` and a timing table, so the owner can pick the model and device for the full app.

**Architecture:** A small, stdlib-only Python package (`textcaption`) holds the parts the full app will reuse: SRT writing, whisper.cpp JSON parsing, caption line splitting, Markdown paragraphs, ffmpeg audio extraction, and running `whisper-cli`. A `compare` module drives the four runs. CI builds `whisper-cli` from source with Vulkan (loaded as a plugin, so a PC without Vulkan falls back to the CPU), converts the dialect model, fetches everything pinned, and uploads the zip as an Actions artifact. The full app (menu, queue, installer) is a later plan.

**Tech Stack:** Python 3.11 (stdlib only at runtime; pytest for tests), whisper.cpp v1.9.6 (`whisper-cli`, Vulkan + CPU backends), ffmpeg 8.1.3 LGPL shared build, GitHub Actions (Linux + Windows).

**Spec:** `docs/superpowers/specs/2026-12-01-textcaption-design.md`

## Global Constraints

- Code, comments, commit messages in English; console text in English (the Windows console shows Arabic reversed). Simple code with short comments on non-obvious lines.
- Runtime is Python stdlib only (no pip packages in the zip). Tests use pytest.
- Never commit to the default branch; work on `feat/textcaption-v1`. No personal data anywhere. No binaries or models in git.
- Every download in CI and in the build is pinned by version/commit **and SHA-256**.
- whisper.cpp tag `v1.9.6`. Main model: `ggml-large-v3-turbo-q8_0.bin` from Hugging Face `ggerganov/whisper.cpp`, pinned by commit and SHA-256. VAD model: `ggml-silero-v5.1.2.bin` from `ggml-org/whisper-vad`, pinned the same way.
- Audio for whisper: 16 kHz, mono, 16-bit PCM WAV, first audio stream only.
- Captions: at most 42 characters per line, one line per caption, at most 6.0 s on screen; breaks at pauses and punctuation first, never inside a word.
- Markdown: `# <file name>`, then paragraphs each starting `[mm:ss]` (`[h:mm:ss]` from one hour on).
- The owner's clip never leaves their PC; it is never uploaded to GitHub or CI.
- Outputs never overwrite: the result folder is `<clip stem>_compare`, then `<clip stem>_compare (2)`, etc.

## Review Focus

1. **Arabic or space in folder/file names** (the clip, the unzipped folder, the Windows user name): every run must still work. `whisper-cli.exe` gets a UTF-8 code-page manifest, and Windows CI runs it from an Arabic-named folder with an Arabic prompt (Task 7).
2. **A clip with no speech** (silence, music): no invented text; the `.srt` is empty and the `.md` says `(no speech found)` (Task 3, Task 4).
3. **A graphics run that fails** (no Vulkan driver, driver crash, out of memory): that run's row says `failed: <reason>` and the other runs still happen (Task 6).
4. **A file with no audio track, or several**: no audio stops with a clear message before any run; several tracks use the first (Task 5).
5. **Mixed Arabic/English text with punctuation**: words keep their order and spacing, Arabic punctuation `، ؟ ؛` counts as a break point, output is valid UTF-8 (Task 2, Task 3).

---

## File Structure

```
pyproject.toml                    package + pytest config (markers: ffmpeg, whisper)
.gitignore                        /dist/ /build/ /cache/ __pycache__/ *.egg-info/
src/textcaption/__init__.py
src/textcaption/words.py          Word, Line, Paragraph dataclasses (shared types)
src/textcaption/srt.py            timestamps + SRT text
src/textcaption/whisperjson.py    whisper-cli JSON → Transcript
src/textcaption/captions.py       words → caption lines
src/textcaption/markdown.py       words → paragraphs → Markdown text
src/textcaption/audio.py          ffmpeg → 16 kHz WAV, WAV length, NoAudio
src/textcaption/whisper.py        whisper-cli command, run, device detection
src/textcaption/compare.py        the four runs, outputs, results table, entry point
scripts/build_compare.py          assembles dist/TextCaption-compare/ and the zip
scripts/pick_dialect_model.py     chooses + checks the Gulf/Saudi model on Hugging Face
packaging/Compare.cmd             drop target
packaging/utf8.manifest           activeCodePage UTF-8 for whisper-cli.exe
packaging/README-compare.txt      steps for the owner (Arabic)
tests/...                         one test file per module, tests/fake_whisper.py, tests/data/
.github/workflows/tests.yml       Linux: unit + real whisper-cli (CPU) + Vulkan on lavapipe
.github/workflows/compare.yml     dialect model conversion (Linux) + Windows build + smoke run
```

---

### Task 1: Project skeleton, shared types, SRT

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/textcaption/__init__.py`, `src/textcaption/words.py`, `src/textcaption/srt.py`
- Test: `tests/test_srt.py`

**Interfaces:**
- Produces:
  - `words.Word(start: float, end: float, text: str)` — frozen dataclass, seconds.
  - `words.Line(start: float, end: float, text: str)` — frozen dataclass.
  - `words.Paragraph(start: float, text: str)` — frozen dataclass.
  - `srt.timestamp(seconds: float) -> str` → `"HH:MM:SS,mmm"`, milliseconds rounded, negatives clamp to 0.
  - `srt.render(lines: list[Line], bom: bool = False) -> str` — blocks `"{n}\n{start} --> {end}\n{text}\n"` joined by `"\n"`, numbering from 1, `\n` line endings; `"\ufeff"` prefix when `bom`; empty list → `""` (or `"\ufeff"`).

`pyproject.toml`: name `textcaption`, `requires-python = ">=3.11"`, no runtime dependencies, `test = ["pytest>=8"]`, packages under `src`, markers `ffmpeg: needs ffmpeg on PATH` and `whisper: needs a real whisper-cli (TEXTCAPTION_WHISPER_CLI) and model (TEXTCAPTION_MODEL)`, `addopts = "-m 'not whisper'"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_timestamp_formats_hours_minutes_seconds_millis():
    assert srt.timestamp(0) == "00:00:00,000"
    assert srt.timestamp(3725.4567) == "01:02:05,457"
    assert srt.timestamp(-0.2) == "00:00:00,000"

def test_render_numbers_blocks_and_keeps_arabic():
    text = srt.render([Line(0.0, 1.5, "مرحبا يا جماعة"), Line(1.5, 3.0, "this is a test")])
    assert text == ("1\n00:00:00,000 --> 00:00:01,500\nمرحبا يا جماعة\n\n"
                    "2\n00:00:01,500 --> 00:00:03,000\nthis is a test\n")

def test_render_bom_and_empty():
    assert srt.render([], bom=True) == "\ufeff"
    assert srt.render([]) == ""
    assert srt.render([Line(0, 1, "x")], bom=True).startswith("\ufeff1\n")
```

- [ ] **Step 2: Run** `python -m pytest tests/test_srt.py -q` — expect FAIL (module missing).
- [ ] **Step 3: Implement** `words.py` and `srt.py` as in Interfaces; `pip install -e ".[test]"`.
- [ ] **Step 4: Run** `python -m pytest -q` — expect all PASS.
- [ ] **Step 5: Commit** `feat: project skeleton and SRT writer`.

---

### Task 2: Parse whisper-cli JSON

`whisper-cli` is always run with `-oj -ml 1 -sow` (Task 6), so every JSON segment is one word: `{"offsets": {"from": ms, "to": ms}, "text": " word"}` inside `"transcription"`, and the detected language is `result.language`.

**Files:**
- Create: `src/textcaption/whisperjson.py`, `tests/data/whisper_mixed.json`, `tests/data/whisper_empty.json`
- Test: `tests/test_whisperjson.py`

**Interfaces:**
- Produces:
  - `whisperjson.Transcript(language: str, words: list[Word])` — dataclass.
  - `whisperjson.parse(data: bytes) -> Transcript`.

Rules for `parse`: decode bytes as UTF-8 with `errors="replace"` (whisper.cpp can emit a broken byte at a token edge; one bad character must not lose the file); drop segments whose stripped text is empty or looks like a special token (`[_` prefix, or the whole text is `[BLANK_AUDIO]`, `[Music]`, `(music)`-style bracketed/parenthesised tags); `start = from/1000`, `end = to/1000`; text stripped; a segment whose text has no leading space and starts with punctuation is glued onto the previous word's text (e.g. `"word" + "،"`). Missing `result.language` → `""`.

- [ ] **Step 1: Write the failing tests** (fixture `whisper_mixed.json` holds: ` مرحبا`, ` يا`, ` جماعة`, `،`, ` today`, ` we`, ` talk`, ` about`, ` الـ`, ` project`, `؟`, ` [BLANK_AUDIO]`, and one segment whose text bytes end with a lone `\xd8`)

```python
def test_parse_mixed_words_and_language():
    t = whisperjson.parse((DATA / "whisper_mixed.json").read_bytes())
    assert t.language == "ar"
    assert [w.text for w in t.words][:5] == ["مرحبا", "يا", "جماعة،", "today", "we"]
    assert "project؟" in [w.text for w in t.words]
    assert all(w.text != "[BLANK_AUDIO]" for w in t.words)
    assert t.words[0].start == 0.0 and t.words[0].end == 0.42

def test_parse_survives_broken_utf8_byte():
    t = whisperjson.parse((DATA / "whisper_mixed.json").read_bytes())
    assert t.words[-1].text.endswith("\ufffd")

def test_parse_empty_transcription():
    t = whisperjson.parse((DATA / "whisper_empty.json").read_bytes())
    assert t.words == []
```

(Write `whisper_mixed.json` as bytes from a test helper or commit it binary-safe; the lone `\xd8` byte must be in the file.)

- [ ] **Step 2: Run** `python -m pytest tests/test_whisperjson.py -q` — expect FAIL.
- [ ] **Step 3: Implement** `parse` per the rules above.
- [ ] **Step 4: Run** `python -m pytest -q` — expect PASS.
- [ ] **Step 5: Commit** `feat: parse whisper-cli word JSON`.

---

### Task 3: Caption lines

**Files:**
- Create: `src/textcaption/captions.py`
- Test: `tests/test_captions.py`

**Interfaces:**
- Consumes: `Word`, `Line`.
- Produces:
  - `captions.MAX_CHARS = 42`, `MAX_SECONDS = 6.0`, `PAUSE = 0.6`, `PUNCTUATION = ".!?,;:،؟؛…"`.
  - `captions.split_lines(words: list[Word]) -> list[Line]`.

Algorithm (greedy, one pass):

```
line = []
for word in words:
    if line and (gap(line[-1], word) >= PAUSE
                 or len(joined(line + [word])) > MAX_CHARS
                 or word.end - line[0].start > MAX_SECONDS):
        emit(line); line = []
    line.append(word)
    if ends_with_punctuation(word) and len(joined(line)) >= MAX_CHARS // 2:
        emit(line); line = []
emit(line)
```

`joined` = texts joined by one space. A single word longer than `MAX_CHARS` is its own line (never split). `Line.start` = first word's start, `Line.end` = last word's end; afterwards, if a line's end is after the next line's start, set it to the next start.

- [ ] **Step 1: Write the failing tests**

```python
def w(s, e, t): return Word(s, e, t)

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
```

- [ ] **Step 2: Run** `python -m pytest tests/test_captions.py -q` — expect FAIL.
- [ ] **Step 3: Implement** `split_lines`.
- [ ] **Step 4: Run** `python -m pytest -q` — expect PASS.
- [ ] **Step 5: Commit** `feat: split words into caption lines`.

---

### Task 4: Markdown paragraphs

**Files:**
- Create: `src/textcaption/markdown.py`
- Test: `tests/test_markdown.py`

**Interfaces:**
- Consumes: `Word`, `Paragraph`.
- Produces:
  - `markdown.PARAGRAPH_PAUSE = 2.0`, `markdown.MAX_PARAGRAPH_CHARS = 600`, `markdown.NO_SPEECH = "(no speech found)"`.
  - `markdown.paragraphs(words: list[Word]) -> list[Paragraph]` — new paragraph when the gap before a word is `>= PARAGRAPH_PAUSE`, or when the paragraph is over `MAX_PARAGRAPH_CHARS` and the previous word ends with `PUNCTUATION` from Task 3 (import it).
  - `markdown.clock(seconds: float) -> str` — `"mm:ss"` below one hour, `"h:mm:ss"` from one hour on (floor seconds).
  - `markdown.render(title: str, paras: list[Paragraph]) -> str` — `"# {title}\n\n"` then `"[{clock}] {text}\n\n"` per paragraph; no paragraphs → `"# {title}\n\n(no speech found)\n"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_paragraph_breaks_on_two_second_pause():
    ps = paragraphs([Word(0, 1, "اول"), Word(1.1, 2, "فقرة"), Word(4.5, 5, "ثانية")])
    assert ps == [Paragraph(0, "اول فقرة"), Paragraph(4.5, "ثانية")]

def test_clock():
    assert clock(134.9) == "02:14"
    assert clock(3725) == "1:02:05"

def test_render():
    assert render("lecture", [Paragraph(0, "a"), Paragraph(134, "b")]) == \
        "# lecture\n\n[00:00] a\n\n[02:14] b\n\n"
    assert render("x", []) == "# x\n\n(no speech found)\n"
```

- [ ] **Step 2: Run** `python -m pytest tests/test_markdown.py -q` — expect FAIL.
- [ ] **Step 3: Implement** the three functions.
- [ ] **Step 4: Run** `python -m pytest -q` — expect PASS.
- [ ] **Step 5: Commit** `feat: markdown paragraphs with times`.

---

### Task 5: Audio extraction

**Files:**
- Create: `src/textcaption/audio.py`
- Test: `tests/test_audio.py`

**Interfaces:**
- Produces:
  - `audio.NoAudio(Exception)`.
  - `audio.wav_command(ffmpeg: str, src: Path, dst: Path) -> list[str]` → `[ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)]`.
  - `audio.to_wav(ffmpeg: str, src: Path, dst: Path) -> float` — runs the command (on Windows with `CREATE_NO_WINDOW`), raises `NoAudio` when ffmpeg's stderr mentions the `0:a:0` map matching no streams, `RuntimeError(stderr tail)` on other failures; returns `wav_seconds(dst)`.
  - `audio.wav_seconds(path: Path) -> float` — `wave` module, frames / rate.

- [ ] **Step 1: Write the failing tests**

```python
def test_wav_command_first_audio_stream_16k_mono():
    cmd = wav_command("ffmpeg", Path("in.mp4"), Path("out.wav"))
    assert cmd[cmd.index("-map") + 1] == "0:a:0"
    assert cmd[cmd.index("-ar") + 1] == "16000" and cmd[cmd.index("-ac") + 1] == "1"

@pytest.mark.ffmpeg
def test_to_wav_from_video_with_two_audio_tracks(tmp_path):  # make a 2 s video: tone 440 Hz track 1, 880 Hz track 2
    ...
    assert abs(to_wav("ffmpeg", clip, tmp_path / "a.wav") - 2.0) < 0.05

@pytest.mark.ffmpeg
def test_video_without_audio_raises_no_audio(tmp_path):
    ...
    with pytest.raises(NoAudio):
        to_wav("ffmpeg", silent_video, tmp_path / "a.wav")

@pytest.mark.ffmpeg
def test_arabic_file_name(tmp_path):
    src = tmp_path / "مقطع تجربة.mp3"  # 1 s sine made with ffmpeg lavfi
    ...
    assert to_wav("ffmpeg", src, tmp_path / "a.wav") > 0.9
```

Mark ffmpeg tests to skip when `shutil.which("ffmpeg")` is missing (conftest fixture), as in AudioClean.

- [ ] **Step 2: Run** `python -m pytest tests/test_audio.py -q` — expect FAIL.
- [ ] **Step 3: Implement** the four names.
- [ ] **Step 4: Run** `python -m pytest -q` — expect PASS (ffmpeg tests run in this container: ffmpeg is installed).
- [ ] **Step 5: Commit** `feat: extract 16 kHz mono audio with ffmpeg`.

---

### Task 6: Running whisper-cli

**Files:**
- Create: `src/textcaption/whisper.py`, `tests/fake_whisper.py`
- Test: `tests/test_whisper.py`, `tests/test_whisper_real.py`

**Interfaces:**
- Consumes: `whisperjson.parse`, `Transcript`.
- Produces:
  - `whisper.Settings(model: Path, gpu: bool, vad_model: Path, prompt: str | None = None)` — dataclass.
  - `whisper.command(exe: Path, s: Settings, wav: Path, out_prefix: Path, threads: int) -> list[str]` →
    `[exe, "-m", model, "-f", wav, "-l", "auto", "-t", str(threads), "-oj", "-of", out_prefix, "-ml", "1", "-sow", "-np", "--vad", "-vm", vad_model]`, plus `"-ng"` when not `gpu`, plus `"--prompt", prompt` when given.
  - `whisper.default_threads() -> int` — `max(1, (os.cpu_count() or 2) // 2)` (physical cores on SMT CPUs).
  - `whisper.device_from_log(log: str) -> str` — `"gpu"` if the log shows a Vulkan device was used, else `"cpu"`. Start with `re.search(r"using Vulkan\d* backend", log)`; Task 7's lavapipe CI job prints the real log, and the regex plus a fixture test are corrected to the exact line it shows.
  - `whisper.WhisperFailed(Exception)` — message = last 5 lines of stderr.
  - `whisper.RunResult(transcript: Transcript, seconds: float, device: str)`.
  - `whisper.run(exe: Path, s: Settings, wav: Path, work: Path) -> RunResult` — runs `command(...)` with `out_prefix = work / "out"` (removing an old `out.json` first), stdout+stderr captured as bytes and decoded UTF-8 `errors="replace"`, `CREATE_NO_WINDOW` on Windows, wall time with `time.perf_counter`; non-zero exit or missing `out.json` → `WhisperFailed`.

`tests/fake_whisper.py`: a Python script standing in for `whisper-cli` (launched through a small wrapper: a `.cmd` on Windows, an executable shell file elsewhere, created by a fixture). It reads `-of`, writes `<of>.json` from `FAKE_WHISPER_JSON` (a file path), prints `using Vulkan0 backend` to stderr unless `-ng` is present, exits 1 when `FAKE_WHISPER_FAIL=1`, and appends its argv as one JSON line to `FAKE_WHISPER_LOG`.

- [ ] **Step 1: Write the failing tests**

```python
def test_command_gpu_and_cpu_and_prompt():
    s = Settings(Path("m.bin"), gpu=True, vad_model=Path("v.bin"))
    cmd = command(Path("w.exe"), s, Path("a.wav"), Path("o"), 8)
    assert "-ng" not in cmd and "-oj" in cmd and cmd[cmd.index("-ml") + 1] == "1"
    assert cmd[cmd.index("-l") + 1] == "auto" and "--vad" in cmd
    cpu = command(Path("w.exe"), replace(s, gpu=False, prompt="مرحبا meeting"), Path("a.wav"), Path("o"), 8)
    assert "-ng" in cpu and cpu[cpu.index("--prompt") + 1] == "مرحبا meeting"

def test_device_from_log():
    assert device_from_log("...using Vulkan0 backend...") == "gpu"
    assert device_from_log("no GPU found") == "cpu"

def test_run_parses_output_and_reports_device(fake_whisper, tmp_path): ...
    # RunResult.transcript.words non-empty, device == "gpu"; with gpu=False device == "cpu"

def test_run_failure_raises_with_stderr_tail(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")
    with pytest.raises(WhisperFailed): ...

@pytest.mark.whisper
def test_real_whisper_on_speech_sample(tmp_path):
    # TEXTCAPTION_WHISPER_CLI, TEXTCAPTION_MODEL (tiny in CI), TEXTCAPTION_VAD, TEXTCAPTION_SAMPLE (a public speech WAV)
    r = run(exe, Settings(model, gpu=False, vad_model=vad), sample, tmp_path)
    assert len(r.transcript.words) > 5
    starts = [w.start for w in r.transcript.words]
    assert starts == sorted(starts) and r.transcript.words[-1].end <= wav_seconds(sample) + 0.5

@pytest.mark.whisper
def test_real_whisper_silence_gives_no_words(tmp_path):
    # 10 s of digital silence made with ffmpeg → no words (VAD on)
```

- [ ] **Step 2: Run** `python -m pytest tests/test_whisper.py -q` — expect FAIL.
- [ ] **Step 3: Implement** `whisper.py` and `tests/fake_whisper.py`.
- [ ] **Step 4: Run** `python -m pytest -q` — expect PASS (real tests deselected locally; they run in Task 7's CI).
- [ ] **Step 5: Commit** `feat: run whisper-cli and read its words`.

---

### Task 7: Build whisper-cli in CI (Linux CPU, Linux Vulkan, Windows Vulkan)

**Files:**
- Create: `.github/workflows/tests.yml`, `scripts/fetch.py`, `packaging/utf8.manifest`
- Modify: `src/textcaption/whisper.py` (`device_from_log` regex), `tests/test_whisper.py` (fixture line from the real log)

**Interfaces:**
- Produces:
  - `scripts/fetch.py`: `fetch_pinned(url: str, sha256: str, cache: Path) -> Path` (same behaviour as AudioClean's `scripts/build_portable.py:120`), and the pinned constants `WHISPER_TAG = "v1.9.6"`, `MODEL_TURBO = (url, sha256)`, `MODEL_TINY = (url, sha256)`, `VAD_MODEL = (url, sha256)`, `SPEECH_SAMPLE = (url, sha256)`; Hugging Face URLs use `/resolve/<commit>/<file>`, never `/resolve/main/`.
  - CLI: `python scripts/fetch.py <NAME> <dir>` prints the downloaded path (for CI steps).

`tests.yml`, on every push:
1. **linux** — checkout, Python 3.11, `apt-get install ffmpeg`, `pip install -e ".[test]"`, `python -m pytest -q`. Then build whisper.cpp `v1.9.6` CPU-only (`cmake -B build -DWHISPER_BUILD_EXAMPLES=ON -DGGML_NATIVE=OFF && cmake --build build -j --config Release --target whisper-cli`), fetch tiny model, VAD model and the speech sample, set `TEXTCAPTION_*` env vars, `python -m pytest -q -o addopts="" -m whisper`.
2. **vulkan-lavapipe** — `apt-get install libvulkan-dev glslc mesa-vulkan-drivers`, build with `-DGGML_VULKAN=ON -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=OFF`, run `whisper-cli` on the sample with the tiny model, print the whole log, and fail unless `python -c "from textcaption.whisper import device_from_log; ..."` says `gpu` for it. Then run again with `-ng` and require `cpu`. (Fix the regex from this log in this task if the first push shows a different line.)

The speech sample: a public-domain or CC-BY English speech recording (e.g. a LibriVox or LibriSpeech clip, under 60 s), pinned by URL and SHA-256. Credit it in `tests/README.md`.

- [ ] **Step 1: Write** `scripts/fetch.py` with `fetch_pinned` and placeholder `sha256 = ""` for each constant; `fetch_pinned` with an empty hash downloads, prints the real SHA-256, and exits non-zero (so the first CI run shows every hash and nothing unpinned is ever used).
- [ ] **Step 2: Write** `tests.yml` as above; push; read the printed hashes from the CI log; fill them into `scripts/fetch.py`.
- [ ] **Step 3: Push** — expect `linux` green (unit + 2 real whisper tests) and `vulkan-lavapipe` green; if `device_from_log` fails on the real log, copy the exact line into a fixture test in `tests/test_whisper.py`, fix the regex, push again.
- [ ] **Step 4: Write** `packaging/utf8.manifest` (assembly manifest with `<activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage>`), used in Task 9.
- [ ] **Step 5: Commit** `ci: build whisper.cpp and run real transcription tests`.

---

### Task 8: Gulf/Saudi dialect model (run C)

**Files:**
- Create: `scripts/pick_dialect_model.py`, `tests/test_pick_dialect_model.py`
- Create: job `dialect-model` in `.github/workflows/compare.yml`

**Interfaces:**
- Produces:
  - `pick_dialect_model.CANDIDATES` — in this order: `"VARabic/whisper-medium-finetuned-sada-asr"`, `"VohoAI/whisper-saudi-small"`, `"VohoAI/voho-saudi-stt-small"`, `"scriptvox/whisper-small-ar"`.
  - `pick_dialect_model.ALLOWED_LICENCES = {"mit", "apache-2.0", "cc-by-4.0", "bsd-3-clause"}`.
  - `pick_dialect_model.qualifies(info: dict) -> bool` — `info` is the JSON of `https://huggingface.co/api/models/<id>`: licence from `cardData.license` (lower-case) is in `ALLOWED_LICENCES`, and `siblings` contains `model.safetensors` or `pytorch_model.bin`, plus `config.json`.
  - `pick_dialect_model.pick(fetch_info: Callable[[str], dict | None]) -> tuple[str, str] | None` → `(model_id, sha)` of the first qualifying candidate (`sha` is the commit from `info["sha"]`), or `None`.
  - CLI: prints `model_id commit` or `NONE` and exits 0.

Job `dialect-model` (ubuntu): run the picker; if `NONE`, write `dialect-model/NONE.txt` and stop (the build then ships runs A, B, D only, and the results say so). Otherwise: download that model at that commit (`huggingface_hub` `snapshot_download(revision=commit)`), clone `openai/whisper` at tag `v20240930` (for `mel_filters.npz`), build whisper.cpp `v1.9.6`, run `python models/convert-h5-to-ggml.py <model dir> <whisper repo> <out>` (pip: `torch` CPU wheel, `transformers`, `numpy`), then `build/bin/whisper-quantize <out>/ggml-model.bin ggml-dialect-q8_0.bin q8_0`, write `dialect-model/SOURCE.txt` (model id, commit, licence), print its SHA-256, and upload `dialect-model/` as an artifact for Task 9.

- [ ] **Step 1: Write the failing tests** for `qualifies` (apache + safetensors → True; `cc-by-nc-4.0` → False; CTranslate2-only files `model.bin` + `config.json` → False) and `pick` (first two fail, third qualifies → third; all fail → None; `fetch_info` returning None for a missing model is skipped).
- [ ] **Step 2: Run** `python -m pytest tests/test_pick_dialect_model.py -q` — expect FAIL.
- [ ] **Step 3: Implement** the picker; write the job.
- [ ] **Step 4: Run** `python -m pytest -q` — PASS; push; the `dialect-model` job is green and its log names the chosen model and licence (or `NONE`).
- [ ] **Step 5: Commit** `ci: pick and convert a Gulf/Saudi dialect model`.

---

### Task 9: Comparison runner and the Windows zip

**Files:**
- Create: `src/textcaption/compare.py`, `scripts/build_compare.py`, `packaging/Compare.cmd`, `packaging/README-compare.txt`
- Modify: `.github/workflows/compare.yml` (job `windows`)
- Test: `tests/test_compare.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `compare.Run(key: str, title: str, model_file: str, gpu: bool, prompt: str | None)` and `compare.RUNS`:
    - `A` "turbo, graphics" — `ggml-large-v3-turbo-q8_0.bin`, gpu
    - `B` "turbo, CPU only" — same model, not gpu
    - `C` "Gulf/Saudi model, graphics" — `ggml-dialect-q8_0.bin`, gpu (skipped with reason `model not available` when the file is missing)
    - `D` "turbo, graphics, mixed-language prompt" — turbo, gpu, prompt `MIXED_PROMPT = "هذا تسجيل باللهجة الخليجية فيه كلمات إنجليزية مثل meeting و project و deadline."`
  - `Run.slug` — the title lower-cased with every run of non-letters/digits turned into one `_`, ends stripped (`"turbo, graphics"` → `"turbo_graphics"`); file names are `<key>_<slug>`.
  - `compare.RunReport(run: Run, status: str, seconds: float | None, device: str | None, minutes_per_hour: float | None, language: str | None)` — `status` is `"ok"`, `"failed: <reason>"` or `"skipped: <reason>"`.
  - `compare.result_dir(clip: Path) -> Path` — `<clip dir>/<stem>_compare`, then `" (2)"`, `" (3)"`… if taken; created.
  - `compare.compare(clip: Path, root: Path, runs: list[Run] = RUNS, say=print) -> list[RunReport]` — `root` is the unzipped folder (`bin/whisper-cli.exe`, `bin/ffmpeg.exe`, `models/`). Steps: `to_wav` into `root/work/audio.wav` (the `work` folder is emptied first and removed at the end); for each run, `whisper.run`, then write `<key>_<slug>.srt`, `<key>_<slug>.md` (title = clip stem); for run A also `A_<slug>_BOM.srt` (`bom=True`); a failed or skipped run writes no files and the next run continues; finally `results.txt` (see below). `minutes_per_hour = seconds / audio_seconds * 60`.
  - `compare.results_text(clip_name: str, audio_seconds: float, reports: list[RunReport]) -> str` — a plain table: run, title, status, device used, time (s), minutes per hour of audio, language; then one line `Limit: 40 minutes per hour of audio.`; a GPU run whose device came back `cpu` gets the note `graphics not used (fell back to CPU)`.
  - `python -m textcaption.compare <clip>` — prints each step in English, writes outputs, prints `results.txt`, exits 0 if at least one run is `ok`. `NoAudio` → prints `This file has no audio track.` and exits 2.

`Compare.cmd`: `"%~dp0python\python.exe" -I "%~dp0app\run_compare.py" %*` then `pause`; double-clicking without a file prints `Drag a clip (2-3 minutes) onto Compare.cmd.` `run_compare.py` puts `app/` on `sys.path` and calls `compare.main`.

`scripts/build_compare.py --out dist --whisper <dir with whisper-cli.exe and DLLs> --dialect <dialect-model dir or empty>`: assembles `dist/TextCaption-compare/` = `python/` (NuGet python 3.11.9, same URL and SHA-256 as AudioClean's `PYTHON_SHA256`, same stdlib trim), `app/textcaption/` + `app/run_compare.py`, `bin/` (whisper-cli.exe + its DLLs incl. `ggml-vulkan.dll` and the CPU variant DLLs; ffmpeg.exe + DLLs from AudioClean's pinned FFmpeg zip via `extract_ffmpeg`), `models/` (turbo q8_0, VAD, dialect if present), `licenses/` (whisper.cpp MIT, ffmpeg LGPL + source link, model licences + `SOURCE.txt`), `Compare.cmd`, `README.txt` (= `packaging/README-compare.txt`); then zips it to `dist/TextCaption-compare.zip` and prints its size.

Job `windows` (needs `dialect-model`): Vulkan SDK via a pinned setup action; build whisper.cpp `v1.9.6` with the Task 7 Vulkan flags in Release; embed the manifest: `mt.exe -nologo -manifest packaging\utf8.manifest -outputresource:"build\bin\Release\whisper-cli.exe;#1"`; download the `dialect-model` artifact; `python scripts/build_compare.py ...`; **smoke run**: copy the folder to `C:\تجربة نص\TextCaption-compare`, make a 20 s clip from the speech sample as `C:\تجربة نص\مقطع تجربة.mp4` (ffmpeg, a black video + the sample audio), run `Compare.cmd` on it with `TEXTCAPTION_NO_PAUSE=1`, and require: exit 0, `results.txt` exists, run B is `ok` with `cpu`, runs A and D are `ok` (on the runner they fall back to `cpu`, which the note must say), every `ok` run has a non-empty `.srt`. Upload `dist/TextCaption-compare.zip` as artifact `TextCaption-compare` (retention 14 days) and print its size.

- [ ] **Step 1: Write the failing tests** with the fake whisper and a fake `bin/` layout in `tmp_path`, clip in a folder named `"مجلد تجربة"`:

```python
def test_all_runs_write_files_and_results(...):
    reports = compare(clip, root)
    assert [r.status for r in reports] == ["ok", "ok", "ok", "ok"]
    out = clip.parent / f"{clip.stem}_compare"
    assert (out / "A_turbo_graphics_BOM.srt").read_bytes().startswith(b"\xef\xbb\xbf")
    assert "Limit: 40 minutes per hour of audio." in (out / "results.txt").read_text("utf-8")

def test_gpu_failure_does_not_stop_other_runs(...):   # FAKE_WHISPER_FAIL only when "-ng" absent
    statuses = [r.status for r in compare(clip, root)]
    assert statuses[0].startswith("failed:") and statuses[1] == "ok"

def test_missing_dialect_model_is_skipped(...):
    assert compare(clip, root)[2].status == "skipped: model not available"

def test_result_dir_never_overwrites(tmp_path):
    clip = tmp_path / "x.mp3"; clip.touch()
    assert result_dir(clip).name == "x_compare" and result_dir(clip).name == "x_compare (2)"

def test_gpu_run_that_used_cpu_is_flagged():
    text = results_text("x.mp3", 120.0, [RunReport(RUNS[0], "ok", 60.0, "cpu", 30.0, "ar")])
    assert "graphics not used (fell back to CPU)" in text and "30.0" in text

def test_silent_clip_gives_empty_srt_and_no_speech_md(...):  # fake JSON with no words

def test_no_audio_exits_2(...):   # real ffmpeg, video without audio; marked ffmpeg
```

- [ ] **Step 2: Run** `python -m pytest tests/test_compare.py -q` — expect FAIL.
- [ ] **Step 3: Implement** `compare.py`, `run_compare.py` template inside `build_compare.py`, `Compare.cmd`, `README-compare.txt` (Arabic: unzip, drag a 2–3 minute clip of your own speech with a few English words onto `Compare.cmd`, wait, open the `_compare` folder, read the `.md` files, import `A_..._BOM.srt` and `A_....srt` into CapCut and say which shows Arabic correctly, send back `results.txt` only, never the clip).
- [ ] **Step 4: Run** `python -m pytest -q` — PASS; push; `tests` and `compare` workflows green; note the zip size.
- [ ] **Step 5: Commit** `feat: comparison runner and Windows comparison zip`.

---

### Task 10: Review, hand-over

- [ ] **Step 1:** One reviewer subagent reviews the whole branch against the spec and this plan; fix what it finds (each fix with a failing test first); run `python -m pytest -q`; push; CI green.
- [ ] **Step 2:** Download the `TextCaption-compare` artifact (`gh run download`), check it unzips and contains `Compare.cmd`, `bin/whisper-cli.exe`, `models/`.
- [ ] **Step 3:** Give the owner the zip (or the Actions artifact link if too large to send), the steps from `README-compare.txt`, and plainly what was not tested: the graphics chip (CI has no GPU), the real speed on the laptop, dialect accuracy, CapCut import.
- [ ] **Step 4:** Open a PR from `feat/textcaption-v1` with what was built, test results and the not-tested list. Do not merge.
