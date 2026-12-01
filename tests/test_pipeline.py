import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import fakes_a  # noqa: E402
import doc_to_context  # noqa: E402,F401  (path set by fakes_a)

from d2c import pipeline  # noqa: E402

THREE = "first\fsecond TABLE\fthird PIC"


@pytest.fixture
def m(monkeypatch, tmp_path):
    return fakes_a.install(monkeypatch, tmp_path)


def pdf(folder: Path, name="a.pdf", text=THREE) -> Path:
    folder.mkdir(exist_ok=True)
    p = folder / name
    p.write_text(text, encoding="utf-8")
    return p


def run(m, paths, out, **kw):
    return pipeline.convert_all(m.cfg, paths, out, **kw)


def test_table_page_goes_to_granite_and_the_tree_is_written(m, tmp_path):
    out = tmp_path / "AI_Context"
    [r] = run(m, [pdf(tmp_path / "in")], out, merged=True)
    assert r.status == "done" and r.pages == 3
    md = (out / "a.pdf.md").read_text(encoding="utf-8")
    assert "marker:first" in md and "granite:2" in md and "marker:second" not in md
    assert "assets/a.pdf/_page_2_Picture_1.jpeg" in md
    assert (out / "assets" / "a.pdf" / "_page_2_Picture_1.jpeg").is_file()
    rec = json.loads((out / "records" / "a.pdf.json").read_text(encoding="utf-8"))
    assert [p["engine"] for p in rec["pages"]] == ["marker", "granite", "marker"]
    assert {"source", "sha256", "version", "engine_option", "warnings", "output"} <= set(rec)
    assert "a.pdf" in (out / "INDEX.md").read_text(encoding="utf-8")
    assert "marker:first" in (out / "ALL.md").read_text(encoding="utf-8")


def test_second_run_converts_nothing_until_the_file_or_an_option_changes(m, tmp_path):
    out, src = tmp_path / "o", pdf(tmp_path / "in")
    assert run(m, [src], out)[0].status == "done"
    assert run(m, [src], out)[0].status == "skipped"
    assert run(m, [src], out, images=False)[0].status == "done"
    assert run(m, [src], out, images=False, force=True)[0].status == "done"
    src.write_text("changed", encoding="utf-8")
    assert run(m, [src], out, images=False)[0].status == "done"
    (out / "a.pdf.md").unlink()
    assert run(m, [src], out, images=False)[0].status == "done"


def test_no_table_never_starts_granite(m, tmp_path):
    run(m, [pdf(tmp_path / "in", text="one\ftwo")], tmp_path / "o")
    assert m.worker_starts() == 0


def test_no_images_keeps_the_note_but_drops_the_link(m, tmp_path):
    out = tmp_path / "o"
    run(m, [pdf(tmp_path / "in")], out, images=False)
    md = (out / "a.pdf.md").read_text(encoding="utf-8")
    assert "![" not in md and "picture:" in md and not (out / "assets").exists()


def test_missing_granite_keeps_table_pages_with_marker_and_says_so(m, tmp_path):
    m.granite = None
    [r] = run(m, [pdf(tmp_path / "in")], tmp_path / "o")
    assert r.status == "done" and r.warnings and "granite" in r.warnings[0]
    assert "marker:second TABLE" in (tmp_path / "o" / "a.pdf.md").read_text(encoding="utf-8")


def test_short_memory_falls_back_with_the_numbers(m, tmp_path):
    m.free_mib = 3000
    [r] = run(m, [pdf(tmp_path / "in")], tmp_path / "o")
    assert r.status == "done" and "3,000" in r.warnings[0] and "14,000" in r.warnings[0]
    assert m.worker_starts() == 0


def test_forced_engines(m, tmp_path):
    src = pdf(tmp_path / "in")
    [r] = run(m, [src], tmp_path / "g", engine="granite")
    assert r.status == "done" and "granite:1" in (tmp_path / "g" / "a.pdf.md").read_text(encoding="utf-8")
    [r] = run(m, [src], tmp_path / "k", engine="marker")
    assert r.status == "done" and m.worker_starts() == 1 and "marker" in r.warnings[0]
    m.free_mib = 100
    [r] = run(m, [src], tmp_path / "x", engine="granite")
    assert r.status == "failed" and "100" in r.message
    assert not (tmp_path / "x" / "a.pdf.md").exists()


@pytest.mark.parametrize("mode", ["DIE", "SHORT"])
def test_a_dead_or_short_worker_fails_the_document_and_leaves_nothing(m, tmp_path, mode):
    out = tmp_path / "o"
    [r] = run(m, [pdf(tmp_path / "in", text=f"x TABLE\fy TABLE\fz TABLE {mode}")], out)
    assert r.status == "failed" and "granite" in r.message
    assert not (out / "a.pdf.md").exists() and not (out / "records").exists()


def test_same_name_in_two_folders_fails_the_second(m, tmp_path):
    a, b = pdf(tmp_path / "x"), pdf(tmp_path / "y", text="other")
    results = run(m, [a, b], tmp_path / "o")
    assert [r.status for r in results] == ["done", "failed"] and "같은 이름" in results[1].message


def test_same_name_below_one_folder_keeps_both_with_their_paths(m, tmp_path):
    top = tmp_path / "in"
    top.mkdir()
    for sub in ("가", "b"):
        pdf(top / sub)
    out = tmp_path / "o"
    results = run(m, [top], out, merged=True)
    assert sorted((r.name, r.status) for r in results) == [("b/a.pdf", "done"), ("가/a.pdf", "done")]
    assert (out / "assets" / "가" / "a.pdf" / "_page_2_Picture_1.jpeg").is_file()
    md = out / "가" / "a.pdf.md"
    link = md.read_text(encoding="utf-8").split("](")[1].split(")")[0]
    from urllib.parse import unquote
    assert (md.parent / unquote(link)).is_file()
    assert "](../assets" not in (out / "ALL.md").read_text(encoding="utf-8")
    assert all(r.status == "skipped" for r in run(m, [top], out))
    assert "b/a.pdf.md" in (out / "INDEX.md").read_text(encoding="utf-8")


def test_hwp_and_office(m, tmp_path):
    hwp = pdf(tmp_path / "in", "b.hwp", text="본문")
    docx = tmp_path / "in" / "c.docx"
    import zipfile
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>hi</w:t></w:r></w:p></w:body></w:document>')
    out = tmp_path / "o"
    results = run(m, [hwp, docx], out)
    assert [r.status for r in results] == ["done", "done"], results[1].message
    assert (out / "b.hwp.md").read_text(encoding="utf-8").endswith("hwp:본문\n")
    assert "granite:2" in (out / "c.docx.md").read_text(encoding="utf-8")


def test_missing_engine_is_a_failed_document_not_a_silent_one(m, tmp_path):
    m.has_hwp = False
    [r] = run(m, [pdf(tmp_path / "in", "b.hwp")], tmp_path / "o")
    assert r.status == "failed" and "hwp-tool" in r.message


def test_folders_are_scanned_and_the_output_folder_is_skipped(m, tmp_path):
    pdf(tmp_path / "in", "a.pdf", "x")
    (tmp_path / "in" / "notes.txt").write_text("no")
    out = tmp_path / "in" / "AI_Context"
    run(m, [tmp_path / "in"], out)
    results = run(m, [tmp_path / "in"], out)
    assert [(r.name, r.status) for r in results] == [("a.pdf", "skipped")]


def test_cli_exit_codes(m, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DOC_TO_CONTEXT_HOME", str(tmp_path / "home"))
    src = pdf(tmp_path / "in", "a.pdf", "x")
    txt = tmp_path / "in" / "n.txt"
    txt.write_text("no")
    out = str(tmp_path / "o")
    assert doc_to_context.main(["convert", str(tmp_path / "gone.pdf"), "-o", out]) == 2
    assert doc_to_context.main(["convert", str(src), str(txt), "-o", out]) == 2
    assert not Path(out).exists()
    assert doc_to_context.main(["convert", str(src), "-o", out]) == 0
    assert doc_to_context.main(["status", "-o", out]) == 0
    m.has_marker = False
    assert doc_to_context.main(["convert", str(src), "-o", out, "--force"]) == 1
    with pytest.raises(SystemExit) as e:
        doc_to_context.main(["convert", "--engine", "nope", str(src)])
    assert e.value.code == 2


def test_hwp_paragraphs_stay_apart_and_tables_keep_their_lines():
    src = ['제목', '첫 줄', '', '<table>', '<tr><td>가</td></tr>', '</table>', '끝', '| a | b |', '|---|---|', '']
    want = ['제목', '', '첫 줄', '', '<table>', '<tr><td>가</td></tr>', '</table>', '', '끝', '', '| a | b |', '|---|---|']
    assert pipeline.spread_paragraphs("\n".join(src)) == "\n".join(want)
