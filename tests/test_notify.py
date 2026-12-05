import sys
import types
from pathlib import Path, PureWindowsPath

from textcaption import notify


def _fake_toasts(monkeypatch):
    shown = []

    class Toast:
        def __init__(self):
            self.text_fields, self.tag, self.group, self.launch_action = [], None, None, None

    class WindowsToaster:
        def __init__(self, app):
            pass

        def show_toast(self, toast):
            shown.append(toast)
    monkeypatch.setitem(sys.modules, "windows_toasts", types.SimpleNamespace(Toast=Toast, WindowsToaster=WindowsToaster))
    monkeypatch.setattr(notify.sys, "platform", "win32")
    return shown


def test_clicking_the_toast_opens_the_folder(monkeypatch, tmp_path):
    shown = _fake_toasts(monkeypatch)
    notify.notify("t", "تم: درس 1.srt", open_folder=tmp_path / "دروس")
    assert notify.folder_from_link(shown[0].launch_action) == tmp_path / "دروس"


def test_toasts_without_a_folder_open_nothing(monkeypatch):
    shown = _fake_toasts(monkeypatch)
    notify.notify("t", "جارٍ استخراج النص", tag="progress")
    assert shown[0].launch_action is None


def test_folder_of_a_done_entry():
    # done entries are what the final toast shows: a path, maybe with " و .md" after it
    assert notify.done_folder(r"C:\دروس\درس 1.srt و .md") == PureWindowsPath(r"C:\دروس")
    assert notify.done_folder("/home/x/a.srt") == Path("/home/x")


def test_the_toast_opens_through_our_own_link_type(monkeypatch, tmp_path):
    # Windows may decode %xx in a file: link with the wrong code page for Arabic names,
    # so the toast uses textcaption-open:, which the app decodes itself
    shown = _fake_toasts(monkeypatch)
    folder = tmp_path / "دروس جديدة"
    notify.notify("t", "تم", open_folder=folder)
    link = shown[0].launch_action
    assert link.startswith("textcaption-open:") and link.isascii()
    assert notify.folder_from_link(link) == folder
