import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import config, detect


def cfg_at(home: Path, **paths) -> config.Config:
    return config.Config(home, {k: str(v) for k, v in paths.items()})


def touch(p: Path, text: str = "x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def finished(folder: Path) -> None:
    touch(folder / detect.MARKER_FILE, json.dumps({"versions": {}}))


@pytest.fixture(autouse=True)
def empty_path(monkeypatch, tmp_path):
    bare = tmp_path / "emptybin"
    bare.mkdir()
    monkeypatch.setenv("PATH", str(bare))
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "SYSTEMROOT"):
        monkeypatch.setenv(var, str(tmp_path / "nowhere"))


def test_marker_is_found_in_the_default_place_only_when_the_install_finished(tmp_path):
    home = tmp_path / "home"
    folder = home / "engines" / "marker"
    exe = touch(detect.venv_script(folder / ".venv", "marker_single"))
    cfg = cfg_at(home)
    assert detect.find_marker(cfg) is None
    finished(folder)
    assert detect.find_marker(cfg) == exe


def test_marker_path_in_config_wins_and_a_wrong_one_is_not_replaced_by_a_guess(tmp_path):
    mine = touch(tmp_path / "mine" / "marker_single")
    assert detect.find_marker(cfg_at(tmp_path / "home", marker=mine)) == mine
    assert detect.find_marker(cfg_at(tmp_path / "home", marker=tmp_path / "gone")) is None


def test_marker_on_path_is_found(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    name = "marker_single.bat" if os.name == "nt" else "marker_single"
    exe = touch(bin_dir / name)
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    found = detect.find_marker(cfg_at(tmp_path / "home"))
    assert found is not None and found.name.lower() == name


def test_granite_needs_the_environment_the_model_and_the_finished_mark(tmp_path):
    home = tmp_path / "home"
    folder = home / "engines" / "granite"
    cfg = cfg_at(home)
    python = touch(detect.venv_python(folder / ".venv"))
    assert detect.find_granite(cfg) is None
    touch(folder / "model" / "model.safetensors")
    assert detect.find_granite(cfg) is None
    finished(folder)
    found = detect.find_granite(cfg)
    assert found == detect.Granite(python, folder / "model")


def test_granite_config_points_at_a_folder_with_venv_and_model(tmp_path):
    folder = tmp_path / "elsewhere"
    touch(detect.venv_python(folder / ".venv"))
    touch(folder / "model" / "model.safetensors")
    finished(folder)
    found = detect.find_granite(cfg_at(tmp_path / "home", granite=folder))
    assert found is not None and found.model == folder / "model"


def test_hwp_tool_command_is_python_then_script(tmp_path):
    home = tmp_path / "home"
    cfg = cfg_at(home)
    folder = home / "engines" / "hwp-tool"
    python = touch(detect.venv_python(folder / ".venv"))
    script = touch(detect.hwp_tool_script(cfg))
    assert detect.find_hwp_tool(cfg) is None
    finished(folder)
    assert detect.find_hwp_tool(cfg) == [str(python), str(script)]


def test_hwp_tool_script_in_config_runs_with_some_python(tmp_path):
    script = touch(tmp_path / "hwp_tool.py")
    command = detect.find_hwp_tool(cfg_at(tmp_path / "home", hwp_tool=script))
    assert command is not None and command[1] == str(script)
    assert detect.find_hwp_tool(cfg_at(tmp_path / "home", hwp_tool=tmp_path / "no.py")) is None


def test_browser_and_soffice_from_config(tmp_path):
    chrome = touch(tmp_path / "chrome")
    office = touch(tmp_path / "soffice")
    cfg = cfg_at(tmp_path / "home", browser=chrome, soffice=office)
    assert detect.find_browser(cfg) == chrome
    assert detect.find_soffice(cfg) == office


def test_nothing_found_is_none_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "IS_WINDOWS", False)
    monkeypatch.setattr(sys, "platform", "linux")
    cfg = cfg_at(tmp_path / "home")
    assert detect.find_browser(cfg) is None
    assert detect.find_soffice(cfg) is None
    assert detect.find_marker(cfg) is None


def test_browser_on_windows_install_location(tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "IS_WINDOWS", True)
    root = tmp_path / "pf"
    edge = touch(root / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    monkeypatch.setenv("PROGRAMFILES", str(root))
    assert detect.find_browser(cfg_at(tmp_path / "home")) == edge


def fake_smi(monkeypatch, output):
    monkeypatch.setattr(detect, "_nvidia_smi", lambda: Path("nvidia-smi"))
    monkeypatch.setattr(detect, "_run_text", lambda cmd, timeout=15: output)


def test_gpu_is_read_from_nvidia_smi(monkeypatch):
    fake_smi(monkeypatch, "NVIDIA GeForce RTX 4090, 24564, 20000\n")
    assert detect.gpu() == detect.Gpu("NVIDIA GeForce RTX 4090", 24564, 20000)


def test_with_two_gpus_the_one_with_more_free_memory_is_reported(monkeypatch):
    fake_smi(monkeypatch, "Small, 8000, 7000\nBig, 24000, 23000\n")
    assert detect.gpu().name == "Big"


def test_gpu_is_none_when_absent_or_unreadable(monkeypatch):
    monkeypatch.setattr(detect, "_nvidia_smi", lambda: None)
    assert detect.gpu() is None
    fake_smi(monkeypatch, None)
    assert detect.gpu() is None
    fake_smi(monkeypatch, "garbage without numbers\n")
    assert detect.gpu() is None


def test_runtime_env_keeps_caches_under_home(tmp_path):
    env = detect.runtime_env(cfg_at(tmp_path))
    for key in ("HF_HOME", "XDG_CACHE_HOME", "MODEL_CACHE_DIR", "TORCH_HOME"):
        assert Path(env[key]).is_relative_to(tmp_path)
