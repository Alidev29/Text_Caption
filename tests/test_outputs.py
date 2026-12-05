import errno

import pytest

from textcaption import outputs
from textcaption.outputs import CannotWrite, check_writable, output_paths, remove_partials, write_outputs


def _src(tmp_path, name="clip.mp4"):
    src = tmp_path / name
    src.touch()
    return src


def test_plain_names_when_free(tmp_path):
    src = _src(tmp_path, "درس 1.mp4")
    assert {k: p.name for k, p in output_paths(src, ("srt", "md")).items()} == {"srt": "درس 1.srt", "md": "درس 1.md"}


def test_existing_srt_alone_moves_both_to_2(tmp_path):
    src = _src(tmp_path)
    (tmp_path / "clip.srt").write_text("mine")
    assert [p.name for p in output_paths(src, ("srt", "md")).values()] == ["clip (2).srt", "clip (2).md"]


def test_only_the_wanted_kind_is_checked(tmp_path):
    src = _src(tmp_path)
    (tmp_path / "clip.srt").write_text("mine")
    assert output_paths(src, ("md",))["md"].name == "clip.md"


def test_write_outputs_never_touches_an_existing_file(tmp_path):
    src = _src(tmp_path)
    (tmp_path / "clip.md").write_text("edited")
    out = write_outputs(src, {"srt": "1\n", "md": "# clip\n"})
    assert (tmp_path / "clip.md").read_text() == "edited" and out["md"].name == "clip (2).md"
    assert out["srt"].read_bytes() == b"1\n" and not list(tmp_path.glob("~*"))


def test_write_outputs_writes_only_what_was_asked(tmp_path):
    src = _src(tmp_path)
    write_outputs(src, {"md": "# clip\n"})
    assert sorted(p.name for p in tmp_path.iterdir()) == ["clip.md", "clip.mp4"]


def test_arabic_text_is_utf8_without_bom(tmp_path):
    out = write_outputs(_src(tmp_path), {"srt": "مرحبا\n"})
    assert out["srt"].read_bytes() == "مرحبا\n".encode("utf-8")


def test_failed_write_leaves_no_partial_files(tmp_path, monkeypatch):
    src = _src(tmp_path)

    def broken(a, b):
        raise OSError(errno.EIO, "disk error")
    monkeypatch.setattr(outputs, "_replace", broken)
    with pytest.raises(OSError):
        write_outputs(src, {"srt": "1\n", "md": "# clip\n"})
    assert sorted(p.name for p in tmp_path.iterdir()) == ["clip.mp4"]


def _raise(exc):
    def opener(*a, **k):
        raise exc
    return opener


def test_unwritable_folder_raises_cannot_write(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.open", _raise(PermissionError(13, "denied")))
    with pytest.raises(CannotWrite):
        check_writable(tmp_path)


def test_disk_full_is_not_hidden_as_cannot_write(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.open", _raise(OSError(errno.ENOSPC, "full")))
    with pytest.raises(OSError) as e:
        check_writable(tmp_path)
    assert not isinstance(e.value, CannotWrite)


def test_check_writable_leaves_nothing_behind(tmp_path):
    check_writable(tmp_path)
    assert not list(tmp_path.iterdir())


def test_remove_partials_only_removes_this_files_partials(tmp_path):
    src = _src(tmp_path)
    for name in ("~clip.srt.partial", "~clip (2).md.partial", "~other.srt.partial", "clip.srt"):
        (tmp_path / name).write_text("x")
    remove_partials(src)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["clip.mp4", "clip.srt", "~other.srt.partial"]


def test_remove_partials_with_brackets_in_the_name(tmp_path):
    src = _src(tmp_path, "clip [1].mp4")
    (tmp_path / "~clip [1].srt.partial").write_text("x")
    remove_partials(src)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["clip [1].mp4"]
