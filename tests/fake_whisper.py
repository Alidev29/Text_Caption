"""Stands in for whisper-cli in tests.

Env: FAKE_WHISPER_JSON  file copied to <-of>.json
     FAKE_WHISPER_CPU_JSON  copied instead of FAKE_WHISPER_JSON when -ng is given
     FAKE_WHISPER_FAIL  "1": always fail, "gpu": fail unless -ng is given,
                        "gpu-mid": unless -ng is given, print the detected language (with -l auto),
                        FAKE_WHISPER_GPU_PERCENT progress (if set) and FAKE_WHISPER_HEARD words, then fail
     FAKE_WHISPER_WAV_LOG   each call appends the length of its -f WAV (seconds) here
     FAKE_WHISPER_LOG   each call's argv is appended here as one JSON line
     FAKE_WHISPER_SLEEP seconds to wait before finishing
     FAKE_WHISPER_TIMINGS "1": print whisper_print_timings lines
     FAKE_WHISPER_BAD_JSON "1": exit 0 but write a truncated JSON file
     FAKE_WHISPER_PROGRESS "1": print progress lines (25, 50, 75, 100 %)
"""
import json
import os
import shutil
import sys
import time
import wave


def print_words(json_path, count=None):
    """Each word as whisper-cli prints it while it works: "[00:00:01.200 --> 00:00:01.500]  text"."""
    doc = json.loads(open(json_path, "rb").read().decode("utf-8", errors="replace"), strict=False)
    for seg in doc["transcription"][:count]:
        stamps = [f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"
                  for ms in (seg["offsets"]["from"], seg["offsets"]["to"])]
        sys.stdout.buffer.write(f"[{stamps[0]} --> {stamps[1]}]  {seg['text']}\n".encode("utf-8"))
        sys.stdout.flush()


args = sys.argv[1:]
if os.environ.get("FAKE_WHISPER_LOG"):
    with open(os.environ["FAKE_WHISPER_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(args, ensure_ascii=False) + "\n")
gpu = "-ng" not in args
if os.environ.get("FAKE_WHISPER_WAV_LOG"):
    with wave.open(args[args.index("-f") + 1]) as w, open(os.environ["FAKE_WHISPER_WAV_LOG"], "a") as log:
        log.write(f"{w.getnframes() / w.getframerate()}\n")
json_path = os.environ["FAKE_WHISPER_JSON"]
if not gpu and os.environ.get("FAKE_WHISPER_CPU_JSON"):
    json_path = os.environ["FAKE_WHISPER_CPU_JSON"]
fail = os.environ.get("FAKE_WHISPER_FAIL", "")
if fail == "gpu-mid" and gpu:
    if args[args.index("-l") + 1] == "auto":
        print("whisper_full_with_state: auto-detected language: ar (p = 0.970000)", file=sys.stderr, flush=True)
    if os.environ.get("FAKE_WHISPER_GPU_PERCENT"):
        print(f"whisper_print_progress_callback: progress = {os.environ['FAKE_WHISPER_GPU_PERCENT']}%",
              file=sys.stderr, flush=True)
    print_words(json_path, int(os.environ["FAKE_WHISPER_HEARD"]))
    print("ggml_vulkan: device lost", file=sys.stderr)
    sys.exit(1)
if fail == "crash":
    sys.exit(0xC0000005 if sys.platform == "win32" else 139)  # silent crash
if fail == "1" or (fail == "gpu" and gpu):
    print("ggml_vulkan: device lost\nwhisper_full: failed to encode", file=sys.stderr)
    sys.exit(1)
print("whisper_backend_init_gpu: using Vulkan0 backend" if gpu else "whisper_backend_init: no GPU", file=sys.stderr)
time.sleep(float(os.environ.get("FAKE_WHISPER_SLEEP", "0")))
if os.environ.get("FAKE_WHISPER_PROGRESS") == "1":
    for p in (25, 50, 75, 100):
        print(f"whisper_print_progress_callback: progress = {p:3d}%", file=sys.stderr, flush=True)
if os.environ.get("FAKE_WHISPER_TIMINGS") == "1":
    print("whisper_print_timings:     load time =  1500.00 ms", file=sys.stderr)
    print("whisper_print_timings:    total time = 31500.00 ms", file=sys.stderr)
out_prefix = args[args.index("-of") + 1]
if os.environ.get("FAKE_WHISPER_BAD_JSON") == "1":
    open(out_prefix + ".json", "w").write('{"transcription": [')
else:
    print_words(json_path)
    shutil.copyfile(json_path, out_prefix + ".json")
