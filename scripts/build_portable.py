"""Assemble the portable Windows package and zip it (nothing downloaded is run).

    python scripts/build_portable.py --out dist --whisper-bin DIR --whisper-src DIR [--no-zip]

--whisper-bin: whisper-cli.exe and its DLLs (built with Vulkan as a loadable backend)
--whisper-src: the whisper.cpp source checkout (for its licence)

Result: dist/TextCaption/ and dist/TextCaption-portable.zip containing
    python/           Windows CPython 3.11 (official NuGet package) + Visual C++ runtime DLLs
    app/              textcaption + its Windows wheels, and run.py (the entry point)
    bin/              whisper-cli.exe, ffmpeg.exe and their DLLs
    models/           the speech model (turbo, 8-bit) and the voice-detection model
    licenses/         licences of everything bundled
    TextCaption.cmd   double-click to install (the app is then used from the right-click menu)
    README-ar.txt, LICENSE.txt
Downloads are cached in dist/cache and checked against their SHA-256 values.
"""

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/ (fetch, check_dlls)

from fetch import FILES, fetch_pinned  # noqa: E402

# Same Python and ffmpeg as AudioClean (already tested there on clean Windows).
PYTHON_VERSION = "3.11.9"
NUGET_URL = f"https://api.nuget.org/v3-flatcontainer/python/{PYTHON_VERSION}/python.{PYTHON_VERSION}.nupkg"
PYTHON_SHA256 = "9283876d58c017e0e846f95b490da3bca0fc0a6ee1134b2870677cfb7eec3c67"
FFMPEG = (
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-10-31-12-59/"
    "ffmpeg-n8.1.3-27-g8dca1586f4-win64-lgpl-shared-8.1.zip",
    "5cef7bc48e513f3cee7c881e8b2999d835541edb1846c3e89443a67f8f8556ab",
)
FFMPEG_SOURCE = """ffmpeg bundled with Text Caption
version: n8.1.3-27-g8dca1586f4 (LGPL v2.1 or later build, shared libraries)
source code of this exact version: https://github.com/FFmpeg/FFmpeg/tree/8dca1586f4
build scripts used: https://github.com/FFmpeg-Builds/FFmpeg-Builds/tree/autobuild-2026-10-31-12-59
binaries: {url}
"""
WINDOWS_REQUIREMENTS = ROOT / "packaging" / "requirements-windows.txt"
VC_RUNTIME_REQUIREMENT = ROOT / "packaging" / "requirements-vc-runtime.txt"
# The owner's choice from comparison round 2: file name in models/ → key in fetch.FILES.
MODELS = {"ggml-large-v3-turbo-q8_0.bin": "turbo", "ggml-silero-v5.1.2.bin": "vad",
          # captions from a script: the test zip carries both small models, the owner picks one
          "ggml-base-q8_0.bin": "base", "ggml-small-q8_0.bin": "small",
          # comparison build: the lighter 5-bit turbo next to the 8-bit one
          "ggml-large-v3-turbo-q5_0.bin": "turbo_q5"}
VC_RUNTIME = ["msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "concrt140.dll"]
STDLIB_TRIM = ["test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data"]

# The ._pth file makes this Python ignore any other Python on the PC and sets sys.path.
PTH_FILE = "python311.zip\r\n.\r\nLib\r\nDLLs\r\n..\\app\r\n"

RUN_PY = '''"""Entry point of the portable package: pythonw.exe app\\\\run.py [args]."""
import sys
from pathlib import Path

from textcaption import paths

paths.PORTABLE_SCRIPT = Path(__file__).resolve()

from textcaption.cli import main  # noqa: E402

sys.exit(main())
'''

# Double-click: install, in a visible window. The app itself is used from the right-click
# menu only (the owner's choice), so files dropped on this .cmd are not passed on.
# The first check catches running it from inside the zip (Windows shows zip contents
# without extracting the other files).
LAUNCHER_CMD = (
    "@echo off\r\n"
    'if not exist "%~dp0python\\pythonw.exe" (\r\n'
    "  echo Please extract the zip first, then double-click TextCaption.cmd in the extracted folder.\r\n"
    "  pause\r\n"
    "  exit /b 1\r\n"
    ")\r\n"
    'if /i "%~1"=="--uninstall" (\r\n'
    '  "%~dp0python\\pythonw.exe" "%~dp0app\\run.py" --uninstall\r\n'
    "  exit /b\r\n"
    ")\r\n"
    "title Text Caption setup\r\n"
    '"%~dp0python\\python.exe" "%~dp0app\\run.py" --setup\r\n'
    "if not defined TEXTCAPTION_NO_PAUSE pause\r\n"
)


def fetch_python(dest: Path, cache: Path, licenses: Path) -> None:
    pkg = fetch_pinned(NUGET_URL, PYTHON_SHA256, cache)
    with zipfile.ZipFile(pkg) as z:
        for info in z.infolist():
            if not info.filename.startswith("tools/") or info.is_dir():
                continue
            rel = Path(info.filename).relative_to("tools")
            if rel.parts[0] == "Lib" and len(rel.parts) > 1 and rel.parts[1] in STDLIB_TRIM:
                continue
            target = licenses / "python-LICENSE.txt" if rel == Path("LICENSE.txt") else dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    (dest / "python311._pth").write_bytes(PTH_FILE.encode("ascii"))


def vc_runtime(cache: Path) -> list[Path]:
    """The Visual C++ runtime DLLs, from the pinned msvc-runtime wheel."""
    wheels = cache / "msvc-runtime"
    if not list(wheels.glob("*.whl")):
        subprocess.run(
            [sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--no-deps",
             "--require-hashes", "--platform", "win_amd64", "--python-version", "3.11", "--only-binary=:all:",
             "-d", str(wheels), "-r", str(VC_RUNTIME_REQUIREMENT)],
            check=True,
        )
    out = cache / "vc-dlls"
    out.mkdir(exist_ok=True)
    with zipfile.ZipFile(next(wheels.glob("*.whl"))) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts
            # take the copies from <name>.data/data/ (not the duplicates under Scripts/)
            if len(parts) == 3 and parts[1] == "data" and parts[2].lower() in VC_RUNTIME:
                with z.open(info) as src, open(out / parts[2].lower(), "wb") as dst:
                    shutil.copyfileobj(src, dst)
    return sorted(out.glob("*.dll"))


def extract_ffmpeg(zip_path: Path, bin_dir: Path, licenses: Path) -> None:
    """ffmpeg.exe and its DLLs (not ffprobe, ffplay, docs)."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    licenses.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts
            if len(parts) == 3 and parts[1] == "bin":
                name = parts[2].lower()
                if name == "ffmpeg.exe" or name.endswith(".dll"):
                    with z.open(info) as src, open(bin_dir / parts[2], "wb") as dst:
                        shutil.copyfileobj(src, dst)
            elif len(parts) == 2 and parts[1] == "LICENSE.txt":
                with z.open(info) as src, open(licenses / "ffmpeg-LICENSE.txt", "wb") as dst:
                    shutil.copyfileobj(src, dst)
    (licenses / "ffmpeg-source.txt").write_text(FFMPEG_SOURCE.format(url=FFMPEG[0]), encoding="utf-8")


def install_app(app: Path) -> None:
    """The textcaption package, its Windows wheels (exact versions and hashes) and run.py."""
    print("downloading Windows wheels ...", flush=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--target", str(app),
         "--platform", "win_amd64", "--python-version", "3.11", "--implementation", "cp", "--only-binary=:all:",
         "--no-deps", "--require-hashes", "-r", str(WINDOWS_REQUIREMENTS)],
        check=True,
    )
    shutil.copytree(ROOT / "src" / "textcaption", app / "textcaption", ignore=shutil.ignore_patterns("__pycache__"))
    (app / "run.py").write_text(RUN_PY, encoding="utf-8")


def build(out: Path, whisper_bin: Path, whisper_src: Path) -> Path:
    cache = out / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    pkg = out / "TextCaption"
    shutil.rmtree(pkg, ignore_errors=True)
    bin_dir, models, licenses, app = pkg / "bin", pkg / "models", pkg / "licenses", pkg / "app"
    for d in (bin_dir, models, licenses, app):
        d.mkdir(parents=True)

    fetch_python(pkg / "python", cache, licenses)
    install_app(app)

    for f in whisper_bin.iterdir():
        if f.suffix.lower() in (".exe", ".dll") and (f.suffix.lower() == ".dll" or f.name == "whisper-cli.exe"):
            shutil.copy2(f, bin_dir / f.name)
    for dll in vc_runtime(cache):
        shutil.copy2(dll, bin_dir / dll.name)
        shutil.copy2(dll, pkg / "python" / dll.name)
    # vcruntime140*.dll come with Python (not in the msvc-runtime wheel's data folder);
    # whisper-cli.exe needs its own copies, since Windows does not look in python/ for it.
    for dll in (pkg / "python").glob("vcruntime140*.dll"):
        shutil.copy2(dll, bin_dir / dll.name)
    shutil.copy2(whisper_src / "LICENSE", licenses / "whisper.cpp-LICENSE.txt")
    extract_ffmpeg(fetch_pinned(*FFMPEG, cache), bin_dir, licenses)

    for name, key in MODELS.items():
        shutil.copy2(fetch_pinned(*FILES[key], cache), models / name)
    (licenses / "models.txt").write_text(
        "Whisper large-v3-turbo (OpenAI), MIT licence, whisper.cpp ggml conversion, 8-bit: "
        f"{FILES['turbo'][0]}\nSilero VAD v5.1.2, MIT licence: {FILES['vad'][0]}\n", encoding="utf-8")

    (pkg / "TextCaption.cmd").write_bytes(LAUNCHER_CMD.encode("ascii"))
    shutil.copy2(ROOT / "packaging" / "README-ar.txt", pkg / "README-ar.txt")
    shutil.copy2(ROOT / "LICENSE", pkg / "LICENSE.txt")

    from check_dlls import missing_imports
    missing = missing_imports(pkg)
    if missing:
        raise SystemExit(f"DLLs missing from the package (would fail on a clean PC): {sorted(missing)}")
    return pkg


def make_zip(pkg: Path, zip_path: Path) -> None:
    """Files at the zip's root, as AudioClean (Extract All makes the TextCaption folder)."""
    part = zip_path.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(pkg.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(pkg).as_posix())
    part.replace(zip_path)
    print(f"{zip_path.name}: {zip_path.stat().st_size / 2**20:.0f} MiB")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--whisper-bin", type=Path, required=True)
    ap.add_argument("--whisper-src", type=Path, required=True)
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()
    pkg = build(args.out, args.whisper_bin, args.whisper_src)
    if not args.no_zip:
        make_zip(pkg, args.out / "TextCaption-portable.zip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
