# Usability and speed improvements (Design)

The owner asked for suggestions that make the app easier or faster, picked all but two
(a custom word list and a fixed language), and asked to do them easiest first, one at a
time, without stopping (owner: "ابدا ولا توقف"). Agreed order:

1. Clicking the "done" toast opens the folder.
2. A small settings file: caption line length, and a "fast" switch (greedy decoding).
3. Right-click a whole folder.
4. A stop button in the progress toast.
5. A lighter turbo model (needs a comparison build: after the owner's current test).
6. The script mode's model, base or small (from the owner's current test).
7. Resuming a file where the graphics chip failed (hardest; only if failures turn out common).

## 1. Clicking "done" opens the folder (approved by the owner)

- The final toast ("تم: درس 1.srt" / "تم استخراج النص من 3 ملف") opens the folder of the
  last finished file in Explorer when clicked. With several folders: the last file's folder.
- Progress and error toasts do nothing when clicked.
- The folder, not the file: Windows usually has no program for `.srt`, and from the folder
  the file can be dragged into CapCut.
- How: the toast's launch action is a link of the app's own type, `textcaption-open:` plus
  the folder path, registered on install (`run.py --open`, which opens folders only). A
  plain `file:` link may be decoded with the wrong code page for Arabic folder names.

## 2. A settings file (builder's calls; the owner asked not to stop for questions)

- `%LOCALAPPDATA%\TextCaption\settings.txt`: kept across updates, created with the
  defaults and short Arabic explanations the first time it is needed.
- Opened from the menu of audio/video files: a fourth sub-item **الإعدادات** opens it in Notepad.
  Read whatever Notepad saved it as (UTF-8, "Unicode", "ANSI").
- Format: `key = value` lines, `#` comments.
  - `line_length` (default 42; 20 to 80): characters per caption line. About 30 suits
    vertical phone videos.
  - `fast` (default لا): نعم = greedy decoding, about 10% faster with slightly lower
    accuracy (comparison round 2). Applies to both modes.
  - Yes/no accepts نعم/لا/yes/no/true/false/1/0.
- Read at the start of every file, so a change applies to the next file.
- A wrong value falls back to its default and is noted in log.txt; it never stops a job.

## 3. Right-click a folder (builder's calls)

- Right-click a folder → **استخراج النص** → the same three choices (srt, md, both).
  Registered under `HKCU\Software\Classes\Directory\shell\TextCaption`; uninstall removes it.
- Only the audio/video files directly in that folder are done (not subfolders, which could
  hold far more than intended), in name order, through the normal queue.
- Files that already have the chosen output (e.g. `درس 1.srt` for srt), or are still waiting
  in the queue, are skipped, so the folder can be right-clicked again after adding new
  lectures without making "(2)" copies. "Both" with only the `.srt` there makes just the `.md`.
- A folder with nothing to do gets a toast: `ما فيه ملفات جديدة في المجلد`.

## 4. Stop (builder's calls)

- A stop button inside the toast needs the toast library's interactive mode, which needs
  its own registration with Windows and cannot be clicked in CI. Instead: a **إيقاف**
  item at the end of the right-click menu (files and folders). It stops the file being
  worked on (whisper-cli is closed within about a second) and cancels the files waiting.
- Nothing half-written is left: outputs are only written when a file is finished.
- Toasts: `جارٍ الإيقاف…`, then `تم الإيقاف` (with how many files were already done, if
  any). When nothing is running: `ما فيه شغل الحين`.
- How: `--stop` leaves a stop file with the time in the app's data folder, only while the
  worker holds its lock. The worker checks it every second while whisper-cli runs and
  before each file, and removes it when it finishes. Only files queued before the stop are
  cancelled: a file right-clicked after إيقاف still runs.

## Polish (the deferred minors from the reviews; builder's calls)

Folder mode:
- Hidden and temporary files are skipped: names starting with "." (macOS "._x.mp4" on
  USB sticks) or "~", and files with the Windows hidden or system attribute.
- Name order is Explorer's: "درس 2" before "درس 10".
- A folder that can't be read: toast `تعذّر قراءة المجلد`, not "خطأ غير متوقع".
- The folder menu also has الإعدادات.

Toasts:
- After a stop, failures from earlier in the batch are still listed.
- Script mode on a file with no speech says `لا يوجد كلام في الملف`, not "the script does
  not match".

Settings:
- Keys ignore letter case (`Line_Length`); a value moved into 20-80 is noted in the log.

Captions:
- Connector words written with diacritics or tatweel ("فِي", "لـكن") count as connectors.

Script mode:
- The selected files' full paths are worked out before checking their extensions (Explorer
  can pass short 8.3 names for long paths).

Docs:
- README-ar: what the folder mode skips; uninstall leaves `%LOCALAPPDATA%\TextCaption`
  (log and settings) to delete by hand.

## 5. A lighter turbo model: comparison build (builder's calls)

- Candidate: Whisper large-v3-turbo quantized to 5 bits (`ggml-large-v3-turbo-q5_0.bin`,
  about 550 MB against 870 MB for the 8-bit model in use), from the same pinned Hugging
  Face commit. The laptop's integrated graphics share the 8 GB of RAM, so a smaller model
  may be faster and leaves more memory; it may also be a little less accurate.
- The test build carries both. Every right-click file (srt, md or both) is done by each
  model in turn and written as `<name> (q8).srt` / `<name> (q5).srt` (and `.md`), plus
  `<name> (model timing).txt` with each model's time, minutes per hour of speech and
  device. This takes about twice as long: test build only.
- The owner compares accuracy (as in round 2) and speed; the release keeps one model.
- Captions from a script are unchanged (they use the small models).
- In the comparison each model tries the graphics chip, whatever an earlier failure says,
  and the timing file says `device=cpu (graphics failed)` when it had to fall back. The
  progress toasts name the model ("درس.mp4 (q5): 40%"). The folder mode counts
  `<name> (q8).srt` as done.
- For the release that keeps one model: drop the other from `MAIN_MODELS`,
  `build_portable.MODELS` and the Windows CI checks (which then expect plain names again).

## 7. Carrying on after a graphics failure (the owner asked for it as a precaution)

- Before: if whisper-cli failed on the graphics chip, the whole file was redone on the CPU.
  A failure at minute 40 of an hour cost 40 minutes of work again.
- Now: whisper-cli prints each word with its times as soon as it is heard
  (`[00:01:02.340 --> 00:01:02.900]  word`, flushed after each one). Those words are kept.
  The CPU then gets only the audio after the last kept word (a cut copy of the WAV, so
  speech detection works as usual), and its times are moved back by the cut.
- The rest keeps the language whisper detected at the start (`auto-detected language: ar` in
  its log); left to guess again, a stretch with many English words could switch the language.
- Progress carries on from whisper's last percent: the CPU's 0-100 % covers only the rest.
- The rest's segments are shifted and read together with the heard ones, so punctuation at the
  start of the rest still joins the word before it.
- If it fails less than a second before the end, no CPU run and no "going on with the CPU"
  toast: the heard words are used, and the failure is not remembered.
- Trade-off: words heard on a graphics chip that was about to fail are trusted. Nothing in
  whisper.cpp suggests they are worse, but if odd text shows up just before a failure, this is why.
- If nothing was heard yet, the whole file goes to the CPU, as before.
- The live words are parsed into the same shape as whisper-cli's JSON and go through the
  same filter (tags, music). A test on the real whisper-cli (Linux and Windows CI) checks the
  live words equal the JSON words.
- Not covered: an Arabic word cut exactly at the failure (whisper starts every 30-second
  window after the last full word, so this should not happen).
