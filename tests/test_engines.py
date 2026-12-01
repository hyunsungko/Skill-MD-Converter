import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import fakes_a  # noqa: E402

from d2c import engines, office_to_html  # noqa: E402


@pytest.fixture
def m(monkeypatch, tmp_path):
    return fakes_a.install(monkeypatch, tmp_path)


def test_marker_pages_and_tables(m, tmp_path):
    src = tmp_path / "s.pdf"
    src.write_text("a\fb TABLE", encoding="utf-8")
    r = engines.run_marker(m.cfg, src, tmp_path / "w")
    assert [p.markdown for p in r.pages] == ["marker:a", "marker:b TABLE"] and r.tables == [2]


def test_missing_marker_is_unavailable(m, tmp_path):
    m.has_marker = False
    with pytest.raises(engines.EngineUnavailable):
        engines.run_marker(m.cfg, tmp_path / "s.pdf", tmp_path / "w")


def test_hung_worker_is_stopped_with_its_child(m, tmp_path):
    src = tmp_path / "s.pdf"
    src.write_text("HANG", encoding="utf-8")
    with pytest.raises(engines.EngineError, match="소식이 없어"):
        engines.run_granite(m.cfg, src, None, idle_timeout=3)
    pid = int((tmp_path / "child.pid").read_text())
    import time
    time.sleep(1)
    assert not fakes_a.alive(pid)


def test_granite_pages_come_back_by_number(m, tmp_path):
    src = tmp_path / "s.pdf"
    src.write_text("a\fb\fc", encoding="utf-8")
    assert engines.run_granite(m.cfg, src, [1, 3]) == {1: "granite:1", 3: "granite:3"}


def test_gpu_unreadable_is_unavailable(m, tmp_path):
    m.has_gpu = False
    with pytest.raises(engines.EngineUnavailable, match="nvidia-smi"):
        engines.run_granite(m.cfg, tmp_path / "s.pdf", None)


def test_hwp_tool(m, tmp_path):
    src = tmp_path / "s.hwp"
    src.write_text("글", encoding="utf-8")
    assert engines.run_hwp_tool(m.cfg, src, tmp_path / "o" / "x.md") == "hwp:글"


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def make(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return path


def test_docx_keeps_merged_cells_headings_and_order(tmp_path):
    body = (
        f'<w:document xmlns:w="{W}"><w:body>'
        '<w:p><w:pPr><w:pStyle w:val="H1"/></w:pPr><w:r><w:t>제목</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>넓음</w:t></w:r></w:p></w:tc></w:tr>'
        '<w:tr><w:tc><w:tcPr><w:vMerge w:val="restart"/></w:tcPr><w:p><w:r><w:t>세로</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>x</w:t></w:r></w:p></w:tc></w:tr>'
        '<w:tr><w:tc><w:tcPr><w:vMerge/></w:tcPr><w:p/></w:tc><w:tc><w:p><w:r><w:t>y</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        '<w:p><w:r><w:t>끝</w:t></w:r></w:p></w:body></w:document>'
    )
    styles = f'<w:styles xmlns:w="{W}"><w:style w:styleId="H1"><w:name w:val="heading 1"/></w:style></w:styles>'
    html = office_to_html.convert(make(tmp_path / "a.docx", {"word/document.xml": body, "word/styles.xml": styles}))
    assert "<h1>제목</h1>" in html and 'colspan="2"' in html and 'rowspan="2"' in html
    assert html.index("제목") < html.index("넓음") < html.index("끝")


def test_xlsx_merges_shared_strings_and_dates(tmp_path):
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    files = {
        "xl/workbook.xml": f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="시트" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="x/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst xmlns="{ns}"><si><t>합계</t></si></sst>',
        "xl/styles.xml": f'<styleSheet xmlns="{ns}"><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": (
            f'<worksheet xmlns="{ns}"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" s="1"><v>45000</v></c></row>'
            '<row r="2"><c r="A2"><v>3.0</v></c></row></sheetData><mergeCells><mergeCell ref="A1:B1"/></mergeCells></worksheet>'
        ),
    }
    html = office_to_html.convert(make(tmp_path / "a.xlsx", files))
    assert 'colspan="2">합계' in html and "2023-03-15" in html and ">3<" in html


def test_pptx_slide_order_title_and_table_span(tmp_path):
    p, a, r = (f"http://schemas.openxmlformats.org/{x}/2006/main" for x in ("presentationml", "drawingml", "officeDocument/2006/relationships"))
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    files = {
        "ppt/presentation.xml": f'<p:presentation xmlns:p="{p}" xmlns:r="{r}"><p:sldIdLst><p:sldId r:id="rId1"/></p:sldIdLst></p:presentation>',
        "ppt/_rels/presentation.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="x/slide" Target="slides/slide1.xml"/></Relationships>',
        "ppt/slides/slide1.xml": (
            f'<p:sld xmlns:p="{p}" xmlns:a="{a}"><p:cSld><p:spTree>'
            '<p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="900"/></a:xfrm></p:spPr><p:txBody><a:p><a:r><a:t>아래</a:t></a:r></a:p></p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="10"/></a:xfrm></p:spPr><p:txBody><a:p><a:r><a:t>위</a:t></a:r></a:p></p:txBody></p:sp>'
            '<p:graphicFrame><p:xfrm><a:off x="0" y="500"/></p:xfrm><a:graphic><a:graphicData><a:tbl><a:tr><a:tc gridSpan="2"><a:txBody><a:p><a:r><a:t>병합</a:t></a:r></a:p></a:txBody></a:tc><a:tc hMerge="1"><a:txBody><a:p/></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
            '</p:spTree></p:cSld></p:sld>'
        ),
    }
    html = office_to_html.convert(make(tmp_path / "a.pptx", files))
    assert "<h3>위</h3>" in html and 'colspan="2"' in html
    assert html.index("위") < html.index("병합") < html.index("아래")


def test_broken_office_file_is_a_clear_error(tmp_path):
    bad = tmp_path / "a.docx"
    bad.write_text("not a zip")
    with pytest.raises(office_to_html.OfficeFormatError):
        office_to_html.convert(bad)
