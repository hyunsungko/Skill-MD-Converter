import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import config, detect, doctor


def machine(monkeypatch, *, marker=False, granite=False, hwp=False, gpu=None, browser=False, soffice=False,
            uv=True, python=True):
    monkeypatch.setattr(detect, "find_marker", lambda cfg: Path("/m/marker_single") if marker else None)
    monkeypatch.setattr(detect, "find_granite", lambda cfg: detect.Granite(Path("/g/python"), Path("/g/model")) if granite else None)
    monkeypatch.setattr(detect, "find_hwp_tool", lambda cfg: ["/h/python", "/h/hwp_tool.py"] if hwp else None)
    monkeypatch.setattr(detect, "find_browser", lambda cfg: Path("/b/chrome") if browser else None)
    monkeypatch.setattr(detect, "find_soffice", lambda cfg: Path("/o/soffice") if soffice else None)
    monkeypatch.setattr(detect, "find_uv", lambda: Path("/u/uv") if uv else None)
    monkeypatch.setattr(detect, "find_venv_python", lambda: Path("/p/python") if python else None)
    monkeypatch.setattr(detect, "find_hancom", lambda: False)
    monkeypatch.setattr(detect, "gpu", lambda: gpu)


def cfg_of(tmp_path):
    return config.Config(tmp_path / "home", {})


BIG = detect.Gpu("Big GPU", 24000, 20000)


def test_a_laptop_without_gpu_gets_the_light_setup_and_is_told_about_merged_cells(monkeypatch, tmp_path):
    machine(monkeypatch)
    report = doctor.build_report(cfg_of(tmp_path))
    assert report["recommend"]["profile"] == "light"
    assert "granite" not in report["recommend"]["engines"]
    assert "병합 셀" in report["recommend"]["caveat"]
    assert any(" setup light" in c for c in report["next"])


def test_a_big_nvidia_gpu_gets_the_full_setup(monkeypatch, tmp_path):
    machine(monkeypatch, gpu=BIG)
    report = doctor.build_report(cfg_of(tmp_path))
    assert report["recommend"]["profile"] == "full"
    assert report["recommend"]["engines"] == ["hwp-tool", "marker", "granite"]
    assert any(" setup full" in c for c in report["next"])


def test_a_small_gpu_is_light_and_the_reason_names_the_memory(monkeypatch, tmp_path):
    machine(monkeypatch, gpu=detect.Gpu("Small", 8000, 7000))
    report = doctor.build_report(cfg_of(tmp_path))
    assert report["recommend"]["profile"] == "light"
    assert "8000" in report["recommend"]["reason"]


def test_each_file_type_says_why_it_does_not_work(monkeypatch, tmp_path):
    machine(monkeypatch)
    report = doctor.build_report(cfg_of(tmp_path))
    assert report["can"] == []
    reasons = {c["types"]: c["reason"] for c in report["cannot"]}
    assert set(reasons) == {"HWP, HWPX", "PDF", "DOCX, PPTX, XLSX", "DOC, PPT, XLS"}
    assert all(reasons.values())


def test_office_files_need_a_browser_or_libreoffice_beside_marker(monkeypatch, tmp_path):
    machine(monkeypatch, marker=True, hwp=True)
    report = doctor.build_report(cfg_of(tmp_path))
    can = {c["types"] for c in report["can"]}
    cannot = {c["types"]: c["reason"] for c in report["cannot"]}
    assert can == {"HWP, HWPX", "PDF"}
    assert "브라우저" in cannot["DOCX, PPTX, XLSX"] and "LibreOffice" in cannot["DOC, PPT, XLS"]


def test_everything_installed_points_at_convert_and_warns_nothing(monkeypatch, tmp_path):
    machine(monkeypatch, marker=True, hwp=True, granite=True, gpu=BIG, browser=True, soffice=True)
    report = doctor.build_report(cfg_of(tmp_path))
    assert report["cannot"] == []
    assert any(" convert " in c for c in report["next"])
    assert not any(" setup " in c for c in report["next"])
    assert report["recommend"]["caveat"] is None


def test_granite_installed_but_gpu_memory_taken_is_reported_for_pdf(monkeypatch, tmp_path):
    machine(monkeypatch, marker=True, granite=True, gpu=detect.Gpu("G", 24000, 3000))
    report = doctor.build_report(cfg_of(tmp_path))
    note = next(c["note"] for c in report["can"] if c["types"] == "PDF")
    assert "3000" in note and "병합 셀" in note


def test_commands_carry_this_scripts_real_path(monkeypatch, tmp_path):
    machine(monkeypatch)
    report = doctor.build_report(cfg_of(tmp_path))
    assert all(str(doctor.SCRIPT) in c for c in report["next"] if "setup" in c)
    assert doctor.SCRIPT.name == "doc_to_context.py"


def test_missing_install_tools_is_a_problem_with_a_remedy(monkeypatch, tmp_path):
    machine(monkeypatch, uv=False, python=False)
    problems = doctor.build_report(cfg_of(tmp_path))["problems"]
    assert any("uv" in p and "Python" in p for p in problems)


def test_short_disk_is_reported_with_numbers(monkeypatch, tmp_path):
    machine(monkeypatch)
    monkeypatch.setattr(doctor, "_free_mib", lambda p: 100)
    problems = doctor.build_report(cfg_of(tmp_path))["problems"]
    assert any("100" in p and "디스크" in p for p in problems)


def test_json_output_is_valid_and_text_is_korean_sections(monkeypatch, tmp_path, capsys):
    machine(monkeypatch, gpu=BIG)
    assert doctor.run(cfg_of(tmp_path), as_json=True) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"environment", "can", "cannot", "recommend", "next"} <= set(data)
    assert data["environment"]["nvidia_gpu"]["free_mib"] == 20000
    assert doctor.run(cfg_of(tmp_path), as_json=False) == 0
    text = capsys.readouterr().out
    for heading in ("지금 되는 것", "안 되는 것", "이 환경에 권하는 구성", "다음에 칠 명령"):
        assert heading in text


def test_doctor_changes_nothing(monkeypatch, tmp_path, capsys):
    machine(monkeypatch)
    home = tmp_path / "home"
    doctor.run(cfg_of(tmp_path), as_json=False)
    doctor.run(cfg_of(tmp_path), as_json=True)
    assert not home.exists()
    assert list(tmp_path.iterdir()) == []


def test_doctor_works_on_a_real_environment_without_crashing(tmp_path, capsys):
    assert doctor.run(cfg_of(tmp_path), as_json=True) == 0
    json.loads(capsys.readouterr().out)
