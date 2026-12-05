"""The "Send to" item كابشن من سكربت: Windows passes all selected files to one run,
so a video and its script arrive together (a right-click menu item would get them one by one)."""

import os
import subprocess
import sys
from pathlib import Path

NAME = "كابشن من سكربت"


def shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "SendTo" / f"{NAME}.lnk"


def _quote(text: object) -> str:
    return "'" + str(text).replace("'", "''") + "'"  # PowerShell escapes ' by doubling it


def ps_command(target: Path, arguments: str, link: Path) -> str:
    """PowerShell that makes the .lnk (Windows has no simpler built-in way)."""
    return (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({_quote(link)}); "
            f"$s.TargetPath = {_quote(target)}; $s.Arguments = {_quote(arguments)}; "
            f"$s.IconLocation = {_quote(f'{target},0')}; $s.Save()")


def install(launcher: list[Path]) -> None:
    """launcher: [pythonw.exe, run.py]; Windows adds the selected files after --script."""
    if sys.platform != "win32":
        raise OSError("Windows only")
    link = shortcut_path()
    link.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         ps_command(launcher[0], f'"{launcher[1]}" --script', link)],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode != 0 or not link.exists():
        raise OSError(f"could not create the Send to item: {result.stderr.strip()[-300:]}")


def uninstall() -> None:
    shortcut_path().unlink(missing_ok=True)
