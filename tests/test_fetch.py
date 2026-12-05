import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch  # noqa: E402


def _serve(monkeypatch, content: bytes):
    def fake_download(url, dest):
        dest.write_bytes(content)
    monkeypatch.setattr(fetch, "_download", fake_download)


def test_matching_hash_is_used(tmp_path, monkeypatch):
    _serve(monkeypatch, b"abc")
    good = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert fetch.fetch_pinned("https://x/y/file.bin", good, tmp_path).read_bytes() == b"abc"


def test_wrong_hash_is_refused_and_deleted(tmp_path, monkeypatch):
    _serve(monkeypatch, b"abc")
    with pytest.raises(SystemExit, match="checksum mismatch"):
        fetch.fetch_pinned("https://x/y/file.bin", "0" * 64, tmp_path)
    assert not (tmp_path / "file.bin").exists()


def test_unpinned_file_is_never_used(tmp_path, monkeypatch):
    _serve(monkeypatch, b"abc")
    with pytest.raises(SystemExit, match="not pinned yet"):
        fetch.fetch_pinned("https://x/y/file.bin", "", tmp_path)


def test_hugging_face_urls_are_pinned_to_a_commit():
    for url, _ in fetch.FILES.values():
        assert "/resolve/main/" not in url


def test_every_file_is_pinned():
    for url, sha in fetch.FILES.values():
        assert len(sha) == 64, url


def test_the_two_script_models_are_pinned():
    for name in ("base", "small"):
        url, sha = fetch.FILES[name]
        assert fetch.HF_WHISPER_COMMIT in url and len(sha) == 64 and int(sha, 16) >= 0


def test_the_lighter_turbo_is_pinned():
    url, sha = fetch.FILES["turbo_q5"]
    assert url.endswith("ggml-large-v3-turbo-q5_0.bin") and fetch.HF_WHISPER_COMMIT in url
    assert len(sha) == 64
