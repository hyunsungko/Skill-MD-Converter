import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import config


def test_home_comes_from_one_environment_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("DOC_TO_CONTEXT_HOME", str(tmp_path))
    assert config.load().home == tmp_path


def test_no_config_file_means_no_paths(tmp_path):
    assert config.load(tmp_path).path("marker") is None


def test_saving_twice_keeps_both_and_is_repeatable(tmp_path):
    config.save_path("marker", tmp_path / "한글 폴더", tmp_path)
    config.save_path("granite", tmp_path / "g", tmp_path)
    before = (tmp_path / "config.json").read_bytes()
    config.save_path("granite", tmp_path / "g", tmp_path)
    assert (tmp_path / "config.json").read_bytes() == before
    assert config.load(tmp_path).path("marker") == tmp_path / "한글 폴더"


@pytest.mark.parametrize("text", ["{", '{"paths": []}', '{"paths": {"marker": 1}}', json.dumps({"paths": {"typo": "x"}})])
def test_bad_config_is_refused_with_the_file_name(tmp_path, text):
    (tmp_path / "config.json").write_text(text, encoding="utf-8")
    with pytest.raises(config.ConfigError, match="config.json"):
        config.load(tmp_path)
