# Text Caption — Right-click speech-to-text for Windows (Design)

Name chosen by the owner: **Text Caption** (code and folders: `TextCaption`). GitHub repo:
`TextCaption`, created by the owner as with AudioClean.

## Intent

A local Windows tool, in the same family as BgRemover and AudioClean: right-click an
audio or video file and get its words as text, fully offline. Personal use by the owner,
who will probably also share it on GitHub as with the other two tools.

Two real uses, from the owner:

1. **Lectures and explainer videos**: get the spoken explanation as text to read and study.
2. **The owner's own videos**: get timed captions to import into **CapCut desktop**
   (Captions → Add Captions → `.srt`). CapCut's own auto captions now need Pro, or are
   limited on the free plan, which is part of why a local tool is worth it.

Speech is mostly **Gulf Arabic dialect**, sometimes English or mixed. The owner wants
the **best accuracy** at a reasonable speed: **an hour of recording must take at most
40 minutes** on the owner's laptop (owner's limit). Accuracy is chosen within that speed
limit, not above it. The owner allows using the laptop's graphics chip if it is faster.

## Goals

- Right-click one or more audio/video files → "استخراج النص" → next to each original:
  - `<name>.srt`: captions for CapCut. Short lines, each shown while it is being said.
  - `<name>.md`: readable text in paragraphs, with a `[mm:ss]` time before each paragraph
    so the owner can jump back to that part of the lecture.
- Both files come from one transcription pass, so the menu has a single item and no
  choices (our call).
- Arabic, English and mixed speech; the spoken language is detected automatically.
- Owner's laptop: Ryzen 7 5700U (integrated Radeon Vega 8 graphics), 8 GB RAM, no NVIDIA.
- Uses the integrated graphics when it works and is faster; otherwise falls back to the
  CPU by itself, so the tool also works on other people's PCs.
- Install, update and uninstall exactly like AudioClean: one portable zip, double-click
  `TextCaption.cmd`, installs to `%LOCALAPPDATA%\Programs\TextCaption`, replaces an older
  version.

## Non-goals (v1)

- Burning captions into the video picture (CapCut does the styling).
- Translation, summaries, speaker names ("who said what").
- Live transcription, macOS.
- A caption editor. Corrections are made in CapCut after import.

## Anti-goals (a failure even if it "works")

- Taking longer than 40 minutes for an hour of speech on the owner's laptop.
- Invented text during silence or music (a known Whisper failure).
- Captions that drift out of time with the speech, or lines too long to read on a phone.
- English words silently translated into Arabic, or Arabic spoken words written as
  English. Mixed speech must keep each word in the language it was spoken in, as far as
  the model allows.
- Anything sent over the network while processing.
- Overwriting an existing `.srt`/`.md` the owner may have edited.
- A PC whose graphics driver fails getting an error instead of a (slower) result.

## Input: audio and video

The owner asked whether feeding audio is better than video. It is not: ffmpeg pulls the
audio out of a video in a few seconds, and the model only ever sees audio, so accuracy and
speed are the same. **Both are accepted** (same extension list as AudioClean) so the owner
can skip the extra extraction step; this is our call, the owner can ask for audio only.

## Approaches considered

1. **Python app + faster-whisper (CTranslate2)** — first recommendation. Good word
   timestamps and voice detection, but **CPU only on this laptop** (no AMD graphics
   support). Expected 20–40 minutes per hour of speech on the CPU: right on the limit.
2. **Python app + whisper.cpp command-line program with its Vulkan backend** — **chosen**
   after the owner allowed the graphics chip and set the 40-minute limit. Vulkan runs on
   AMD integrated graphics; reports on similar AMD chips show several times the CPU speed
   (unverified on Vega 8 under Windows, so it is measured first). The same program runs on
   the CPU when Vulkan is missing or fails. It also has Silero voice detection and writes
   full JSON with per-token timestamps, so our Python code does the line splitting itself
   (the control that approach 1 offered). Shape is like AudioClean: Python drives a
   bundled program (as with deep-filter) plus ffmpeg.
3. **Cloud speech services** — rejected: uploads the owner's recordings and costs money,
   the opposite of this tool's point.

## Comparison build first

Two things can only be judged on the owner's laptop and voice: how fast the graphics chip
really is, and which model writes the owner's dialect best. So the first deliverable is a
**comparison build** (as in AudioClean): a zip the owner runs on a 2–3 minute clip of their
own speech with a few English words mixed in (our call). The clip never leaves the PC. It
produces one `.srt` and `.md` per run, plus a small table of measured times:

| Run | Model | Device |
|---|---|---|
| A | Whisper large-v3-turbo (~1.6 GB) | graphics (Vulkan) |
| B | Whisper large-v3-turbo | CPU only |
| C | A Gulf-Arabic fine-tune of Whisper, small or medium size | graphics (Vulkan) |

- **Whisper large-v3 (full) is excluded:** published CPU numbers put it at 2–3× slower than
  real time on a Ryzen 7. It is only added to the comparison if run A shows the graphics
  chip is fast enough to carry it inside 40 minutes per hour.
- Candidate C must allow commercial use and have original (Transformers) weights that
  whisper.cpp's converter accepts; the builder picks the best one that qualifies (e.g.
  ScriptVox `whisper-small-ar`, Apache-2.0, if its weights can be converted). If none
  qualifies, run C is dropped and the owner is told.
- The owner picks the most accurate run that meets 40 minutes per hour, and imports one
  `.srt` into CapCut to check timing and Arabic display.
- **One model per install (our call):** no switching by language, which would double the
  download and RAM use on an 8 GB laptop.
- **Order (our call):** the full app waits for the comparison result. If nothing meets
  both the accuracy and the speed bar, we stop and go back to the owner with options.

## How one file is processed

```
ffprobe     → has an audio stream? (no audio → toast, no output)
ffmpeg      → temp 16 kHz mono 16-bit WAV (what whisper.cpp reads)
whisper-cli → Vulkan if it works, else CPU; VAD on; language auto;
              full JSON with token timestamps; progress printed → toast "35%"
captions    → split into lines (rules below) → <name>.srt (UTF-8)
paragraphs  → join segments into paragraphs at long pauses → <name>.md
write       → temp name, then rename; if the name exists, add " (2)" etc.
```

- **GPU fallback:** if the Vulkan run fails (no device, driver error, out of memory), the
  same file is run again on the CPU and the log says why. Whether the GPU worked is
  remembered, so a PC with a broken driver does not try it again on every file
  (builder's design).
- Long files: whisper.cpp reads the whole WAV (1 hour ≈ 115 MB at 16 kHz mono 16-bit),
  which fits in memory; no chunking needed unless the comparison shows otherwise.
- Integrated graphics share the 8 GB RAM; turbo at q8 or f16 must fit alongside Windows.
  The builder picks the quantization that keeps accuracy and fits.

### Caption lines (`.srt`)

- At most ~42 characters per line, one line per caption, at most ~6 s on screen
  (builder tunes these on the owner's clip).
- Lines break at pauses and punctuation first, never inside a word.
- Timings come from the tokens' own timestamps, not from the 30 s windows.
- UTF-8; with or without BOM, whichever CapCut shows Arabic correctly with (checked by the
  owner in the comparison build).

### Readable text (`.md`)

```
# <file name>

[00:00] أول فقرة من الكلام…

[02:14] الفقرة التالية تبدأ بعد وقفة طويلة…
```

## Components and licences

| Part | Licence |
|---|---|
| whisper.cpp (`whisper-cli`, Vulkan build) | MIT |
| Whisper weights (OpenAI), in ggml format | MIT |
| Silero VAD (ggml, used by whisper.cpp) | MIT |
| ffmpeg (LGPL shared build, as AudioClean) | LGPL v2.1+ |
| Python 3.11 embeddable | PSF |

Upstream whisper.cpp does not publish Windows Vulkan binaries, so CI builds `whisper-cli`
from a pinned release tag with the Vulkan SDK. The Vulkan runtime comes with the AMD,
Intel and NVIDIA graphics drivers on Windows. Every download (source tag, model files,
ffmpeg) is pinned by SHA-256, as in AudioClean.

## The app (copied from AudioClean and adapted)

`paths`, `jobqueue`, `notify` (Arabic toasts), `shellmenu` (one menu item, no cascade),
`console`, `cli` (install/update/uninstall, model download at install as in BgRemover),
`tools`, `probe`, `formats`. New: `transcribe` (runs whisper-cli, GPU then CPU fallback,
reads its JSON), `captions` (line splitting and SRT writing), `markdown` (paragraphs).

## Testing

- Unit tests: SRT formatting (numbering, `HH:MM:SS,mmm`), line splitting on token lists
  (Arabic, English, mixed), paragraph splitting, JSON parsing, GPU→CPU fallback with a fake
  `whisper-cli`, output naming, menu entries.
- CI with the real program and model on a public speech sample (CPU; CI runners have no
  GPU): words come out, timestamps are inside the audio's length and in order, silence
  produces no text.
- Windows CI: the full portable flow, as AudioClean (CPU path).
- **Not testable in CI:** the Vulkan path and real speed. Both come from the owner's
  laptop: the comparison build, then a 1-hour check before release.
- The owner's own clips are never uploaded to GitHub or CI.

## Left to the builder

- whisper.cpp release tag, Vulkan build flags, DLL check on a clean Windows.
- Line-length and pause thresholds (tuned on the owner's comparison clip).
- Whether to pass an initial prompt to keep English words in Latin letters; test it in
  the comparison build.
- Model quantization; where models are downloaded from at install, and resuming a broken
  download.
- How the "GPU works on this PC" result is stored and reset (e.g. after a driver update).

## Open before release

- The model and device, picked by the owner from the comparison build.
