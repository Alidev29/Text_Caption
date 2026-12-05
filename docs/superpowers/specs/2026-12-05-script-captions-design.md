# Captions from a ready script (Design)

## Intent

The owner often records a video while reading a script they wrote. For those videos they
don't want Whisper's text: they want an `.srt` whose words are **their script**, timed to
when each part is said, ready for CapCut. The script may be in Modern Standard Arabic
while they speak it in Gulf dialect, so some words sound different from how they are
written. It must be **faster** than the normal transcription.

## Goals

- Select one video or audio file **and** one `.txt` script together in Explorer → right-click
  → **إرسال إلى (Send to) ← كابشن من سكربت** → `<media name>.srt` appears next to the media.
  The two files may have different names (owner).
- Caption text is the script's text, exactly as written (spelling, hamza, punctuation),
  except notes in square brackets `[ ]`, which are left out.
- Script sentences the owner skipped while recording are **left out** of the captions (owner).
- Speech that is not in the script gets **no captions** (owner): the text comes only from the script.
- Noticeably faster than the normal mode (which takes about 33 min per hour of speech).
- Lines follow the existing caption rules: at most 42 characters, at most 6 s, no line
  ending with a connector word.

## Non-goals

- `.md` output (the owner already has the script).
- Word documents (`.docx`): the script is a `.txt` file (owner).
- Fixing the script's spelling, or translating.

## Anti-goals

- A caption shown before or after its words are said (more than about half a second off).
- A skipped sentence flashing on screen for a moment.
- Overwriting an existing `.srt` (same rule as the app: `name (2).srt`).
- Anything sent over the network.

## How the owner uses it

```
Explorer: select  "درس 1.mp4"  +  "سكربت الدرس.txt"
right-click → إرسال إلى → كابشن من سكربت
toasts: "جارٍ تجهيز الكابشن: درس 1.mp4"  …  "تم: درس 1.srt"
```

Wrong selection (two videos, no `.txt`, three files…) → toast
`حدد ملف فيديو أو صوت واحد وملف سكربت txt واحد` and nothing else happens.

## Approaches (owner picked A)

- **A. Small Whisper model + matching (chosen).** A small Whisper model (several times
  faster than turbo) listens to the audio and gives words with times. Its mistakes don't
  reach the captions: the script's words are matched to the heard words with a forgiving
  comparison, and take their times. Copes with dialect and with skipped or added speech.
  Adds about 150-250 MB to the zip. Uses the tools the app already has.
- B. Forced alignment (a model that fits the script's letters onto the audio directly):
  fastest and most exact per word, but adds about 1.5 GB (PyTorch and a model), and when
  the owner leaves the script it forces text onto the wrong audio. Not chosen.
- C. Silences only (spread the script's sentences over the speech by length): almost
  instant, but one extra pause or skipped sentence shifts everything after it. Not chosen.

**How the files reach the app (owner picked "Send to"):** Explorer runs a right-click menu
item once per selected file, so two files would arrive in two separate runs. The
"Send to" menu passes all selected files to one run, for any mix of file types. The
install adds a shortcut named `كابشن من سكربت` to the user's Send to folder
(`%APPDATA%\Microsoft\Windows\SendTo`); uninstall removes it. A direct item in the
right-click menu was considered and set aside: it needs the two runs to find each other,
which can go wrong.

## How one job works

```
check the selection    one media file (the app's extensions) + one .txt
read the script        UTF-8 (with or without BOM), UTF-16 (Notepad "Unicode"), else Windows Arabic (cp1256)
audio                  ffmpeg → 16 kHz mono WAV (as now)
heard words            whisper-cli with the small model, graphics chip first, CPU fallback (as now)
match                  script words ↔ heard words (below)
lines                  split the timed script words into caption lines (existing rules)
write                  <media stem>.srt next to the media, never over an existing file
```

The job goes through the app's queue like any other, so it waits its turn behind
right-click jobs and shows progress toasts.

### Matching (the core)

The owner mostly rephrases the script a little while recording ("in general I rephrase it,
but not by much"), and wants the original script text kept, timed to their speech (owner).
So matching works per **sentence** more than per word: each script sentence gets the time
of the speech that corresponds to it, and the words that do match fix where it starts and
ends. Inside a sentence, its caption lines share its time in proportion to their length.


- Both sides are compared in a plain form: no diacritics or tatweel, hamza forms → ا,
  ة → ه, ى → ي, no punctuation, lower case. The caption keeps the script's own spelling.
- The two word lists are lined up in order (sequence alignment). Two words count as a
  match when they are the same in plain form, or close enough letter-by-letter (so
  "اريد"/"ابغى" will not match, but "اللي"/"الي", "الموضوع"/"موضوع" will). The anchors
  are the matched words.
- A script word that matched takes its heard word's start and end.
- Script words between two anchors:
  - if there is speech between those anchors (the owner said that part, maybe in other
    words), they share that stretch of time in proportion to their length;
  - if there is no speech there (the owner skipped it), they are dropped.
  When unsure, a caption for something said in other words beats a missing caption.
- Stumbles (owner): the owner may repeat two or three words and carry on; they don't
  redo whole sentences. Repeated words simply fall inside the sentence's time span; no
  special handling for retakes.
- Speech with no script words in it gets no captions.
- If almost nothing matches (wrong script for this video), the job fails with the toast
  `السكربت ما يطابق الكلام في المقطع`.

### Lines

A single line break in the script does not start a new caption line; only a blank line
(a new paragraph) does (owner). Everything else follows the existing caption rules: at
most 42 characters, and connector words move to the next line.

The existing caption rules apply to the timed script words. The script adds two things
Whisper's output did not have: its punctuation (the rule "break after punctuation once the
line is half full" now has something to work with) and its line breaks (a new paragraph
in the script always starts a new caption line).

## Notes in the script

Notes the owner does not say (e.g. "[لقطة شاشة للروبوت]") go in **square brackets**
(owner asked for one bracket type; the builder picked `[ ]`, rare in ordinary Arabic text).
Text inside `[ ]` is removed before matching and never appears in the captions. Round
brackets `( )` are ordinary script text and stay.

```
script:   اليوم بتكلم عن الروبوتات [لقطة شاشة للروبوت] وكيف تشتغل
caption:  اليوم بتكلم عن الروبوتات وكيف تشتغل
```

## Speed

Target: at most about 10 minutes per hour of speech on the owner's laptop.

**The model is picked on the owner's laptop first (owner agreed):** the first test zip
carries two small models, and the Send to item writes one `.srt` per model
(`<name> (base).srt`, `<name> (small).srt`) plus their times. The owner picks; the release
zip carries one model. If neither model meets both the timing and the speed target,
correct timing wins over speed (owner).

## Testing

- Unit tests for reading scripts in each encoding, the selection check, plain-form
  comparison, the matching (exact, dialect differences, skipped sentence dropped, extra
  speech ignored, wrong script rejected), and lines with script punctuation and paragraphs.
- CI with the real program and model: a public English speech sample and its known text
  as the script; every caption's time is inside the audio and in order.
- Windows CI: the Send to shortcut is created on install and removed on uninstall; one run
  with two files writes the `.srt`.
- Owner: a real video with its script, including a skipped sentence; timing in CapCut.

## Left to the builder

- Which two small models go into the test zip (e.g. Whisper base and small, multilingual,
  quantized, from the same pinned Hugging Face source).
- Whether to pass part of the script as Whisper's prompt (it may make heard words closer
  to the script).
- The "close enough" threshold and how much "no speech" means a skipped part.
- How the Send to shortcut is created (e.g. a PowerShell one-liner with WScript.Shell).
