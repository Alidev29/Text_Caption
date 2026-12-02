import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_smoke  # noqa: E402
from textcaption.compare import RUNS, RunReport, results_text  # noqa: E402


def _folder(tmp_path, reports):
    (tmp_path / "results.txt").write_text(results_text("x.mp4", 11.0, reports), encoding="utf-8")
    (tmp_path / "A_graphics_prompt_1_beam_search_BOM.srt").write_text("1\n", encoding="utf-8")
    return tmp_path


def _ci_like(status="ok"):
    """What CI gives: no graphics chip, so A-D fall back to the CPU."""
    return [RunReport(r, status, 9.0, "cpu", 40.0, "en") for r in RUNS]


def test_ci_like_results_pass(tmp_path):
    assert check_smoke.main(_folder(tmp_path, _ci_like())) == 0


def test_failed_status_mentioning_ok_is_caught(tmp_path):
    reports = _ci_like()
    reports[1] = RunReport(RUNS[1], "failed: exit code 1: not ok", 9.0, "cpu", None, None)
    assert check_smoke.main(_folder(tmp_path, reports)) == 1


def test_cpu_run_reported_on_gpu_is_caught(tmp_path):
    reports = _ci_like()
    reports[4] = RunReport(RUNS[4], "ok", 9.0, "gpu", 40.0, "en")
    assert check_smoke.main(_folder(tmp_path, reports)) == 1
