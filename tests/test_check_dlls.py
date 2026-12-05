import sys
from pathlib import Path, PurePosixPath as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_dlls import is_found  # noqa: E402

FILES = {
    P("python"): {"python.exe", "python311.dll", "vcruntime140.dll"},
    P("python/DLLs"): {"_ssl.pyd"},
    P("bin"): {"whisper-cli.exe", "ggml.dll"},
    P("app/winrt"): {"_winrt.pyd"},
    P("app/winrt/libs"): {"helper.dll"},
}


def test_exe_needs_the_dll_in_its_own_folder():
    # Windows does not search python/ when it loads bin/whisper-cli.exe
    assert not is_found(P("bin/whisper-cli.exe"), "VCRUNTIME140.dll", FILES)
    assert is_found(P("bin/whisper-cli.exe"), "ggml.dll", FILES)


def test_python_modules_find_dlls_next_to_python_exe():
    assert is_found(P("python/DLLs/_ssl.pyd"), "python311.dll", FILES)
    assert is_found(P("python/python.exe"), "vcruntime140.dll", FILES)


def test_windows_dlls_are_always_found():
    assert is_found(P("bin/whisper-cli.exe"), "KERNEL32.dll", FILES)


def test_wheel_modules_in_app_find_dlls_next_to_python_and_in_their_package():
    # python.exe loads them; packages add their own DLL folders (os.add_dll_directory)
    assert is_found(P("app/winrt/_winrt.pyd"), "python311.dll", FILES)
    assert is_found(P("app/winrt/_winrt.pyd"), "helper.dll", FILES)
    assert not is_found(P("app/winrt/_winrt.pyd"), "ggml.dll", FILES)  # bin/ is not searched
