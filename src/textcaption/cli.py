"""Entry point: run.py [--output srt|md|both] [--install|--uninstall|--setup|--script] PATH..."""

import argparse
import logging
import os
import shutil
import stat
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Callable

from textcaption import gpustate, notify, outputs, paths, prefs, sendto, shellmenu
from textcaption.formats import SUPPORTED_EXTS
from textcaption.jobqueue import STALE_REASON, Job, WorkerReport, enqueue, queued_paths, run_worker
from textcaption.paths import app_home, install_dir, log_path, models_dir, package_root
from textcaption.tools import find_tools
from textcaption.script import WrongSelection, pick_pair
from textcaption.scriptjob import caption_from_script
from textcaption.transcribe import MAIN_MODELS, arabic_reason, transcribe_file
from textcaption.whisper import Stopped

log = logging.getLogger("textcaption")

PROGRESS_TAG = "progress"  # progress toasts share this tag, so each one replaces the last
PROGRESS_STEP = 10  # percent between progress toasts
STOP_FILE = "stop"  # left by --stop (menu إيقاف) while the worker runs
STOPPED = "أوقفته"  # reason recorded for files the owner stopped
# --output value → which files to write
KINDS = {"srt": ("srt",), "md": ("md",), "both": ("srt", "md")}


def _setup_logging() -> None:
    path = str(log_path())
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_textcaption", False):
            if h.baseFilename == path:
                return
            root.removeHandler(h)
            h.close()
    handler = logging.FileHandler(path, encoding="utf-8")
    handler._textcaption = True
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _parse(argv):
    p = _Parser(prog="TextCaption", add_help=False)
    p.add_argument("--output", default="both", choices=list(KINDS))
    g = p.add_mutually_exclusive_group()
    g.add_argument("--install", action="store_true")
    g.add_argument("--uninstall", action="store_true")
    g.add_argument("--setup", action="store_true")  # TextCaption.cmd double-click: install with a window
    g.add_argument("--script", action="store_true")  # Send to "كابشن من سكربت": a media file + its .txt
    g.add_argument("--settings", action="store_true")  # menu "الإعدادات": open settings.txt
    g.add_argument("--stop", action="store_true")  # menu "إيقاف": stop the current and waiting files
    g.add_argument("--open")  # textcaption-open: link from the done toast
    p.add_argument("paths", nargs="*")
    return p.parse_args(argv)


# --- install / update -------------------------------------------------------------------------

RENAME_RETRY_DELAY = 0.5  # seconds between tries while the closed old version releases its files


def _rename(a: Path, b: Path) -> None:
    a.rename(b)


def _process_query(folder: Path) -> str:
    """PowerShell that prints the PIDs of processes whose program file is inside folder."""
    quoted = str(folder).replace("'", "''")  # PowerShell escapes ' by doubling it
    return (
        "Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("
        f"'{quoted}\\', [StringComparison]::OrdinalIgnoreCase) }} | ForEach-Object {{ $_.Id }}"
    )


def _processes_running_from(folder: Path) -> list[int]:
    """PIDs of programs started from inside folder (an older TextCaption, ffmpeg or whisper-cli)."""
    if sys.platform != "win32":
        return []
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _process_query(folder)],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return [int(x) for x in result.stdout.split() if x.isdigit() and int(x) != os.getpid()]


def _stop_processes_in(folder: Path) -> int:
    pids = _processes_running_from(folder)
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    return len(pids)


def _close_running(folder: Path, say) -> None:
    """Close an older copy still running from folder (Windows lets the folder be renamed
    while it runs, so it would keep running from the old files)."""
    if not folder.exists():
        return
    closed = _stop_processes_in(folder)
    if closed:
        say(f"\nClosed {closed} running older TextCaption process(es).", end=" ", flush=True)
        log.info("closed %d running old process(es) in %s", closed, folder)


def _move_aside(target: Path, old: Path) -> None:
    """Rename the old install out of the way, retrying while closed processes release files."""
    for attempt in range(10):
        try:
            _rename(target, old)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(RENAME_RETRY_DELAY)


def _copy_package(src: Path, target: Path, say=lambda *a, **k: None) -> None:
    """Install a fresh copy, replacing an older one automatically (closing it if it runs)."""
    staging = target.with_name(target.name + ".new")
    old = target.with_name(target.name + ".old")
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(src, staging)
    if target.exists():
        _close_running(old, say)  # leftovers of an earlier update
        shutil.rmtree(old, ignore_errors=True)
        _close_running(target, say)
        _move_aside(target, old)
    staging.rename(target)
    shutil.rmtree(old, ignore_errors=True)


def _english_reason(exc: BaseException) -> str:
    import errno

    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "not enough free disk space"
    if isinstance(exc, PermissionError):
        return "files are in use; wait for running jobs to finish and try again"
    return "unexpected error"


def _arabic_install_reason(exc: BaseException) -> str:
    import errno

    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "المساحة غير كافية على القرص"
    if isinstance(exc, PermissionError):
        return "الملفات مستخدمة حاليًا. انتظر انتهاء المعالجة وحاول مرة ثانية"
    return str(exc)


def _self_install(console: bool = False) -> int:
    """Double-clicked TextCaption.cmd: copy the package to the install folder and add the menu.

    console=True: every step is printed in the window (English: the console can't show Arabic).
    """
    say = print if console else (lambda *a, **k: None)
    src, target = package_root(), install_dir()
    installed = [target / p.relative_to(src) for p in paths.launcher()]
    say("TextCaption setup\n")
    try:
        if src.resolve() != target.resolve():
            notify.notify(notify.TITLE, "جارٍ التثبيت…")
            say(f"{'Updating' if target.exists() else 'Installing to'} {target} ...", end=" ", flush=True)
            _copy_package(src, target, say)
            say("done")
        say("Right-click menu ...", end=" ", flush=True)
        shellmenu.install(installed)
        say("done")
        say("Send to item ...", end=" ", flush=True)
        sendto.install(installed)
        say("done")
    except OSError as exc:
        log.exception("self-install failed")
        say(f"\nFAILED: {_english_reason(exc)}\n  details: {exc}")
        notify.notify(notify.TITLE, f"تعذّر التثبيت: {_arabic_install_reason(exc)}")
        return 1
    gpustate.forget(app_home())  # a new version (or a new driver) gets the graphics chip again
    log.info("installed to %s", target)
    say("\nReady. Right-click any audio or video file and choose the text menu.")
    say("You can delete the downloaded zip and folder now.")
    notify.notify(notify.TITLE, "تم التثبيت. اضغط بالزر الأيمن على أي ملف صوت أو فيديو ← استخراج النص")
    return 0


def _shell(install: bool) -> int:
    if paths.launcher() is None:
        log.error("--install/--uninstall only work from the packaged app")
        return 2
    try:
        if install:
            shellmenu.install(paths.launcher())
            sendto.install(paths.launcher())
            notify.notify(notify.TITLE, "تم تثبيت قائمة استخراج النص")
        else:
            shellmenu.uninstall()
            sendto.uninstall()
            notify.notify(notify.TITLE, "تمت إزالة قائمة استخراج النص")
    except OSError as exc:
        log.exception("shell menu change failed")
        notify.notify(notify.TITLE, f"تعذّر تعديل القائمة: {exc}")
        return 1
    return 0


# --- processing -------------------------------------------------------------------------------

def _progress_toasts(name: str, show) -> Callable[[int], None]:
    """on_progress for one file: a toast at most every PROGRESS_STEP percent (and at 100%)."""
    last = {"shown": 0}

    def on_progress(percent: int) -> None:
        if percent < last["shown"]:  # whisper-cli started again (the CPU redo after a graphics failure)
            last["shown"] = 0
        if percent >= last["shown"] + PROGRESS_STEP or (percent == 100 and last["shown"] < 100):
            last["shown"] = percent
            show(f"{name}: {percent}%")
    return on_progress


def _progress(message: str) -> None:
    notify.notify(notify.TITLE, message, tag=PROGRESS_TAG)


def _handle(job: Job) -> str:
    """Transcribe one queued file; failures are raised with a short Arabic reason for the toast.
    Returns what the final toast shows: the file written ("<name>.srt", or "<name>.srt و .md")."""
    t0 = time.perf_counter()
    src = Path(job.path)
    if _stopped(job):
        raise RuntimeError(STOPPED)
    if job.output == "script":
        return _handle_script(job, src, t0)
    _progress(f"جارٍ استخراج النص: {src.name}")
    progress = {"toasts": _progress_toasts(src.name, _progress)}

    def on_model(name: str) -> None:  # comparison build: "درس.mp4 (q5): 40%"
        progress["toasts"] = _progress_toasts(f"{src.name} ({name})", _progress)
    try:
        written = transcribe_file(
            src, KINDS[job.output], find_tools(), models_dir(), app_home(),
            app_home() / "tmp" / uuid.uuid4().hex,
            on_progress=lambda p: progress["toasts"](p), on_model=on_model,
            on_cpu_fallback=lambda: _progress("كرت الشاشة ما اشتغل، أكمل على المعالج (أبطأ)"),
            prefs=prefs.load(app_home()),  # read for every file: a change applies to the next one
            should_stop=lambda: _stopped(job))
    except Stopped:
        raise RuntimeError(STOPPED)
    except Exception as exc:
        log.exception("failed %s (output=%s)", job.path, job.output)
        raise RuntimeError(arabic_reason(exc)) from exc
    log.info("done %s -> %s (%.1fs)", job.path, [p.name for p in written.values()], time.perf_counter() - t0)
    first = next(iter(written.values()))
    return str(first) + (" و .md" if len(written) == 2 else "")


def _handle_script(job: Job, src: Path, t0: float) -> str:
    """Captions from the owner's script (Send to "كابشن من سكربت")."""
    _progress(f"جارٍ تجهيز الكابشن: {src.name}")
    try:
        written = caption_from_script(
            src, Path(job.script), find_tools(), models_dir(), app_home(),
            app_home() / "tmp" / uuid.uuid4().hex,
            on_progress=_progress_toasts(src.name, _progress),
            on_cpu_fallback=lambda: _progress("كرت الشاشة ما اشتغل، أكمل على المعالج (أبطأ)"),
            prefs=prefs.load(app_home()),
            should_stop=lambda: _stopped(job))
    except Stopped:
        raise RuntimeError(STOPPED)
    except Exception as exc:
        log.exception("failed %s (script=%s)", job.path, job.script)
        raise RuntimeError(arabic_reason(exc)) from exc
    log.info("done %s -> %s (%.1fs)", job.path, [p.name for p in written], time.perf_counter() - t0)
    return str(written[0])


def _stopped(job: Job) -> bool:
    """Was إيقاف chosen after this job was queued? Jobs queued after the stop still run."""
    stop = app_home() / STOP_FILE
    try:
        text = stop.read_text(encoding="utf-8").strip()
        when = int(text) if text.isdigit() else stop.stat().st_mtime_ns
    except OSError:
        return False  # no stop file
    return job.queued <= when


def _request_stop() -> int:
    """Menu إيقاف: leave the stop file, but only while files are being worked on."""
    from filelock import FileLock, Timeout
    lock = FileLock(str(app_home() / "worker.lock"))
    try:
        lock.acquire(timeout=0)  # free: nothing is running
    except Timeout:
        (app_home() / STOP_FILE).write_text(str(time.time_ns()), encoding="utf-8")
        notify.notify(notify.TITLE, "جارٍ الإيقاف…")
        return 0
    lock.release()
    notify.notify(notify.TITLE, "ما فيه شغل الحين")
    return 0


def _open_folder(folder: Path) -> None:
    if sys.platform == "win32":
        os.startfile(folder)  # noqa: S606 - a folder only (checked by the caller): Explorer opens it


def _open_in_notepad(path: Path) -> None:
    if sys.platform == "win32":
        subprocess.Popen(["notepad.exe", str(path)], creationflags=subprocess.CREATE_NO_WINDOW)


def _on_worker_start() -> None:
    # Only the worker holding the lock uses tmp/, so anything there was left by a killed job
    # (an update closes a running copy, logoff, power loss): a WAV of up to ~115 MB per hour.
    shutil.rmtree(app_home() / "tmp", ignore_errors=True)
    (app_home() / STOP_FILE).unlink(missing_ok=True)  # left over from a stop that came too late


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _setup_logging()
    try:
        return _main(argv)
    except Exception:  # pythonw has no console: without this, the error would leave no trace
        log.exception("unexpected error (argv=%r)", argv)
        notify.notify(notify.TITLE, "خطأ غير متوقع، التفاصيل في log.txt")
        return 1


def _main(argv: list[str]) -> int:
    try:
        args = _parse(argv)
    except ValueError as exc:
        log.error("usage error: %s (argv=%r)", exc, argv)
        return 2
    if args.install or args.uninstall:
        return _shell(args.install)
    if args.setup:
        return _self_install(console=True)
    if args.open:
        folder = notify.folder_from_link(args.open)
        if not folder.is_dir():  # only ever open a folder, never run a file
            log.error("--open: not a folder: %s", folder)
            return 2
        _open_folder(folder)
        return 0
    if args.stop:
        return _request_stop()
    if args.settings:
        _open_in_notepad(prefs.ensure_file(app_home()))
        return 0
    if args.script:
        try:
            media, script = pick_pair([Path(p) for p in args.paths])
        except WrongSelection:
            log.warning("script: wrong selection %r", args.paths)
            notify.notify(notify.TITLE, "حدد ملف فيديو أو صوت واحد وملف سكربت txt واحد")
            return 1
        return _run_queue([Job(str(media.resolve()), "script", str(script.resolve()))], [])
    if not args.paths:
        if paths.launcher() is not None:
            return _self_install()  # the packaged app was started with no files
        log.error("usage error: no files given")
        return 2

    rejected: list[tuple[str, str]] = []
    jobs: list[Job] = []
    if len(args.paths) == 1 and Path(args.paths[0]).is_dir():  # right-clicked a folder
        try:
            jobs = _folder_jobs(Path(args.paths[0]), args.output, app_home())
        except OSError:  # a protected or offline folder
            log.exception("could not read folder %s", args.paths[0])
            notify.notify(notify.TITLE, "تعذّر قراءة المجلد")
            return 1
        if not jobs:
            notify.notify(notify.TITLE, "ما فيه ملفات جديدة في المجلد")
            return 0
        return _run_queue(jobs, [])
    for raw in args.paths:
        path = Path(raw)
        if not path.is_file():
            rejected.append((raw, "الملف غير موجود"))
        elif path.suffix.lower() not in SUPPORTED_EXTS:
            rejected.append((raw, "نوع غير مدعوم"))
        else:
            jobs.append(Job(str(path.resolve()), args.output))
    for raw, reason in rejected:
        log.warning("rejected %s: %s", raw, reason)
    return _run_queue(jobs, rejected)


def _natural(path: Path) -> list:
    """Explorer's name order: "درس 2" before "درس 10"."""
    # re.split with a group puts the digit runs at the odd positions ("²" is no digit run)
    return [int(part) if i % 2 else part.lower() for i, part in enumerate(re.split(r"(\d+)", path.name))]


def _hidden(path: Path) -> bool:
    """macOS "._x.mp4" on USB sticks, Office "~$x" files, and files Windows marks hidden or system."""
    if path.name.startswith((".", "~")):
        return True
    attributes = getattr(path.stat(), "st_file_attributes", 0)  # Windows only
    return bool(attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def _done(path: Path, kind: str) -> bool:
    """<stem>.srt, or a comparison build's <stem> (q8).srt."""
    names = [f"{path.stem}.{kind}"] + [f"{path.stem} ({model}).{kind}" for model in MAIN_MODELS]
    return any(path.with_name(name).exists() for name in names)


def _folder_jobs(folder: Path, output: str, home: Path) -> list[Job]:
    """The audio/video files directly in folder, in name order, minus what is done or queued.
    Right-clicking the folder again must not make "(2)" copies."""
    waiting = queued_paths(home)
    jobs = []
    media = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS and not _hidden(p)]
    for path in sorted(media, key=_natural):
        if str(path.resolve()) in waiting:
            continue
        missing = [kind for kind in KINDS[output] if not _done(path, kind)]
        if missing:  # "both" with the .srt already there: only the .md
            jobs.append(Job(str(path.resolve()), "both" if len(missing) == 2 else missing[0]))
    return jobs


def _run_queue(jobs: list[Job], rejected: list[tuple[str, str]]) -> int:
    home = app_home()
    owned = enqueue(home, jobs) if jobs else []
    report = run_worker(
        home,
        _handle,
        on_start=_on_worker_start,
        on_finish=lambda: (home / STOP_FILE).unlink(missing_ok=True),
        owned=owned,
    )
    for path, reason in report.failed:
        if reason == STALE_REASON:  # a job killed mid-way: remove its half-written output
            try:
                outputs.remove_partials(Path(path))
            except OSError:  # e.g. its USB stick is not plugged in now
                log.exception("could not clean up after %s", path)
    if not report.ran:
        report = WorkerReport(ran=bool(rejected))
    report.failed = rejected + report.failed
    if report.ran:
        folder = notify.done_folder(report.done[-1]) if report.done else None
        if any(reason == STOPPED for _, reason in report.failed):
            done = f" (تم {len(report.done)} ملف قبله)" if report.done else ""
            failed = [f for f in report.failed if f[1] != STOPPED]  # real failures before the stop
            extra = "\n" + notify.summary(WorkerReport(True, [], failed))[1] if failed else ""
            notify.notify(notify.TITLE, f"تم الإيقاف{done}{extra}", open_folder=folder)
        else:
            notify.notify(*notify.summary(report), open_folder=folder)  # a click opens the last file's folder
    return 1 if report.failed else 0
