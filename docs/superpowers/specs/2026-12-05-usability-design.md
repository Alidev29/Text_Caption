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
- How: the toast's launch action is the folder's `file:` URI (windows-toasts
  `Toast.launch_action`), so it works after the app has exited.
