"""Choose the Gulf/Saudi Arabic Whisper model for comparison run C.

Takes the first candidate that allows commercial use and has original (Transformers)
weights, which whisper.cpp's converter needs. Prints "<model id> <commit>" or "NONE".
"""

import json
import sys
import urllib.error
import urllib.request
from typing import Callable

# Most promising first (dialect coverage, size), from the design's research.
CANDIDATES = [
    "VARabic/whisper-medium-finetuned-sada-asr",  # Saudi speech (SADA), Whisper medium
    "VohoAI/whisper-saudi-small",                 # Najdi, Hijazi, Khaleeji; Whisper small
    "VohoAI/voho-saudi-stt-small",
    "scriptvox/whisper-small-ar",                 # Gulf/Emirati; may be CTranslate2 only
]

# Licences that allow commercial use of the outputs.
ALLOWED_LICENCES = {"mit", "apache-2.0", "cc-by-4.0", "bsd-3-clause"}
WEIGHTS = {"model.safetensors", "pytorch_model.bin"}


def qualifies(info: dict) -> bool:
    licence = str((info.get("cardData") or {}).get("license", "")).lower()
    files = {s["rfilename"] for s in info.get("siblings", [])}
    return licence in ALLOWED_LICENCES and "config.json" in files and bool(files & WEIGHTS)


def pick(fetch_info: Callable[[str], dict | None]) -> tuple[str, str] | None:
    for model_id in CANDIDATES:
        info = fetch_info(model_id)
        if info and qualifies(info):
            return model_id, info["sha"]
    return None


def hub_info(model_id: str) -> dict | None:
    try:
        with urllib.request.urlopen(f"https://huggingface.co/api/models/{model_id}", timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:  # gone, private or gated: not usable
        print(f"{model_id}: HTTP {exc.code}", file=sys.stderr)
        return None


if __name__ == "__main__":
    for model_id in CANDIDATES:  # show why each one was or was not taken
        i = hub_info(model_id)
        if i:
            print(f"{model_id}: license={(i.get('cardData') or {}).get('license')} "
                  f"files={[s['rfilename'] for s in i.get('siblings', [])]}", file=sys.stderr)
    choice = pick(hub_info)
    print(f"{choice[0]} {choice[1]}" if choice else "NONE")
