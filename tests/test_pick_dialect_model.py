import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pick_dialect_model as pdm  # noqa: E402


def info(licence, *files, sha="abc123"):
    return {"sha": sha, "cardData": {"license": licence},
            "siblings": [{"rfilename": f} for f in files]}


def test_apache_with_safetensors_qualifies():
    assert pdm.qualifies(info("apache-2.0", "config.json", "model.safetensors"))
    assert pdm.qualifies(info("MIT", "config.json", "pytorch_model.bin"))


def test_non_commercial_licence_does_not_qualify():
    assert not pdm.qualifies(info("cc-by-nc-4.0", "config.json", "model.safetensors"))


def test_ctranslate2_only_files_do_not_qualify():
    assert not pdm.qualifies(info("apache-2.0", "config.json", "model.bin"))


def test_missing_licence_does_not_qualify():
    assert not pdm.qualifies({"sha": "x", "siblings": [{"rfilename": "model.safetensors"},
                                                      {"rfilename": "config.json"}]})


def test_pick_takes_first_qualifying_in_order():
    answers = {
        pdm.CANDIDATES[0]: info("cc-by-nc-4.0", "config.json", "model.safetensors"),
        pdm.CANDIDATES[1]: None,  # model gone from Hugging Face
        pdm.CANDIDATES[2]: info("apache-2.0", "config.json", "model.safetensors", sha="c3"),
        pdm.CANDIDATES[3]: info("apache-2.0", "config.json", "model.safetensors", sha="c4"),
    }
    assert pdm.pick(answers.get) == (pdm.CANDIDATES[2], "c3")


def test_pick_none_when_nothing_qualifies():
    assert pdm.pick(lambda model_id: None) is None
