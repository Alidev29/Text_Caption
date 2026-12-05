"""Pinned downloads: every file is fixed by URL (with a commit or tag) and SHA-256.

    python scripts/fetch.py NAME DIR     download NAME into DIR (checked), print its path
    python scripts/fetch.py --pins DIR   CI helper: print current Hugging Face commits and hashes
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

# whisper.cpp release used everywhere (tag and the commit it points to).
WHISPER_TAG = "v1.9.6"
WHISPER_COMMIT = "96ec4d9823e9d0211944172da35f9f29134af990"

# Hugging Face files are pinned to a repo commit, never to "main".
HF_WHISPER_COMMIT = "5359861c739e955e79d9a303bcbc70fb988958b1"  # ggerganov/whisper.cpp
HF_VAD_COMMIT = "9ffd54a1e1ee413ddf265af9913beaf518d1639b"      # ggml-org/whisper-vad

FILES = {
    # Main model: Whisper large-v3-turbo, 8-bit (MIT).
    "turbo": (f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{HF_WHISPER_COMMIT}/ggml-large-v3-turbo-q8_0.bin",
              "317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1"),
    # Lighter 5-bit turbo, for the comparison build (MIT).
    "turbo_q5": (f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{HF_WHISPER_COMMIT}/ggml-large-v3-turbo-q5_0.bin",
                 "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"),
    # Small multilingual model, only for CI tests.
    "tiny": (f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{HF_WHISPER_COMMIT}/ggml-tiny.bin",
             "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21"),
    # Small multilingual models for captions from a script (MIT): the test zip carries both,
    # the owner picks one.
    "base": (f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{HF_WHISPER_COMMIT}/ggml-base-q8_0.bin",
             "c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9"),
    "small": (f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{HF_WHISPER_COMMIT}/ggml-small-q8_0.bin",
              "49c8fb02b65e6049d5fa6c04f81f53b867b5ec9540406812c643f177317f779f"),
    # Silero voice detection for whisper.cpp (MIT).
    "vad": (f"https://huggingface.co/ggml-org/whisper-vad/resolve/{HF_VAD_COMMIT}/ggml-silero-v5.1.2.bin",
            "29940d98d42b91fbd05ce489f3ecf7c72f0a42f027e4875919a28fb4c04ea2cf"),
    # 11 s of public-domain speech (J. F. Kennedy, 1961), 16 kHz mono.
    "sample": (f"https://raw.githubusercontent.com/ggml-org/whisper.cpp/{WHISPER_TAG}/samples/jfk.wav",
               "59dfb9a4acb36fe2a2affc14bacbee2920ff435cb13cc314a08c13f66ba7860e"),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
        while block := r.read(1 << 20):
            f.write(block)


def fetch_pinned(url: str, expected: str, cache: Path) -> Path:
    """Download url into cache once; refuse it unless its SHA-256 matches.

    An empty expected hash downloads, prints the real hash and stops: nothing unpinned is used.
    """
    cache.mkdir(parents=True, exist_ok=True)
    dest = cache / url.rsplit("/", 1)[-1]
    if not dest.exists():
        part = dest.with_name(dest.name + ".part")
        _download(url, part)
        part.replace(dest)
    actual = sha256(dest)
    if not expected:
        raise SystemExit(f"not pinned yet: {url}\n  sha256 = {actual}")
    if actual != expected:
        dest.unlink()
        raise SystemExit(f"checksum mismatch for {dest.name}: refusing to use it")
    return dest


def _print_pins(cache: Path) -> None:
    """Print the current commit of each Hugging Face repo and the SHA-256 of each file there."""
    cache.mkdir(parents=True, exist_ok=True)
    commits = {}
    for repo in ("ggerganov/whisper.cpp", "ggml-org/whisper-vad"):
        with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}", timeout=60) as r:
            commits[repo] = json.load(r)["sha"]
        print(f"{repo} commit {commits[repo]}")
    for name, (url, _) in FILES.items():
        for repo, commit in commits.items():
            url = url.replace(f"{repo}/resolve//", f"{repo}/resolve/{commit}/")
        dest = cache / url.rsplit("/", 1)[-1]
        if not dest.exists():
            _download(url, dest)
        print(f"{name} sha256 {sha256(dest)}  {url}")


def main(argv: list[str]) -> int:
    if argv[:1] == ["--pins"]:
        _print_pins(Path(argv[1]))
        return 0
    name, folder = argv
    url, expected = FILES[name]
    print(fetch_pinned(url, expected, Path(folder)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
