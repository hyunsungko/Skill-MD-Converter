"""End to end: drives only the CLI (`doc_to_context.py convert ...`) with the machine's own DOC_TO_CONTEXT_HOME.

Samples come from the folder named by DOC_TO_CONTEXT_SAMPLES, or are built into a temp folder by
tests/samples/make_samples.py. A sample that cannot be built, or whose engine is not installed, is skipped with the reason.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import scoring

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "skills" / "doc-to-context" / "scripts"
CLI = SCRIPTS / "doc_to_context.py"
GOLD = json.loads((TESTS / "samples" / "gold.json").read_text(encoding="utf-8"))

CER_MAX = {"text.pdf": 0.02, "table.pdf": 0.02, "scan.pdf": 0.05, "slides.pptx": 0.02,
           "doc.docx": 0.10, "sheet.xlsx": 0.10, "memo.hwp": 0.05, "memo.hwpx": 0.05}
NUMBER_RECALL_MIN = {"scan.pdf": 0.80}
NUMBER_RECALL_DEFAULT = 0.90
TABLE_CELL_RECALL_MIN = 0.90
TABLE_COMPLETE_ROWS_MIN = 0.70
CONVERT_TIMEOUT_S = 3600
QUICK_TIMEOUT_S = 600

PDFS = ("text.pdf", "table.pdf", "scan.pdf")
OFFICE = ("slides.pptx", "doc.docx", "sheet.xlsx")
HWP = ("memo.hwp", "memo.hwpx")


def _detect():
    if not CLI.is_file():
        return None, f"CLI not present: {CLI.name}"
    sys.path.insert(0, str(SCRIPTS))
    try:
        from d2c import config, detect

        return (detect, config.load()), None
    except Exception as e:
        return None, f"cannot read engine setup ({e})"


_DETECT, _DETECT_ERR = _detect()


def missing_engine(sample):
    """Name of the engine this sample needs and the machine lacks, or None."""
    if _DETECT is None:
        return _DETECT_ERR
    d, cfg = _DETECT
    if sample in HWP:
        return None if d.find_hwp_tool(cfg) else "hwp-tool is not installed"
    if not d.find_marker(cfg):
        return "marker is not installed"
    if sample in OFFICE and not (d.find_browser(cfg) or d.find_soffice(cfg)):
        return "browser or soffice is not installed (needed to turn Office files into PDF)"
    return None


def cli(*args, cwd, timeout=QUICK_TIMEOUT_S):
    return subprocess.run(
        [sys.executable, str(CLI), *map(str, args)], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )


def _load_maker():
    spec = importlib.util.spec_from_file_location("make_samples", TESTS / "samples" / "make_samples.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    """name -> Path of each sample that exists or could be built, else name -> skip reason."""
    given = os.environ.get("DOC_TO_CONTEXT_SAMPLES")
    folder = Path(given) if given else tmp_path_factory.mktemp("samples")
    maker = _load_maker() if not given else None
    out = {}
    for name in maker.NAMES if maker else sorted(GOLD):
        path = folder / name
        if not path.is_file() and maker:
            try:
                maker.build_one(name, folder)
            except (ImportError, SystemExit, OSError, RuntimeError) as e:
                out[name] = f"sample cannot be built ({str(e).splitlines()[0] if str(e) else type(e).__name__})"
                continue
        out[name] = path if path.is_file() else f"sample missing in {folder}"
    return out


def sample(samples, name):
    s = samples[name]
    if not isinstance(s, Path):
        pytest.skip(s)
    reason = missing_engine(name)
    if reason:
        pytest.skip(reason)
    return s


@pytest.fixture(scope="session")
def converted(samples, tmp_path_factory):
    """One CLI run over every convertible sample. Returns (output dir, CompletedProcess or None, names)."""
    names = [n for n in GOLD if isinstance(samples[n], Path) and not missing_engine(n)]
    out = tmp_path_factory.mktemp("converted") / "AI_Context"
    if not names:
        return out, None, []
    r = cli("convert", *[samples[n] for n in names], "-o", out, cwd=out.parent, timeout=CONVERT_TIMEOUT_S)
    return out, r, names


def md_of(converted, name):
    out, r, names = converted
    if name not in names:
        pytest.skip(missing_engine(name) or "sample not available")
    assert r.returncode == 0, f"convert exit {r.returncode}\n{r.stdout}\n{r.stderr}"
    f = out / f"{name}.md"
    assert f.is_file(), f"{f.name} not written"
    return f.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", list(PDFS + OFFICE + HWP))
def test_text_and_numbers(converted, name):
    md = md_of(converted, name)
    assert scoring.cer(scoring.gold_prose(GOLD[name]), scoring.prose(md)) <= CER_MAX[name]
    assert scoring.number_recall(GOLD[name]["text"], md) >= NUMBER_RECALL_MIN.get(name, NUMBER_RECALL_DEFAULT)


@pytest.mark.parametrize("name", [n for n in GOLD if GOLD[n]["tables"]])
def test_tables(converted, name):
    md = md_of(converted, name)
    record = json.loads((converted[0] / "records" / f"{name}.json").read_text(encoding="utf-8"))
    scores = [scoring.table_score(t["rows"], md) for t in GOLD[name]["tables"]]
    if name in PDFS + OFFICE and all(p["engine"] == "marker" for p in record["pages"]):
        assert any("granite 없이" in w for w in record["warnings"])
        if any(s.cell_recall < TABLE_CELL_RECALL_MIN or s.complete_rows < TABLE_COMPLETE_ROWS_MIN for s in scores):
            pytest.xfail(f"known limit: merged tables without granite ({scores})")
    for s in scores:
        assert s.cell_recall >= TABLE_CELL_RECALL_MIN, s
        assert s.complete_rows >= TABLE_COMPLETE_ROWS_MIN, s


def test_index_and_records_written(converted):
    out, r, names = converted
    if not names:
        pytest.skip("no engine installed")
    assert (out / "INDEX.md").is_file()
    for n in names:
        rec = json.loads((out / "records" / f"{n}.json").read_text(encoding="utf-8"))
        assert len(rec["sha256"]) == 64 and rec["pages"]


@pytest.fixture()
def pdf_pair(samples, tmp_path):
    for n in ("text.pdf", "table.pdf"):
        sample(samples, n)
    d = tmp_path / "in"
    d.mkdir()
    for n in ("text.pdf", "table.pdf"):
        shutil.copy(samples[n], d / n)
    return d


def _stamp(path):
    return path.stat().st_mtime_ns


def test_rerun_converts_nothing(pdf_pair, tmp_path):
    out = tmp_path / "AI_Context"
    files = [pdf_pair / "text.pdf", pdf_pair / "table.pdf"]
    assert cli("convert", *files, "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S).returncode == 0
    before = {n: (_stamp(out / f"{n}.md"), _stamp(out / "records" / f"{n}.json")) for n in ("text.pdf", "table.pdf")}
    assert cli("convert", *files, "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S).returncode == 0
    after = {n: (_stamp(out / f"{n}.md"), _stamp(out / "records" / f"{n}.json")) for n in ("text.pdf", "table.pdf")}
    assert before == after


def test_edited_sample_reconverts_only_itself(pdf_pair, tmp_path):
    out = tmp_path / "AI_Context"
    files = [pdf_pair / "text.pdf", pdf_pair / "table.pdf"]
    assert cli("convert", *files, "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S).returncode == 0
    old = {n: _stamp(out / f"{n}.md") for n in ("text.pdf", "table.pdf")}
    old_sha = json.loads((out / "records" / "text.pdf.json").read_text(encoding="utf-8"))["sha256"]
    with open(pdf_pair / "text.pdf", "ab") as f:
        f.write(b"\n% edited\n")
    assert cli("convert", *files, "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S).returncode == 0
    assert _stamp(out / "table.pdf.md") == old["table.pdf"]
    assert _stamp(out / "text.pdf.md") > old["text.pdf"]
    assert json.loads((out / "records" / "text.pdf.json").read_text(encoding="utf-8"))["sha256"] != old_sha


def test_merge_writes_all_md_with_every_document(pdf_pair, tmp_path):
    out = tmp_path / "AI_Context"
    r = cli("convert", pdf_pair / "text.pdf", pdf_pair / "table.pdf", "--merge", "-o", out, cwd=tmp_path,
            timeout=CONVERT_TIMEOUT_S)
    assert r.returncode == 0, r.stderr
    merged = scoring.strip_markup((out / "ALL.md").read_text(encoding="utf-8"))
    assert scoring.normalize("분기 운영 점검 안내") in merged
    assert scoring.normalize("지역별 매출 보고") in merged


def test_no_images_leaves_no_picture_files(pdf_pair, tmp_path):
    out = tmp_path / "AI_Context"
    r = cli("convert", pdf_pair / "text.pdf", "--no-images", "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S)
    assert r.returncode == 0, r.stderr
    pictures = [p for p in (out / "assets").rglob("*") if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp"}] \
        if (out / "assets").exists() else []
    assert pictures == []
    assert "![" not in (out / "text.pdf.md").read_text(encoding="utf-8")


def test_file_name_with_spaces_and_korean(samples, tmp_path):
    src = sample(samples, "text.pdf")
    name = "분기 점검 안내 (최종 1).pdf"
    d = tmp_path / "받은 파일"
    d.mkdir()
    shutil.copy(src, d / name)
    out = tmp_path / "AI_Context"
    r = cli("convert", d / name, "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S)
    assert r.returncode == 0, r.stderr
    assert scoring.cer(GOLD["text.pdf"]["text"], (out / f"{name}.md").read_text(encoding="utf-8")) <= CER_MAX["text.pdf"]


def test_corrupt_pdf_fails_with_exit_1_and_others_still_convert(samples, tmp_path):
    src = sample(samples, "text.pdf")
    d = tmp_path / "in"
    d.mkdir()
    (d / "broken.pdf").write_bytes(b"%PDF-1.4\nthis is not a pdf\n")
    shutil.copy(src, d / "good.pdf")
    out = tmp_path / "AI_Context"
    r = cli("convert", d / "broken.pdf", d / "good.pdf", "-o", out, cwd=tmp_path, timeout=CONVERT_TIMEOUT_S)
    assert r.returncode == 1, f"exit {r.returncode}\n{r.stdout}\n{r.stderr}"
    assert (out / "good.pdf.md").is_file()
    assert not (out / "broken.pdf.md").exists()
    assert "broken.pdf" in r.stdout + r.stderr


@pytest.mark.skipif(_DETECT is None, reason=_DETECT_ERR or "")
def test_unsupported_extension_exits_2(tmp_path):
    f = tmp_path / "data.xyz"
    f.write_text("x", encoding="utf-8")
    r = cli("convert", f, "-o", tmp_path / "out", cwd=tmp_path)
    assert r.returncode == 2, f"exit {r.returncode}\n{r.stdout}\n{r.stderr}"
    assert not (tmp_path / "out" / "data.xyz.md").exists()
