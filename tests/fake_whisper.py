"""Stands in for whisper-cli in tests.

Env: FAKE_WHISPER_JSON  file copied to <-of>.json
     FAKE_WHISPER_FAIL  "1": always fail, "gpu": fail unless -ng is given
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

args = sys.argv[1:]
if os.environ.get("FAKE_WHISPER_LOG"):
    with open(os.environ["FAKE_WHISPER_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(args, ensure_ascii=False) + "\n")
gpu = "-ng" not in args
fail = os.environ.get("FAKE_WHISPER_FAIL", "")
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
    shutil.copyfile(os.environ["FAKE_WHISPER_JSON"], out_prefix + ".json")
