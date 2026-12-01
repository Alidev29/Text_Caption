import shutil
import subprocess

import pytest


@pytest.fixture
def ffmpeg():
    """Real ffmpeg from PATH; skips the test if it is missing."""
    path = shutil.which("ffmpeg")
    if not path:
        pytest.skip("ffmpeg not on PATH")
    return path


def make_media(ffmpeg, dst, *inputs_and_options):
    """Run ffmpeg to generate a test clip (lavfi sources) at dst."""
    subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    *inputs_and_options, str(dst)], check=True)
    return dst
