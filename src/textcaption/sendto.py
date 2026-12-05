"""The "Send to" item كابشن من سكربت: Windows passes all selected files to one run,
so a video and its script arrive together (a right-click menu item would get them one by one)."""

import base64
import os
import subprocess
import sys
from pathlib import Path

NAME = "كابشن من سكربت"
# WScript.Shell may fail to save a shortcut under an Arabic name on a non-Arabic Windows,
# so it is saved under this name first and renamed by Python.
TEMP_NAME = "TextCaption-script.lnk"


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
    temp = link.with_name(TEMP_NAME)
    link.parent.mkdir(parents=True, exist_ok=True)
    script = ps_command(launcher[0], f'"{launcher[1]}" --script', temp)
    # -EncodedCommand (UTF-16, base64): no quoting or code-page trouble with Arabic paths
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode != 0 or not temp.exists():
        raise OSError(f"could not create the Send to item: {result.stderr.strip()[-300:]}")
    os.replace(temp, link)


def uninstall() -> None:
    shortcut_path().unlink(missing_ok=True)
