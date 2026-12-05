from textcaption.formats import SUPPORTED_EXTS


def test_same_extensions_as_audioclean():
    assert ".mp4" in SUPPORTED_EXTS and ".amr" in SUPPORTED_EXTS and ".webm" in SUPPORTED_EXTS
    assert ".txt" not in SUPPORTED_EXTS and ".srt" not in SUPPORTED_EXTS
    assert len(SUPPORTED_EXTS) == 15
