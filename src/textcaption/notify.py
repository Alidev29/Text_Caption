"""Windows toast notifications (logged only on other platforms). Never raises."""

import logging
import sys
from pathlib import PurePath, PureWindowsPath

from textcaption.jobqueue import WorkerReport

log = logging.getLogger(__name__)

TITLE = "استخراج النص"


def notify(title: str, message: str, tag: str | None = None) -> None:
    """A toast with a tag replaces the previous toast with the same tag (used for progress)."""
    log.info("toast: %s | %s%s", title, message.replace("\n", " / "), f" (tag={tag})" if tag else "")
    if sys.platform != "win32":
        return
    try:
        from windows_toasts import Toast, WindowsToaster

        toast = Toast()
        toast.text_fields = [title, message]
        if tag:
            toast.tag, toast.group = tag, "TextCaption"
        WindowsToaster("TextCaption").show_toast(toast)
    except Exception:  # noqa: BLE001 - feedback is best effort
        log.exception("toast failed")


def _name(path: str) -> str:
    return PureWindowsPath(path).name if "\\" in path else PurePath(path).name


def summary(report: WorkerReport) -> tuple[str, str]:
    lines = []
    if len(report.done) == 1:
        lines.append(f"تم: {_name(report.done[0])}")
    elif report.done:
        lines.append(f"تم استخراج النص من {len(report.done)} ملف")
    if report.failed:
        names = [_name(p) for p, _ in report.failed]
        shown = "، ".join(names[:3]) + ("…" if len(names) > 3 else "")
        if len(report.failed) == 1:
            shown += f" ({report.failed[0][1]})"  # one failure: say why
        lines.append(f"تعذّرت معالجة {len(report.failed)}: {shown}")
    return TITLE, "\n".join(lines)
