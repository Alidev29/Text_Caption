import json
import os
from pathlib import Path

import pytest

from conftest import make_media
from textcaption import cli, notify
from textcaption.transcribe import MODEL, VAD

DATA = Path(__file__).parent / "data"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("TEXTCAPTION_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(cli.paths, "PORTABLE_SCRIPT", None)
    toasts = []
    opened = []
    monkeypatch.setattr(notify, "notify", lambda title, message, tag=None, open_folder=None:
                        (toasts.append((message, tag)), opened.append(open_folder)))
    monkeypatch.setattr(cli, "_opened", opened, raising=False)  # read by the tests below
    return tmp_path, toasts


@pytest.fixture
def app(env, ffmpeg, fake_whisper, monkeypatch):
    """Fake whisper-cli, real ffmpeg (from PATH: running from source), dummy model files."""
    tmp, toasts = env
    models = tmp / "models"
    models.mkdir()
    for name in (MODEL, VAD):
        (models / name).write_bytes(b"model")
    monkeypatch.setenv("TEXTCAPTION_MODELS", str(models))
    monkeypatch.setenv("TEXTCAPTION_BIN", str(tmp / "no-bin"))
    monkeypatch.setenv("TEXTCAPTION_WHISPER_CLI", str(fake_whisper))
    folder = tmp / "دروس"
    folder.mkdir()
    clip = make_media(ffmpeg, folder / "درس 1.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    return tmp, toasts, clip


def test_cli_rejects_unsupported(env):
    tmp, toasts = env
    (tmp / "notes.txt").write_text("x")
    assert cli.main([str(tmp / "notes.txt")]) == 1
    assert any("notes.txt" in m and "نوع غير مدعوم" in m for m, _ in toasts)


def test_missing_file_is_reported(env):
    tmp, toasts = env
    assert cli.main([str(tmp / "nothing.mp3")]) == 1
    assert any("تعذّرت معالجة 1" in m for m, _ in toasts)


def test_no_arguments_is_usage_error(env):
    assert cli.main([]) == 2


def test_unknown_output_is_usage_error(env):
    tmp, _ = env
    assert cli.main(["--output", "pdf", str(tmp / "a.mp3")]) == 2


@pytest.mark.ffmpeg
def test_cli_writes_both_files_and_summary(app):
    tmp, toasts, clip = app
    assert cli.main(["--output", "both", str(clip)]) == 0
    assert clip.with_suffix(".srt").exists() and clip.with_suffix(".md").exists()
    assert toasts[0] == ("جارٍ استخراج النص: درس 1.mp3", "progress")
    assert toasts[-1] == ("تم: درس 1.srt و .md", None)
    assert not list((tmp / "home" / "tmp").glob("*"))  # temp files removed


@pytest.mark.ffmpeg
def test_cli_output_srt_writes_only_srt(app):
    tmp, toasts, clip = app
    assert cli.main(["--output", "srt", str(clip)]) == 0
    assert clip.with_suffix(".srt").exists() and not clip.with_suffix(".md").exists()
    assert toasts[-1] == ("تم: درس 1.srt", None)


@pytest.mark.ffmpeg
def test_cli_output_md_writes_only_md(app):
    tmp, toasts, clip = app
    assert cli.main(["--output", "md", str(clip)]) == 0
    assert clip.with_suffix(".md").exists() and not clip.with_suffix(".srt").exists()
    assert toasts[-1] == ("تم: درس 1.md", None)


@pytest.mark.ffmpeg
def test_progress_toasts_share_a_tag(app, monkeypatch):
    tmp, toasts, clip = app
    monkeypatch.setenv("FAKE_WHISPER_PROGRESS", "1")
    assert cli.main([str(clip)]) == 0
    progress = [t for t in toasts if t[0].endswith("%")]
    assert progress == [(f"درس 1.mp3: {p}%", "progress") for p in (25, 50, 75, 100)]


def test_progress_toasts_skip_steps_under_10_percent():
    shown = []
    on_progress = cli._progress_toasts("x.mp3", lambda m: shown.append(m))
    for p in (5, 10, 15, 20, 35, 40, 100):
        on_progress(p)
    assert shown == ["x.mp3: 10%", "x.mp3: 20%", "x.mp3: 35%", "x.mp3: 100%"]


@pytest.mark.ffmpeg
def test_cpu_fallback_toast(app, monkeypatch):
    tmp, toasts, clip = app
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    assert cli.main([str(clip)]) == 0
    assert ("كرت الشاشة ما اشتغل، أكمل على المعالج (أبطأ)", "progress") in toasts


@pytest.mark.ffmpeg
def test_failure_reason_is_arabic(app, monkeypatch):
    tmp, toasts, clip = app
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(DATA / "whisper_empty.json"))
    assert cli.main([str(clip)]) == 1
    assert ("تعذّرت معالجة 1: درس 1.mp3 (لا يوجد كلام في الملف)", None) in toasts


@pytest.mark.ffmpeg
def test_worker_clears_what_a_killed_job_left(app):
    """A job killed mid-way (update, logoff, power loss) leaves temp files and partial outputs."""
    tmp, toasts, clip = app
    home = tmp / "home"
    (home / "tmp" / "deadbeef").mkdir(parents=True)
    (home / "tmp" / "deadbeef" / "audio.wav").write_bytes(b"x" * 1000)
    killed = clip.parent / "old.mp4"
    killed.write_bytes(b"v")
    (clip.parent / "~old.srt.partial").write_text("half")
    (home / "processing").mkdir()
    (home / "processing" / "1-1-0.json").write_text(json.dumps({"path": str(killed), "output": "srt"}))
    cli.main([str(clip)])
    assert not (home / "tmp" / "deadbeef").exists()
    assert not (clip.parent / "~old.srt.partial").exists()
    assert clip.with_suffix(".srt").exists()


def test_progress_toasts_start_again_after_a_cpu_redo():
    shown = []
    on_progress = cli._progress_toasts("x.mp3", lambda m: shown.append(m))
    for p in (10, 20, 30, 40, 50, 60):  # graphics chip, then it fails
        on_progress(p)
    shown.clear()
    for p in (5, 10, 15, 20, 100):  # whisper-cli started again on the CPU
        on_progress(p)
    assert shown == ["x.mp3: 10%", "x.mp3: 20%", "x.mp3: 100%"]


def test_stale_job_in_a_missing_folder_does_not_lose_the_batch(env, monkeypatch):
    tmp, toasts = env
    home = tmp / "home"
    (home / "processing").mkdir(parents=True)
    gone = tmp / "usb-not-plugged-in" / "old.mp4"
    (home / "processing" / "1-1-0.json").write_text(json.dumps({"path": str(gone), "output": "srt"}))
    (tmp / "notes.txt").write_text("x")
    assert cli.main([str(tmp / "notes.txt")]) == 1
    assert any("تعذّرت معالجة" in m for m, _ in toasts)  # the summary toast still comes


def test_unexpected_error_is_logged_and_toasted(env, monkeypatch, caplog):
    tmp, toasts = env
    (tmp / "a.mp3").write_bytes(b"x")

    def boom(*a, **k):
        raise RuntimeError("queue folder broken")
    monkeypatch.setattr(cli, "enqueue", boom)
    assert cli.main([str(tmp / "a.mp3")]) == 1
    assert "queue folder broken" in caplog.text
    assert any("خطأ غير متوقع" in m for m, _ in toasts)


@pytest.fixture
def script_app(app, monkeypatch):
    tmp, toasts, clip = app
    from textcaption.scriptjob import SCRIPT_MODELS
    (tmp / "models" / SCRIPT_MODELS["base"]).write_bytes(b"model")
    script = tmp / "سكربت.txt"
    script.write_text("مرحبا يا جماعة، today we talk about the project؟ end", encoding="utf-8")
    return tmp, toasts, clip, script


@pytest.mark.ffmpeg
def test_script_flag_captions_the_pair(script_app):
    tmp, toasts, clip, script = script_app
    assert cli.main(["--script", str(script), str(clip)]) == 0
    assert "the project؟" in clip.with_suffix(".srt").read_text("utf-8")
    assert toasts[0] == ("جارٍ تجهيز الكابشن: درس 1.mp3", "progress")
    assert toasts[-1] == ("تم: درس 1.srt", None)


def test_script_flag_rejects_a_wrong_selection(env):
    tmp, toasts = env
    for name in ("a.mp4", "b.mp4"):
        (tmp / name).write_bytes(b"x")
    assert cli.main(["--script", str(tmp / "a.mp4"), str(tmp / "b.mp4")]) == 1
    assert toasts == [("حدد ملف فيديو أو صوت واحد وملف سكربت txt واحد", None)]
    assert not list((tmp / "home" / "jobs").glob("*.json")) if (tmp / "home" / "jobs").exists() else True


@pytest.mark.ffmpeg
def test_done_toast_opens_the_folder_of_the_file(app):
    tmp, toasts, clip = app
    assert cli.main([str(clip)]) == 0
    assert cli._opened[-1] == clip.parent


def test_failure_toast_opens_nothing(env):
    tmp, toasts = env
    assert cli.main([str(tmp / "nothing.mp3")]) == 1
    assert cli._opened[-1] is None


def test_settings_item_creates_and_opens_the_file(env, monkeypatch):
    tmp, toasts = env
    opened = []
    monkeypatch.setattr(cli, "_open_in_notepad", opened.append)
    assert cli.main(["--settings"]) == 0
    assert opened == [tmp / "home" / "settings.txt"] and opened[0].exists()


@pytest.mark.ffmpeg
def test_line_length_setting_reaches_the_captions(app):
    tmp, toasts, clip = app
    (tmp / "home").mkdir(exist_ok=True)
    (tmp / "home" / "settings.txt").write_text("line_length = 20\n", encoding="utf-8")
    assert cli.main(["--output", "srt", str(clip)]) == 0
    lines = [l for l in clip.with_suffix(".srt").read_text("utf-8").splitlines() if l and "-->" not in l and not l.isdigit()]
    assert lines and all(len(l) <= 20 for l in lines)


@pytest.mark.ffmpeg
def test_a_folder_does_its_new_media_files_in_name_order(app, ffmpeg):
    tmp, toasts, clip = app
    folder = clip.parent
    make_media(ffmpeg, folder / "درس 2.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    (folder / "ملاحظات.txt").write_text("x", encoding="utf-8")
    (folder / "قديم.mp3").write_bytes(b"x")
    (folder / "قديم.srt").write_text("done before", encoding="utf-8")  # already done: skipped
    sub = folder / "مجلد داخلي"
    sub.mkdir()
    make_media(ffmpeg, sub / "داخلي.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    assert cli.main(["--output", "srt", str(folder)]) == 0
    assert (folder / "درس 1.srt").exists() and (folder / "درس 2.srt").exists()
    assert (folder / "قديم.srt").read_text("utf-8") == "done before" and not (folder / "قديم (2).srt").exists()
    assert not (sub / "داخلي.srt").exists()
    starts = [m for m, _ in toasts if m.startswith("جارٍ استخراج النص")]
    assert starts == ["جارٍ استخراج النص: درس 1.mp3", "جارٍ استخراج النص: درس 2.mp3"]


def test_a_folder_with_nothing_new_says_so(env):
    tmp, toasts = env
    folder = tmp / "فاضي"
    folder.mkdir()
    (folder / "a.txt").write_text("x", encoding="utf-8")
    assert cli.main(["--output", "both", str(folder)]) == 0
    assert toasts == [("ما فيه ملفات جديدة في المجلد", None)]


def test_stop_when_nothing_runs_says_so(env):
    tmp, toasts = env
    assert cli.main(["--stop"]) == 0
    assert toasts == [("ما فيه شغل الحين", None)]
    assert not (tmp / "home" / "stop").exists()


def test_stop_while_working_leaves_the_stop_file(env):
    from filelock import FileLock
    tmp, toasts = env
    (tmp / "home").mkdir(exist_ok=True)
    lock = FileLock(str(tmp / "home" / "worker.lock"))
    lock.acquire()
    try:
        assert cli.main(["--stop"]) == 0
    finally:
        lock.release()
    assert (tmp / "home" / "stop").exists() and toasts == [("جارٍ الإيقاف…", None)]


@pytest.mark.ffmpeg
def test_stop_cancels_the_files_still_waiting(app, ffmpeg, monkeypatch):
    tmp, toasts, clip = app
    second = make_media(ffmpeg, clip.parent / "درس 2.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    real = cli.transcribe_file

    def first_then_stop(*a, **kw):
        out = real(*a, **kw)
        (tmp / "home" / "stop").write_text("")  # the owner chose إيقاف while file 1 ran
        return out
    monkeypatch.setattr(cli, "transcribe_file", first_then_stop)
    cli.main(["--output", "srt", str(clip), str(second)])
    assert clip.with_suffix(".srt").exists() and not second.with_suffix(".srt").exists()
    assert toasts[-1] == ("تم الإيقاف (تم 1 ملف قبله)", None)
    assert not (tmp / "home" / "stop").exists()


def test_open_link_opens_only_folders(env, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(cli, "_open_folder", opened.append)
    folder = tmp_path / "دروس جديدة"
    folder.mkdir()
    assert cli.main(["--open", notify.folder_link(folder)]) == 0
    (tmp_path / "x.exe").write_bytes(b"x")
    assert cli.main(["--open", notify.folder_link(tmp_path / "x.exe")]) == 2  # never runs a file
    assert opened == [folder]


@pytest.mark.ffmpeg
def test_folder_again_while_its_files_still_wait_makes_no_copies(app):
    from textcaption.jobqueue import Job, enqueue
    tmp, toasts, clip = app
    enqueue(tmp / "home", [Job(str(clip.resolve()), "srt")])  # still waiting from the first right-click
    assert cli._folder_jobs(clip.parent, "srt", tmp / "home") == []


def test_both_on_a_folder_with_srt_only_adds_the_md(tmp_path):
    (tmp_path / "درس 1.mp4").write_bytes(b"x")
    (tmp_path / "درس 1.srt").write_text("done", encoding="utf-8")
    jobs = cli._folder_jobs(tmp_path, "both", tmp_path / "home")
    assert [(Path(j.path).name, j.output) for j in jobs] == [("درس 1.mp4", "md")]


@pytest.mark.ffmpeg
def test_a_job_queued_after_stop_still_runs(app, ffmpeg, monkeypatch):
    import time
    from textcaption.jobqueue import Job, enqueue
    tmp, toasts, clip = app
    waiting = make_media(ffmpeg, clip.parent / "ينتظر.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    later = make_media(ffmpeg, clip.parent / "بعدين.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    real = cli.transcribe_file
    calls = []

    def stop_during_the_first_file(*a, **kw):
        calls.append(1)
        if len(calls) == 1:  # إيقاف pressed now, then the owner right-clicks another file
            (tmp / "home" / "stop").write_text(str(time.time_ns()), encoding="utf-8")
            time.sleep(0.01)
            enqueue(tmp / "home", [Job(str(later.resolve()), "srt")])
        return real(*a, **kw)
    monkeypatch.setattr(cli, "transcribe_file", stop_during_the_first_file)
    cli.main(["--output", "srt", str(clip), str(waiting)])
    assert not waiting.with_suffix(".srt").exists()  # queued before the stop: cancelled
    assert later.with_suffix(".srt").exists()        # queued after it: done


def test_folder_mode_skips_hidden_and_temporary_files(tmp_path):
    for name in ("درس 1.mp4", "._درس 1.mp4", "~$درس.mp4", ".مخفي.mp3"):
        (tmp_path / name).write_bytes(b"x")
    jobs = cli._folder_jobs(tmp_path, "srt", tmp_path / "home")
    assert [Path(j.path).name for j in jobs] == ["درس 1.mp4"]


def test_folder_mode_uses_explorer_name_order(tmp_path):
    for name in ("درس 10.mp3", "درس 2.mp3", "درس 1.mp3"):
        (tmp_path / name).write_bytes(b"x")
    jobs = cli._folder_jobs(tmp_path, "srt", tmp_path / "home")
    assert [Path(j.path).name for j in jobs] == ["درس 1.mp3", "درس 2.mp3", "درس 10.mp3"]


def test_unreadable_folder_says_so(env, monkeypatch):
    tmp, toasts = env
    folder = tmp / "محمي"
    folder.mkdir()

    def denied(*a, **k):
        raise PermissionError(13, "denied")
    monkeypatch.setattr(cli, "_folder_jobs", denied)
    assert cli.main(["--output", "srt", str(folder)]) == 1
    assert toasts == [("تعذّر قراءة المجلد", None)]


@pytest.mark.ffmpeg
def test_stop_toast_still_lists_earlier_failures(app, ffmpeg, monkeypatch):
    tmp, toasts, clip = app
    second = make_media(ffmpeg, clip.parent / "درس 2.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    calls = []

    def fail_then_stop(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            (tmp / "home" / "stop").write_text("", encoding="utf-8")
            from textcaption.audio import NoAudio
            raise NoAudio("x")
        raise AssertionError("the second file must not run")
    monkeypatch.setattr(cli, "transcribe_file", fail_then_stop)
    cli.main(["--output", "srt", str(clip), str(second)])
    assert toasts[-1][0] == "تم الإيقاف\nتعذّرت معالجة 1: درس 1.mp3 (لا يوجد صوت في الملف)"


def test_folder_mode_copes_with_unusual_digits_in_names(tmp_path):
    for name in ("x1²2.mp3", "درس ٢.mp3", "درس ١٠.mp3"):
        (tmp_path / name).write_bytes(b"x")
    names = [Path(j.path).name for j in cli._folder_jobs(tmp_path, "srt", tmp_path / "home")]
    assert sorted(names) == sorted(["x1²2.mp3", "درس ٢.mp3", "درس ١٠.mp3"])
    assert names.index("درس ٢.mp3") < names.index("درس ١٠.mp3")


def test_folder_mode_counts_comparison_files_as_done(tmp_path):
    (tmp_path / "درس 1.mp4").write_bytes(b"x")
    (tmp_path / "درس 1 (q8).srt").write_text("done", encoding="utf-8")
    assert cli._folder_jobs(tmp_path, "srt", tmp_path / "home") == []


@pytest.mark.ffmpeg
def test_progress_names_the_model_in_the_comparison(app, monkeypatch):
    from textcaption.transcribe import MAIN_MODELS
    tmp, toasts, clip = app
    (tmp / "models" / MAIN_MODELS["q5"]).write_bytes(b"model")
    monkeypatch.setenv("FAKE_WHISPER_PROGRESS", "1")
    assert cli.main(["--output", "srt", str(clip)]) == 0
    progress = [m for m, tag in toasts if tag == "progress" and m.endswith("%")]
    assert progress[0] == "درس 1.mp3 (q8): 25%" and "درس 1.mp3 (q5): 25%" in progress
