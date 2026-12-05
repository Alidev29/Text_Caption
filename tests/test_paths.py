from textcaption import paths


def test_bin_and_models_default_to_package_folders(monkeypatch):
    monkeypatch.delenv("TEXTCAPTION_BIN", raising=False)
    monkeypatch.delenv("TEXTCAPTION_MODELS", raising=False)
    assert paths.bin_dir() == paths.package_root() / "bin"
    assert paths.models_dir() == paths.package_root() / "models"


def test_bin_and_models_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("TEXTCAPTION_BIN", str(tmp_path / "b"))
    monkeypatch.setenv("TEXTCAPTION_MODELS", str(tmp_path / "m"))
    assert paths.bin_dir() == tmp_path / "b" and paths.models_dir() == tmp_path / "m"


def test_app_home_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("TEXTCAPTION_HOME", str(tmp_path / "h"))
    assert paths.app_home() == tmp_path / "h" and (tmp_path / "h").is_dir()


def test_install_dir_is_programs_textcaption(monkeypatch, tmp_path):
    monkeypatch.delenv("TEXTCAPTION_INSTALL_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.install_dir() == tmp_path / "Programs" / "TextCaption"


def test_launcher_only_in_the_portable_package(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "PORTABLE_SCRIPT", None)
    assert paths.launcher() is None
    monkeypatch.setattr(paths, "PORTABLE_SCRIPT", tmp_path / "app" / "run.py")
    assert paths.launcher() == [tmp_path / "python" / "pythonw.exe", tmp_path / "app" / "run.py"]
    assert paths.package_root() == tmp_path
