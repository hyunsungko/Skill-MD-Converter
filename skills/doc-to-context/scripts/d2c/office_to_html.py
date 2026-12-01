"""docx / pptx / xlsx -> one HTML page that a browser can print to PDF.

Standard library only: the three formats are zip files of XML. Merged cells are kept (colspan, rowspan).
Not read: headers, footers, footnotes, text boxes in docx; charts and SmartArt in pptx. Charts are marked in the page.
"""

from __future__ import annotations

import base64
import datetime
import html
import posixpath
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

CSS = """
@page { size: A4; margin: 1.5cm; }
body { font-family: "Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans KR", sans-serif; font-size: 11pt; line-height: 1.5; }
h1, h2, h3, h4, h5, h6 { font-weight: 700; }
img { max-width: 100%; height: auto; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; }
td, th { border: 0.75pt solid #333; padding: 4pt 6pt; vertical-align: top; word-break: break-word; }
.sheet td { font-size: 8.5pt; padding: 2pt 3pt; }
section { page-break-after: always; }
section:last-child { page-break-after: auto; }
.note { color: #555; font-style: italic; }
"""

NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
NS_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
NS_V = "{urn:schemas-microsoft-com:vml}"

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".bmp": "image/bmp"}


class OfficeFormatError(Exception):
    pass


def wrap(body: str) -> str:
    return (
        '<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
        f"<style>{CSS}</style></head><body>\n{body}\n</body></html>"
    )


def _e(text: str) -> str:
    return html.escape(text, quote=False)


class _Package:
    def __init__(self, path: Path):
        try:
            self.zip = zipfile.ZipFile(path)
        except zipfile.BadZipFile:
            raise OfficeFormatError(f"{path.name}: zip 형식이 아닙니다(손상되었거나 암호가 걸린 파일일 수 있습니다)") from None

    def xml(self, name: str) -> ET.Element:
        try:
            return ET.fromstring(self.zip.read(name))
        except KeyError:
            raise OfficeFormatError(f"파일 안에 {name} 이(가) 없습니다") from None

    def has(self, name: str) -> bool:
        return name in self.zip.namelist()

    def rels(self, part: str) -> dict[str, tuple[str, str]]:
        """relationship id -> (resolved part name, type suffix)"""
        folder, base = posixpath.split(part)
        name = posixpath.join(folder, "_rels", base + ".rels")
        if not self.has(name):
            return {}
        out = {}
        for rel in self.xml(name):
            target = rel.get("Target", "")
            if rel.get("TargetMode") == "External":
                continue
            resolved = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
            out[rel.get("Id", "")] = (resolved, rel.get("Type", "").rsplit("/", 1)[-1])
        return out

    def image(self, part: str) -> str:
        ext = posixpath.splitext(part)[1].lower()
        mime = IMAGE_TYPES.get(ext)
        if mime is None or not self.has(part):
            return f'<p class="note">[그림 {_e(posixpath.basename(part))}: 형식을 넣지 못함]</p>'
        data = base64.b64encode(self.zip.read(part)).decode("ascii")
        return f'<img src="data:{mime};base64,{data}">'


def _on(el: ET.Element | None) -> bool:
    return el is not None and el.get(f"{NS_W}val", "true").lower() not in ("0", "false", "off", "none")


# ---------------------------------------------------------------- docx

class _Docx:
    def __init__(self, pkg: _Package):
        self.pkg = pkg
        self.part = "word/document.xml"
        self.rels = pkg.rels(self.part)
        self.heading_of: dict[str, int] = {}
        self.num_fmt: dict[tuple[str, str], str] = {}
        self.counters: dict[tuple[str, str], int] = {}
        self._styles()
        self._numbering()

    def _styles(self) -> None:
        if not self.pkg.has("word/styles.xml"):
            return
        for st in self.pkg.xml("word/styles.xml").iter(f"{NS_W}style"):
            sid = st.get(f"{NS_W}styleId", "")
            name = (st.find(f"{NS_W}name").get(f"{NS_W}val", "") if st.find(f"{NS_W}name") is not None else "").lower()
            m = re.fullmatch(r"(?:heading|제목)\s*(\d)", name)
            if m:
                self.heading_of[sid] = int(m.group(1))
            elif name == "title":
                self.heading_of[sid] = 1
            else:
                lvl = st.find(f"{NS_W}pPr/{NS_W}outlineLvl")
                if lvl is not None and lvl.get(f"{NS_W}val", "").isdigit() and int(lvl.get(f"{NS_W}val")) < 6:
                    self.heading_of[sid] = int(lvl.get(f"{NS_W}val")) + 1

    def _numbering(self) -> None:
        if not self.pkg.has("word/numbering.xml"):
            return
        root = self.pkg.xml("word/numbering.xml")
        abstract: dict[str, dict[str, str]] = {}
        for a in root.iter(f"{NS_W}abstractNum"):
            levels = {}
            for lvl in a.iter(f"{NS_W}lvl"):
                fmt = lvl.find(f"{NS_W}numFmt")
                levels[lvl.get(f"{NS_W}ilvl", "0")] = fmt.get(f"{NS_W}val", "decimal") if fmt is not None else "decimal"
            abstract[a.get(f"{NS_W}abstractNumId", "")] = levels
        for n in root.iter(f"{NS_W}num"):
            ref = n.find(f"{NS_W}abstractNumId")
            levels = abstract.get(ref.get(f"{NS_W}val", ""), {}) if ref is not None else {}
            for ilvl, fmt in levels.items():
                self.num_fmt[(n.get(f"{NS_W}numId", ""), ilvl)] = fmt

    def run_html(self, run: ET.Element) -> str:
        out = []
        for child in run:
            tag = child.tag
            if tag == f"{NS_W}t":
                out.append(_e(child.text or ""))
            elif tag == f"{NS_W}tab":
                out.append("&emsp;")
            elif tag in (f"{NS_W}br", f"{NS_W}cr"):
                out.append("<br>")
            elif tag == f"{NS_W}drawing":
                for blip in child.iter(f"{NS_A}blip"):
                    rid = blip.get(f"{NS_R}embed")
                    if rid in self.rels:
                        out.append(self.pkg.image(self.rels[rid][0]))
            elif tag == f"{NS_W}pict":
                for im in child.iter(f"{NS_V}imagedata"):
                    rid = im.get(f"{NS_R}id")
                    if rid in self.rels:
                        out.append(self.pkg.image(self.rels[rid][0]))
        text = "".join(out)
        pr = run.find(f"{NS_W}rPr")
        if pr is not None and text.strip():
            if _on(pr.find(f"{NS_W}b")):
                text = f"<b>{text}</b>"
            if _on(pr.find(f"{NS_W}i")):
                text = f"<i>{text}</i>"
        return text

    def inline_html(self, parent: ET.Element) -> str:
        out = []
        for child in parent:
            if child.tag == f"{NS_W}r":
                out.append(self.run_html(child))
            elif child.tag in (f"{NS_W}hyperlink", f"{NS_W}ins", f"{NS_W}smartTag", f"{NS_W}fldSimple", f"{NS_W}sdt"):
                out.append(self.inline_html(child.find(f"{NS_W}sdtContent") if child.tag == f"{NS_W}sdt" and child.find(f"{NS_W}sdtContent") is not None else child))
        return "".join(out)

    def paragraph(self, p: ET.Element) -> str:
        inner = self.inline_html(p)
        ppr = p.find(f"{NS_W}pPr")
        style = ppr.find(f"{NS_W}pStyle").get(f"{NS_W}val", "") if ppr is not None and ppr.find(f"{NS_W}pStyle") is not None else ""
        level = self.heading_of.get(style)
        if not re.sub(r"<[^>]+>|&emsp;", "", inner).strip() and "<img" not in inner:
            return ""
        if level:
            return f"<h{level}>{inner}</h{level}>"
        marker = ""
        num = ppr.find(f"{NS_W}numPr") if ppr is not None else None
        if num is not None:
            ilvl_el, id_el = num.find(f"{NS_W}ilvl"), num.find(f"{NS_W}numId")
            ilvl = ilvl_el.get(f"{NS_W}val", "0") if ilvl_el is not None else "0"
            num_id = id_el.get(f"{NS_W}val", "0") if id_el is not None else "0"
            if num_id != "0":
                fmt = self.num_fmt.get((num_id, ilvl), "decimal")
                if fmt == "bullet" or fmt == "none":
                    marker = "• "
                else:
                    key = (num_id, ilvl)
                    self.counters[key] = self.counters.get(key, 0) + 1
                    for deeper in [k for k in self.counters if k[0] == num_id and k[1] > ilvl]:
                        del self.counters[deeper]
                    marker = f"{self.counters[key]}. "
                depth = int(ilvl) if ilvl.isdigit() else 0
                return f'<p style="margin-left:{depth * 1.5}em">{marker}{inner}</p>'
        return f"<p>{inner}</p>"

    def table(self, tbl: ET.Element) -> str:
        grid: list[list[dict]] = []
        for tr in tbl.findall(f"{NS_W}tr"):
            row, col = [], 0
            for tc in tr.findall(f"{NS_W}tc"):
                pr = tc.find(f"{NS_W}tcPr")
                span_el = pr.find(f"{NS_W}gridSpan") if pr is not None else None
                span = int(span_el.get(f"{NS_W}val", "1")) if span_el is not None else 1
                vm = pr.find(f"{NS_W}vMerge") if pr is not None else None
                vmerge = None if vm is None else vm.get(f"{NS_W}val", "continue")
                row.append({"col": col, "span": span, "vmerge": vmerge, "html": self.block_html(tc), "rows": 1})
                col += span
            grid.append(row)
        for r, row in enumerate(grid):
            for cell in row:
                if cell["vmerge"] == "continue":
                    for up in range(r - 1, -1, -1):
                        origin = next((c for c in grid[up] if c["col"] == cell["col"]), None)
                        if origin is not None and origin["vmerge"] != "continue":
                            origin["rows"] += 1
                            break
                        if origin is None:
                            break
        out = ["<table>"]
        for row in grid:
            out.append("<tr>")
            for c in row:
                if c["vmerge"] == "continue":
                    continue
                attrs = (f' colspan="{c["span"]}"' if c["span"] > 1 else "") + (f' rowspan="{c["rows"]}"' if c["rows"] > 1 else "")
                out.append(f"<td{attrs}>{c['html']}</td>")
            out.append("</tr>")
        out.append("</table>")
        return "".join(out)

    def block_html(self, parent: ET.Element) -> str:
        out = []
        for child in parent:
            if child.tag == f"{NS_W}p":
                out.append(self.paragraph(child))
            elif child.tag == f"{NS_W}tbl":
                out.append(self.table(child))
            elif child.tag == f"{NS_W}sdt":
                content = child.find(f"{NS_W}sdtContent")
                if content is not None:
                    out.append(self.block_html(content))
        return "".join(out)


def docx_to_html(path: Path) -> str:
    pkg = _Package(path)
    doc = _Docx(pkg)
    body = pkg.xml(doc.part).find(f"{NS_W}body")
    if body is None:
        raise OfficeFormatError("본문(w:body)이 없습니다")
    return wrap(doc.block_html(body))


# ---------------------------------------------------------------- xlsx

_BUILTIN_DATE_IDS = set(range(14, 23)) | {45, 46, 47}
_PERCENT_IDS = {9, 10}


def _col_index(ref: str) -> tuple[int, int]:
    m = re.fullmatch(r"([A-Z]+)(\d+)", ref)
    if not m:
        raise OfficeFormatError(f"셀 주소를 읽지 못했습니다: {ref}")
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    return int(m.group(2)), col


def _is_date_format(code: str) -> bool:
    code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", code)
    return bool(re.search(r"[ymdhs]", code, re.I))


def _plain(number: float) -> str:
    if number == int(number) and abs(number) < 1e15:
        return str(int(number))
    return repr(number)


def _cell_text(kind: str, raw: str, fmt_kind: str, shared: list[str]) -> str:
    if kind == "s":
        return shared[int(raw)] if raw.isdigit() and int(raw) < len(shared) else ""
    if kind == "b":
        return "TRUE" if raw == "1" else "FALSE"
    if kind in ("str", "inlineStr", "e", "d"):
        return raw
    try:
        number = float(raw)
    except ValueError:
        return raw
    if fmt_kind == "date":
        try:
            when = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=number)
        except OverflowError:
            return _plain(number)
        return when.strftime("%Y-%m-%d") if number == int(number) else when.strftime("%Y-%m-%d %H:%M:%S")
    if fmt_kind == "percent":
        return f"{number * 100:g}%"
    return _plain(number)


def xlsx_to_html(path: Path) -> str:
    pkg = _Package(path)
    wb_part = "xl/workbook.xml"
    rels = pkg.rels(wb_part)
    shared: list[str] = []
    if pkg.has("xl/sharedStrings.xml"):
        for si in pkg.xml("xl/sharedStrings.xml").findall(f"{NS_S}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{NS_S}t")))
    kinds: list[str] = []
    if pkg.has("xl/styles.xml"):
        styles = pkg.xml("xl/styles.xml")
        custom = {n.get("numFmtId"): n.get("formatCode", "") for n in styles.iter(f"{NS_S}numFmt")}
        xfs = styles.find(f"{NS_S}cellXfs")
        for xf in (xfs if xfs is not None else []):
            fid = xf.get("numFmtId", "0")
            if fid in custom:
                kinds.append("date" if _is_date_format(custom[fid]) else "percent" if custom[fid].rstrip().endswith("%") else "")
            elif fid.isdigit():
                kinds.append("date" if int(fid) in _BUILTIN_DATE_IDS else "percent" if int(fid) in _PERCENT_IDS else "")
            else:
                kinds.append("")
    parts = []
    for sheet in pkg.xml(wb_part).iter(f"{NS_S}sheet"):
        title = sheet.get("name", "")
        hidden = sheet.get("state") in ("hidden", "veryHidden")
        target = rels.get(sheet.get(f"{NS_R}id", ""))
        if target is None or not pkg.has(target[0]):
            raise OfficeFormatError(f"시트 '{title}'의 내용을 찾지 못했습니다")
        root = pkg.xml(target[0])
        cells: dict[tuple[int, int], str] = {}
        for c in root.iter(f"{NS_S}c"):
            r, col = _col_index(c.get("r", ""))
            kind = c.get("t", "n")
            if kind == "inlineStr":
                raw = "".join(t.text or "" for t in c.iter(f"{NS_S}t"))
            else:
                v = c.find(f"{NS_S}v")
                raw = v.text or "" if v is not None else ""
            sid = int(c.get("s", "0"))
            text = _cell_text(kind, raw, kinds[sid] if sid < len(kinds) else "", shared) if raw != "" else ""
            if text != "":
                cells[(r, col)] = text
        spans: dict[tuple[int, int], tuple[int, int] | None] = {}
        for mc in root.iter(f"{NS_S}mergeCell"):
            a, b = mc.get("ref", "A1:A1").split(":")
            (r1, c1), (r2, c2) = _col_index(a), _col_index(b)
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    spans[(r, c)] = None
            spans[(r1, c1)] = (r2 - r1 + 1, c2 - c1 + 1)
        extent = list(cells) + [k for k, v in spans.items() if v is not None]
        heading = f"<h2>{_e(title)}{' (숨김 시트)' if hidden else ''}</h2>"
        if not extent:
            parts.append(f'{heading}<p class="note">[빈 시트]</p>')
            continue
        last_row = max(r for r, _ in extent) if not spans else max(max(r for r, _ in extent), max(r + v[0] - 1 for (r, _), v in spans.items() if v))
        last_col = max(c for _, c in extent) if not spans else max(max(c for _, c in extent), max(c + v[1] - 1 for (_, c), v in spans.items() if v))
        rows = ['<table class="sheet">']
        for r in range(1, last_row + 1):
            row = []
            for c in range(1, last_col + 1):
                if (r, c) in spans and spans[(r, c)] is None:
                    continue
                span = spans.get((r, c))
                attrs = ""
                if span:
                    attrs = (f' rowspan="{span[0]}"' if span[0] > 1 else "") + (f' colspan="{span[1]}"' if span[1] > 1 else "")
                row.append(f"<td{attrs}>{_e(cells.get((r, c), ''))}</td>")
            if row:
                rows.append("<tr>" + "".join(row) + "</tr>")
        rows.append("</table>")
        parts.append(heading + "".join(rows))
    return wrap("\n".join(parts))


# ---------------------------------------------------------------- pptx

class _Pptx:
    def __init__(self, pkg: _Package, slide_part: str):
        self.pkg = pkg
        self.rels = pkg.rels(slide_part)

    def paragraphs(self, body: ET.Element) -> list[str]:
        out = []
        for p in body.findall(f"{NS_A}p"):
            pieces = []
            for node in p:
                if node.tag in (f"{NS_A}r", f"{NS_A}fld"):
                    t = node.find(f"{NS_A}t")
                    pieces.append(_e(t.text or "") if t is not None else "")
                elif node.tag == f"{NS_A}br":
                    pieces.append("<br>")
            text = "".join(pieces)
            if not text.replace("<br>", "").strip():
                continue
            ppr = p.find(f"{NS_A}pPr")
            bullet = ppr is not None and (ppr.find(f"{NS_A}buChar") is not None or ppr.find(f"{NS_A}buAutoNum") is not None)
            depth = int(ppr.get("lvl", "0")) if ppr is not None and ppr.get("lvl", "0").isdigit() else 0
            out.append((f'<span style="margin-left:{depth * 1.5}em"></span>' if depth else "") + ("• " if bullet else "") + text)
        return out

    def table(self, tbl: ET.Element) -> str:
        out = ["<table>"]
        for tr in tbl.findall(f"{NS_A}tr"):
            out.append("<tr>")
            for tc in tr.findall(f"{NS_A}tc"):
                if tc.get("hMerge") == "1" or tc.get("vMerge") == "1":
                    continue
                attrs = ""
                if int(tc.get("gridSpan", "1")) > 1:
                    attrs += f' colspan="{tc.get("gridSpan")}"'
                if int(tc.get("rowSpan", "1")) > 1:
                    attrs += f' rowspan="{tc.get("rowSpan")}"'
                body = tc.find(f"{NS_A}txBody")
                cell = "<br>".join(self.paragraphs(body)) if body is not None else ""
                out.append(f"<td{attrs}>{cell}</td>")
            out.append("</tr>")
        out.append("</table>")
        return "".join(out)

    def shape(self, el: ET.Element) -> str:
        tag = el.tag
        if tag == f"{NS_P}grpSp":
            return "".join(self.shape(c) for c in el if c.tag in (f"{NS_P}sp", f"{NS_P}pic", f"{NS_P}grpSp", f"{NS_P}graphicFrame"))
        if tag == f"{NS_P}pic":
            blip = el.find(f".//{NS_A}blip")
            rid = blip.get(f"{NS_R}embed") if blip is not None else None
            return self.pkg.image(self.rels[rid][0]) if rid in self.rels else ""
        if tag == f"{NS_P}graphicFrame":
            tbl = el.find(f".//{NS_A}tbl")
            if tbl is not None:
                return self.table(tbl)
            data = el.find(f".//{NS_A}graphicData")
            kind = (data.get("uri", "") if data is not None else "").rsplit("/", 1)[-1]
            return f'<p class="note">[{_e(kind or "개체")}: 읽지 않음]</p>'
        if tag == f"{NS_P}sp":
            body = el.find(f"{NS_P}txBody")
            if body is None:
                return ""
            lines = self.paragraphs(body)
            if not lines:
                return ""
            ph = el.find(f"{NS_P}nvSpPr/{NS_P}nvPr/{NS_P}ph")
            kind = ph.get("type", "") if ph is not None else ""
            if kind in ("title", "ctrTitle"):
                return f"<h3>{'<br>'.join(lines)}</h3>"
            if kind == "subTitle":
                return f"<h4>{'<br>'.join(lines)}</h4>"
            return "".join(f"<p>{line}</p>" for line in lines)
        return ""

    def position(self, el: ET.Element) -> tuple[int, int] | None:
        off = el.find(f".//{NS_A}off")
        if off is None:
            return None
        try:
            return int(off.get("y", "0")), int(off.get("x", "0"))
        except ValueError:
            return None


def pptx_to_html(path: Path) -> str:
    pkg = _Package(path)
    pres = pkg.xml("ppt/presentation.xml")
    rels = pkg.rels("ppt/presentation.xml")
    slides = []
    for sid in pres.iter(f"{NS_P}sldId"):
        target = rels.get(sid.get(f"{NS_R}id", ""))
        if target and pkg.has(target[0]):
            slides.append(target[0])
    parts = []
    for number, part in enumerate(slides, 1):
        reader = _Pptx(pkg, part)
        tree = pkg.xml(part).find(f"{NS_P}cSld/{NS_P}spTree")
        shapes = [c for c in (tree if tree is not None else []) if c.tag in (f"{NS_P}sp", f"{NS_P}pic", f"{NS_P}grpSp", f"{NS_P}graphicFrame")]
        positions = [reader.position(s) for s in shapes]
        if shapes and all(p is not None for p in positions):
            shapes = [s for _, s in sorted(zip(positions, shapes), key=lambda t: t[0])]
        body = "".join(reader.shape(s) for s in shapes)
        for _, (target, kind) in reader.rels.items():
            if kind == "notesSlide" and pkg.has(target):
                notes = []
                for sp in pkg.xml(target).iter(f"{NS_P}sp"):
                    ph = sp.find(f"{NS_P}nvSpPr/{NS_P}nvPr/{NS_P}ph")
                    tx = sp.find(f"{NS_P}txBody")
                    if ph is not None and ph.get("type") == "body" and tx is not None:
                        notes += reader.paragraphs(tx)
                if notes:
                    body += "<h4>발표자 노트</h4>" + "".join(f"<p>{n}</p>" for n in notes)
        parts.append(f"<section><h2>슬라이드 {number}</h2>{body}</section>")
    return wrap("\n".join(parts))


HANDLERS = {".docx": docx_to_html, ".xlsx": xlsx_to_html, ".pptx": pptx_to_html}


def convert(src: Path) -> str:
    handler = HANDLERS.get(src.suffix.lower())
    if handler is None:
        raise OfficeFormatError(f"지원하지 않는 Office 확장자: {src.suffix}")
    return handler(src)


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: office_to_html.py <input> <output.html>", file=sys.stderr)
        return 2
    dest = Path(sys.argv[2])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(convert(Path(sys.argv[1])), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
