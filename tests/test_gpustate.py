from textcaption.gpustate import forget, gpu_allowed, remember_failure


def test_allowed_until_a_failure_then_again_after_7_days(tmp_path):
    assert gpu_allowed(tmp_path, now=1000)
    remember_failure(tmp_path, "device lost", now=1000)
    assert not gpu_allowed(tmp_path, now=1000 + 6 * 86400)
    assert gpu_allowed(tmp_path, now=1000 + 7 * 86400 + 1)


def test_unreadable_state_allows_the_gpu(tmp_path):
    (tmp_path / "gpu.json").write_text("{broken")
    assert gpu_allowed(tmp_path)


def test_forget(tmp_path):
    remember_failure(tmp_path, "x")
    forget(tmp_path)
    assert gpu_allowed(tmp_path)
    forget(tmp_path)  # nothing to forget: no error
