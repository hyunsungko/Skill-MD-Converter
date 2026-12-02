import hashlib
import io
import os
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import config, detect, setup_engines as se

SCRIPT_REL = Path("skills/hwp-tool/scripts")


def zip_bytes() -> bytes:
    buf = io.BytesIO()
    top = "hwp-tool-abc"
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{top}/requirements.txt", "lxml>=4.9\nolefile>=0.46\n")
        z.writestr(f"{top}/{SCRIPT_REL.as_posix()}/hwp_tool.py", "# fake\n")
        z.writestr(f"{top}/{SCRIPT_REL.as_posix()}/data/caption_table.hwp", "fake")
    return buf.getvalue()


class World:
    """Stands in for the network, uv/pip and the engines, and records what was asked of them."""

    def __init__(self, monkeypatch, tmp_path):
        self.home = tmp_path / "home"
        self.cfg = config.Config(self.home, {})
        self.calls: list[list[str]] = []
        self.envs: list[dict] = []
        self.fetched: list[str] = []
        self.fail_pip_once = False
        self.payloads: dict[str, bytes] = {}
        self.gpu = None
        archive = zip_bytes()
        self.archive = archive
        monkeypatch.setattr(se, "HWP_SHA256", hashlib.sha256(archive).hexdigest())
        monkeypatch.setattr(se, "HWP_SIZE", len(archive))
        self.payloads[se.HWP_URL] = archive
        files = {"config.json": b"{}", "model.safetensors": b"weights" * 10}
        monkeypatch.setattr(se, "GRANITE_FILES", {
            n: (len(b), hashlib.sha256(b).hexdigest() if n == "model.safetensors" else None) for n, b in files.items()
        })
        for n, b in files.items():
            self.payloads[se.GRANITE_URL + n] = b
        monkeypatch.setattr(detect, "find_uv", lambda: Path("uv"))
        monkeypatch.setattr(detect, "find_venv_python", lambda: None)
        monkeypatch.setattr(detect, "gpu", lambda: self.gpu)
        monkeypatch.setattr(se, "_run", self.run)
        monkeypatch.setattr(se, "_fetch", self.fetch)
        monkeypatch.setattr(se, "_free_mib", lambda p: 10**9)

    def fetch(self, url, part, size, label):
        self.fetched.append(url)
        part.write_bytes(self.payloads[url])

    def run(self, cmd, env, cwd=None, timeout=None):
        self.calls.append(cmd)
        self.envs.append(env)
        if cmd[:2] == ["uv", "python"]:
            return 1, ""
        if cmd[:2] == ["uv", "venv"]:
            python = detect.venv_python(Path(cmd[-1]))
            python.parent.mkdir(parents=True, exist_ok=True)
            python.write_text("fake python")
            return 0, ""
        if cmd[:3] == ["uv", "pip", "install"]:
            if self.fail_pip_once:
                self.fail_pip_once = False
                raise KeyboardInterrupt
            if any(a.startswith("marker-pdf==") for a in cmd):
                exe = detect.venv_script(Path(cmd[cmd.index("--python") + 1]).parent.parent, "marker_single")
                exe.write_text("fake marker")
            return 0, ""
        if cmd[1:3] == ["-c", "pass"]:
            return 0, ""
        if cmd[1:2] == ["-c"]:
            return 0, "True\n"
        if "read" in cmd and cmd[-2] == "-o":
            Path(cmd[-1]).write_text("| 표1 0-0 |", encoding="utf-8")
            return 0, ""
        if cmd[-1] == "--help":
            return 0, "Usage: marker_single"
        if "--output_dir" in cmd:
            out = Path(cmd[cmd.index("--output_dir") + 1]) / "check"
            out.mkdir(parents=True)
            (out / "check.md").write_text("doc-to-context check", encoding="utf-8")
            return 0, ""
        raise AssertionError(f"unexpected command {cmd}")

    def installs(self):
        return [c for c in self.calls if c[:3] == ["uv", "pip", "install"]]

    def engine(self, name):
        return self.home / "engines" / name


def make_link(link: Path, target: Path) -> None:
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        if os.name != "nt":
            pytest.skip("cannot create symlinks here")
        import subprocess
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        if done.returncode != 0:
            pytest.skip("cannot create links here")


@pytest.fixture
def world(monkeypatch, tmp_path):
    return World(monkeypatch, tmp_path)


def test_unknown_name_and_missing_name_are_argument_errors(world, capsys):
    assert se.run(world.cfg, ["nope"], yes=True) == 2
    assert se.run(world.cfg, [], yes=True) == 2
    assert not world.home.exists()


def test_without_yes_in_a_non_interactive_run_nothing_happens(world, capsys):
    assert se.run(world.cfg, ["marker"], yes=False) == 2
    assert not world.home.exists()
    assert world.calls == []


def test_answering_no_installs_nothing_and_yes_installs(world, monkeypatch):
    monkeypatch.setattr(sys, "stdin", type("T", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert se.run(world.cfg, ["hwp-tool"], yes=False) == 1
    assert detect.find_hwp_tool(world.cfg) is None
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    assert se.run(world.cfg, ["hwp-tool"], yes=False) == 0
    assert detect.find_hwp_tool(world.cfg) is not None


def test_what_will_be_downloaded_and_the_marker_licence_are_printed_first(world, capsys):
    se.run(world.cfg, ["marker"], yes=True)
    out = capsys.readouterr().out
    assert out.index("라이선스") < out.index("== marker 설치 ==")
    assert "OpenRAIL-M" in out and "US$5M" in out and "marker-pdf 2.2.0" in out


def test_installing_hwp_tool_and_marker_makes_both_findable_and_runs_smoke_checks(world, capsys):
    assert se.run(world.cfg, ["marker", "hwp-tool"], yes=True) == 0
    assert detect.find_marker(world.cfg) is not None
    assert detect.find_hwp_tool(world.cfg) is not None
    assert "점검 통과" in capsys.readouterr().out
    pins = " ".join(" ".join(c) for c in world.installs())
    assert "marker-pdf==2.2.0" in pins and "olefile" in pins and "pymupdf" not in pins.lower()


def test_second_run_skips_everything(world, capsys):
    se.run(world.cfg, ["marker", "hwp-tool"], yes=True)
    calls, fetched = len(world.calls), len(world.fetched)
    capsys.readouterr()
    assert se.run(world.cfg, ["marker", "hwp-tool"], yes=True) == 0
    assert len(world.fetched) == fetched
    assert [c for c in world.calls[calls:] if c[:2] != ["uv", "python"]] == []
    assert "건너뜀" in capsys.readouterr().out


def test_a_changed_pin_is_reinstalled_instead_of_skipped(world, monkeypatch):
    se.run(world.cfg, ["marker"], yes=True)
    monkeypatch.setattr(se, "MARKER_VERSION", "9.9.9")
    before = len(world.installs())
    assert se.run(world.cfg, ["marker"], yes=True) == 0
    assert len(world.installs()) > before


def test_an_interrupted_install_is_not_counted_and_the_rerun_finishes_it(world):
    world.fail_pip_once = True
    with pytest.raises(KeyboardInterrupt):
        se.run(world.cfg, ["marker"], yes=True)
    assert detect.find_marker(world.cfg) is None
    assert se.run(world.cfg, ["marker"], yes=True) == 0
    assert detect.find_marker(world.cfg) is not None
    assert len([c for c in world.calls if c[:2] == ["uv", "venv"]]) == 1


def test_leftover_temp_files_from_a_dead_run_are_cleared(world):
    folder = world.engine("hwp-tool")
    (folder / "src.tmp" / "junk").mkdir(parents=True)
    (folder / "archive.zip.part").write_bytes(b"half")
    assert se.run(world.cfg, ["hwp-tool"], yes=True) == 0
    assert sorted(p.name for p in folder.iterdir() if p.name.endswith((".tmp", ".part"))) == []


def test_a_newer_pinned_hwp_tool_replaces_the_installed_source(world, monkeypatch):
    assert se.run(world.cfg, ["hwp-tool"], yes=True) == 0
    script = detect.hwp_tool_script(world.cfg)
    script.write_text("# old release", encoding="utf-8")
    monkeypatch.setattr(se, "HWP_COMMIT", "f" * 40)
    world.payloads[se.HWP_URL] = world.archive
    world.fetched.clear()
    assert se.run(world.cfg, ["hwp-tool"], yes=True) == 0
    assert world.fetched == [se.HWP_URL]
    assert detect.hwp_tool_script(world.cfg).read_text(encoding="utf-8").strip() == "# fake"


def test_hwp_archive_with_the_wrong_sha256_is_rejected(world, monkeypatch, capsys):
    monkeypatch.setattr(se, "HWP_SHA256", "0" * 64)
    assert se.run(world.cfg, ["hwp-tool"], yes=True) == 1
    folder = world.engine("hwp-tool")
    assert not (folder / "src").exists() and not (folder / "archive.zip.part").exists()
    assert detect.find_hwp_tool(world.cfg) is None
    assert "sha256" in capsys.readouterr().out


def test_failed_smoke_check_leaves_the_engine_not_installed(world, monkeypatch):
    original = world.run
    monkeypatch.setattr(se, "_run", lambda cmd, env, cwd=None, timeout=None: (1, "boom") if cmd[-1] == "--help" else original(cmd, env, cwd, timeout))
    assert se.run(world.cfg, ["marker"], yes=True) == 1
    assert detect.find_marker(world.cfg) is None


def test_everything_stays_under_home_and_registry_and_path_are_untouched(world, tmp_path):
    se.run(world.cfg, ["marker", "hwp-tool"], yes=True)
    assert [p.name for p in tmp_path.iterdir()] == ["home"]
    env = next(e for c, e in zip(world.calls, world.envs) if c[:3] == ["uv", "pip", "install"])
    assert env["UV_PYTHON_NO_REGISTRY"] == "1" and env["UV_PYTHON_INSTALL_BIN"] == "0"
    for key in ("UV_PYTHON_INSTALL_DIR", "UV_CACHE_DIR", "PIP_CACHE_DIR", "HF_HOME"):
        assert Path(env[key]).is_relative_to(world.home)


def test_linux_without_nvidia_gets_cpu_torch_and_with_nvidia_the_default(world, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    se.run(world.cfg, ["marker"], yes=True)
    assert any(se.CPU_INDEX in c for c in world.installs())
    se.run(world.cfg, ["marker"], yes=True, remove=True)
    world.gpu = detect.Gpu("G", 24000, 20000)
    world.calls.clear()
    se.run(world.cfg, ["marker"], yes=True)
    assert not any(se.CPU_INDEX in c for c in world.installs())


def test_pip_is_used_when_uv_is_absent(world, monkeypatch):
    monkeypatch.setattr(detect, "find_uv", lambda: None)
    monkeypatch.setattr(detect, "find_venv_python", lambda: Path("py3"))
    seen = []

    def run(cmd, env, cwd=None, timeout=None):
        seen.append(cmd)
        if cmd[1:3] == ["-m", "venv"]:
            python = detect.venv_python(Path(cmd[-1]))
            python.parent.mkdir(parents=True, exist_ok=True)
            python.write_text("fake")
            return 0, ""
        if cmd[1:3] == ["-m", "pip"]:
            return 0, ""
        return world.run(cmd, env)

    monkeypatch.setattr(se, "_run", run)
    assert se.run(world.cfg, ["hwp-tool"], yes=True) == 0
    assert any(c[1:4] == ["-m", "pip", "install"] and "olefile==0.47" in c for c in seen)


def test_without_uv_or_python_it_says_what_to_install_and_changes_nothing(world, monkeypatch, capsys):
    monkeypatch.setattr(detect, "find_uv", lambda: None)
    assert se.run(world.cfg, ["marker"], yes=True) == 1
    assert "uv" in capsys.readouterr().out
    assert not world.home.exists()


def test_not_enough_disk_refuses_with_numbers_before_touching_anything(world, monkeypatch, capsys):
    monkeypatch.setattr(se, "_free_mib", lambda p: 50)
    assert se.run(world.cfg, ["marker"], yes=True) == 1
    out = capsys.readouterr().out
    assert "50" in out and "모자랍니다" in out
    assert not world.home.exists()


def test_light_and_full_expand_to_the_engines_they_name():
    assert se.expand(["light"]) == ["hwp-tool", "marker"]
    assert se.expand(["full"]) == ["hwp-tool", "marker", "granite"]
    assert se.expand(["marker", "light"]) == ["marker", "hwp-tool"]


def test_granite_is_refused_without_a_big_enough_nvidia_gpu(world, capsys):
    assert se.run(world.cfg, ["granite"], yes=True) == 1
    world.gpu = detect.Gpu("Small", 8000, 8000)
    assert se.run(world.cfg, ["granite"], yes=True) == 1
    assert "8000" in capsys.readouterr().out
    assert not world.home.exists()


def test_granite_with_fakes_downloads_verifies_and_is_found(world):
    world.gpu = detect.Gpu("Big", 24000, 20000)
    assert se.run(world.cfg, ["granite"], yes=True) == 0
    found = detect.find_granite(world.cfg)
    assert found is not None and (found.model / "model.safetensors").is_file()
    pins = " ".join(" ".join(c) for c in world.installs())
    assert "torch==2.9.1+cu128" in pins and "transformers==5.24.1" in pins and "docling-core==2.108.0" in pins
    assert "pymupdf" not in pins.lower() or "pypdfium2" in pins
    fetched = len(world.fetched)
    assert se.run(world.cfg, ["granite"], yes=True) == 0
    assert len(world.fetched) == fetched


def test_granite_model_with_wrong_sha256_is_deleted_and_not_installed(world, monkeypatch):
    world.gpu = detect.Gpu("Big", 24000, 20000)
    url = se.GRANITE_URL + "model.safetensors"
    world.payloads[url] = b"x" * len(world.payloads[url])
    assert se.run(world.cfg, ["granite"], yes=True) == 1
    model = world.engine("granite") / "model"
    assert not (model / "model.safetensors").exists() and not (model / "model.safetensors.part").exists()
    assert detect.find_granite(world.cfg) is None


def test_granite_half_downloaded_file_is_replaced_and_finished(world):
    world.gpu = detect.Gpu("Big", 24000, 20000)
    model = world.engine("granite") / "model"
    model.mkdir(parents=True)
    (model / "model.safetensors").write_bytes(b"short")
    assert se.run(world.cfg, ["granite"], yes=True) == 0
    assert detect.find_granite(world.cfg) is not None


def test_granite_without_cuda_after_install_fails_the_smoke_check(world, monkeypatch):
    world.gpu = detect.Gpu("Big", 24000, 20000)
    original = world.run
    monkeypatch.setattr(se, "_run", lambda cmd, env, cwd=None, timeout=None: (0, "False\n") if cmd[1:2] == ["-c"] and cmd[2] != "pass" else original(cmd, env, cwd, timeout))
    assert se.run(world.cfg, ["granite"], yes=True) == 1
    assert detect.find_granite(world.cfg) is None


def test_remove_deletes_only_that_engine_folder(world, capsys):
    se.run(world.cfg, ["marker", "hwp-tool"], yes=True)
    capsys.readouterr()
    assert se.run(world.cfg, ["marker"], yes=True, remove=True) == 0
    assert not world.engine("marker").exists()
    assert world.engine("hwp-tool").is_dir()
    assert str(world.engine("marker")) in capsys.readouterr().out


def test_remove_needs_consent_and_missing_engine_is_not_an_error(world):
    se.run(world.cfg, ["hwp-tool"], yes=True)
    assert se.run(world.cfg, ["hwp-tool"], yes=False, remove=True) == 2
    assert world.engine("hwp-tool").is_dir()
    assert se.run(world.cfg, ["granite"], yes=True, remove=True) == 0


def test_remove_rejects_names_that_are_not_engines(world):
    (world.home / "engines").mkdir(parents=True)
    keep = world.home / "keep.txt"
    keep.write_text("x")
    for bad in ("..", "../keep.txt", "light", str(world.home)):
        assert se.run(world.cfg, [bad], yes=True, remove=True) == 2
    assert keep.exists()


def test_remove_refuses_an_engine_folder_that_is_a_link_to_somewhere_else(world, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep")
    (world.home / "engines").mkdir(parents=True)
    make_link(world.engine("marker"), outside)
    assert se.run(world.cfg, ["marker"], yes=True, remove=True) == 1
    assert (outside / "precious.txt").read_text() == "keep"


def test_remove_refuses_when_a_link_hides_inside_the_folder(world, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep")
    folder = world.engine("marker")
    folder.mkdir(parents=True)
    make_link(folder / "inner", outside)
    assert se.run(world.cfg, ["marker"], yes=True, remove=True) == 1
    assert (outside / "precious.txt").exists() and folder.exists()
