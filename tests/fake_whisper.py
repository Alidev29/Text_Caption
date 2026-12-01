"""Stands in for whisper-cli in tests.

Env: FAKE_WHISPER_JSON  file copied to <-of>.json
     FAKE_WHISPER_FAIL  "1": always fail, "gpu": fail unless -ng is given
     FAKE_WHISPER_LOG   each call's argv is appended here as one JSON line
"""
import json
import os
import shutil
import sys

args = sys.argv[1:]
if os.environ.get("FAKE_WHISPER_LOG"):
    with open(os.environ["FAKE_WHISPER_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(args, ensure_ascii=False) + "\n")
gpu = "-ng" not in args
fail = os.environ.get("FAKE_WHISPER_FAIL", "")
if fail == "1" or (fail == "gpu" and gpu):
    print("ggml_vulkan: device lost\nwhisper_full: failed to encode", file=sys.stderr)
    sys.exit(1)
print("whisper_backend_init_gpu: using Vulkan0 backend" if gpu else "whisper_backend_init: no GPU", file=sys.stderr)
out_prefix = args[args.index("-of") + 1]
shutil.copyfile(os.environ["FAKE_WHISPER_JSON"], out_prefix + ".json")
