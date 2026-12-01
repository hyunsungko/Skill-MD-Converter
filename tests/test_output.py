import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import output  # noqa: E402
from d2c.pages import Document, Page  # noqa: E402


def write(out, name="한글 보고서.pdf", doc=None, **kw):
    src = out.parent / name
    src.write_text("x", encoding="utf-8")
    doc = doc or Document([Page("marker", "하나"), Page("granite", "| a | b |")], ["주의 글"])
    output.write_document(out, name, src, output.sha256_file(src), "auto", doc, kw.get("images"), kw.get("keep", True))
    return src


def test_document_keeps_the_extension_and_marks_pages_and_warnings(tmp_path):
    out = tmp_path / "o"
    write(out)
    md = (out / "한글 보고서.pdf.md").read_text(encoding="utf-8")
    assert md.startswith("> 주의: 주의 글") and "<!-- 쪽 2 · granite -->" in md


def test_index_lists_engines_warnings_and_an_encoded_link(tmp_path):
    out = tmp_path / "o"
    write(out)
    output.write_index(out)
    index = (out / "INDEX.md").read_text(encoding="utf-8")
    assert "marker 1, granite 1" in index and "주의 글" in index and "(%ED%95%9C" in index


def test_is_current_follows_hash_option_and_output(tmp_path):
    out = tmp_path / "o"
    src = write(out)
    sha = output.sha256_file(src)
    assert output.is_current(out, src.name, sha, "auto")
    assert not output.is_current(out, src.name, sha, "marker")
    assert not output.is_current(out, src.name, "other", "auto")
    (out / f"{src.name}.md").unlink()
    assert not output.is_current(out, src.name, sha, "auto")


def test_record_has_the_documented_fields(tmp_path):
    out = tmp_path / "o"
    src = write(out)
    rec = json.loads((out / "records" / f"{src.name}.json").read_text(encoding="utf-8"))
    assert rec["pages"] == [{"number": 1, "engine": "marker"}, {"number": 2, "engine": "granite"}]
    assert rec["output"] == f"{src.name}.md" and rec["warnings"] == ["주의 글"]


def test_images_are_copied_with_encoded_links_and_dropped_on_request(tmp_path):
    folder = tmp_path / "img"
    folder.mkdir()
    (folder / "p.jpeg").write_bytes(b"x")
    doc = Document([Page("marker", "![](p.jpeg)\n\nnote")])
    out = tmp_path / "o"
    write(out, doc=doc, images=folder)
    assert "![](assets/%ED%95%9C" in (out / "한글 보고서.pdf.md").read_text(encoding="utf-8")
    assert (out / "assets" / "한글 보고서.pdf" / "p.jpeg").is_file()
    write(out, doc=doc, images=folder, keep=False)
    assert "![" not in (out / "한글 보고서.pdf.md").read_text(encoding="utf-8")
    assert not (out / "assets" / "한글 보고서.pdf").exists()
