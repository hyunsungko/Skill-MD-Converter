"""Regenerates every sample file and gold.json from one content spec.

Gold is written from the spec below, never from an engine's output.

    python make_samples.py [OUT_DIR] [--only NAME ...] [--no-hwp]

OUT_DIR defaults to a temp folder and is never inside the repo (the repo holds no sample binaries).
gold.json (text) is written next to this script.

Needs: fpdf2, pillow, python-docx, python-pptx, openpyxl. HWP/HWPX also need hwp-tool
(env HWP_TOOL = path to hwp_tool.py, or DOC_TO_CONTEXT_HOME/engines/hwp-tool) and, for .hwp, pywin32 on Windows.
The PDF font is Nanum Gothic (SIL OFL). It is found in the system font folders, in
D2C_TEST_FONT, or downloaded once to a cache folder. It is subset into the PDFs and never stored in the repo.
"""

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Regular.ttf"
FONT_NAMES = ("NanumGothic.ttf", "NanumGothic-Regular.ttf")

TEXT_PAGES = [
    [
        ("h", "분기 운영 점검 안내"),
        ("p", "이 문서는 2026년 3분기 운영 점검 절차를 설명하는 시험용 글입니다. 점검은 총 12개 항목으로 나뉘며 항목마다 담당 부서가 정해져 있습니다."),
        ("p", "첫째, 서버 로그는 매주 월요일 09:30에 확인합니다. 둘째, 백업 파일 3,480개 중 무작위 5%를 골라 복원 시험을 합니다."),
        ("p", "Total capacity is 2.5 TB and the alert threshold is 85%. 초과 시 담당자에게 알림을 보냅니다."),
    ],
    [
        ("h", "점검 일정과 비용"),
        ("p", "점검 일정은 10월 14일부터 10월 28일까지이며 예상 비용은 1,250,000원입니다."),
        ("b", "준비물 확인서 2부"),
        ("b", "접속 계정 7개 (임시 계정 포함)"),
        ("b", "Version 3.2.1 설치 파일"),
        ("p", "문의는 운영팀 내선 4410으로 하시기 바랍니다. 마감은 11월 3일 17:00입니다."),
    ],
]

TABLE_P1 = [
    ("h", "지역별 매출 보고"),
    ("p", "다음 쪽의 표는 2026년 1분기부터 3분기까지의 지역별 매출을 정리한 것입니다. 단위는 백만원이며 합계는 모든 지역의 합입니다."),
    ("p", "Revenue grew 12.4% compared with the previous year."),
]
# one row = cells that must appear together in that output row; a merged cell sits in the row where it starts
MERGED_TABLE = [
    ["권역", "지역", "분기별 매출 (단위 백만원)", "합계"],
    ["1분기", "2분기", "3분기"],
    ["수도권", "서울", "1,250", "1,380", "1,420", "4,050"],
    ["영남", "부산", "640", "710", "695", "2,045"],
    ["대구", "420", "455", "480", "1,355"],
    ["합계", "2,310", "2,545", "2,595", "7,450"],
]

SCAN_LINES = [
    "고객 문의 접수 현황",
    "2026년 9월 한 달 동안 접수된 문의는 모두 842건입니다.",
    "그중 전화 문의가 516건, 온라인 문의가 326건이었습니다.",
    "평균 응답 시간은 4.8분이며 목표치인 5분 이내를 지켰습니다.",
    "Customer satisfaction score: 91.5 points.",
    "재문의 비율은 7.3%로 지난달보다 0.6%p 낮아졌습니다.",
    "다음 점검일은 10월 5일 14:00 입니다.",
]

SLIDES = [
    ("제품 출시 계획", ["2026년 4분기 출시 일정", "발표자: 시험 팀"]),
    ("핵심 목표", ["월간 활성 사용자 30,000명 달성", "응답 속도 200ms 이하 유지", "Customer retention 85% 이상"]),
    ("일정 요약", ["10월 베타 시험 2주", "11월 정식 출시 준비", "12월 사용자 교육 3회"]),
]

DOCX = {
    "title": "시설 이용 안내문",
    "paras": [
        "이 안내문은 2026년 시설 이용 규칙을 정리한 시험용 문서입니다. 이용 시간은 평일 08:30부터 18:00까지입니다.",
        "Reservations must be made 3 days in advance. 단체 예약은 최대 40명까지 가능합니다.",
    ],
    "bullets": ["신분 확인 후 입장", "음식물 반입 금지", "주차는 최대 4시간"],
    "table": [
        ["구분", "이용료 (원)", "비고"],
        ["개인", "3,000", "1회권"],
        ["단체", "25,000", "10명 이상"],
        ["연간 회원", "120,000", "횟수 제한 없음"],
    ],
}

SHEETS = {
    "매출": [
        ["품목", "수량", "단가", "금액"],
        ["연필", 120, 450, 54000],
        ["공책", 80, 1200, 96000],
        ["지우개", 200, 300, 60000],
        ["합계", 400, None, 210000],
    ],
    "재고": [
        ["창고", "품목", "재고", "비율(%)"],
        ["A동", "연필", 340, 12.5],
        ["A동", "공책", 150, 5.5],
        ["B동", "지우개", 610, 22.4],
    ],
}

HWP_TITLE = "회의 결과 메모"
HWP_PARAS = ["2026년 10월 7일 열린 점검 회의의 결과를 간단히 정리합니다.", "Next review is on 10/21 at 15:00."]
HWP_BULLETS = ["예산 3,200만원 승인", "담당자 3명 지정", "중간 보고 2회"]
HWP_TABLE = [
    ["구분", "항목", "금액"],
    ["인건비", "연구원", "1,800"],
    ["", "보조원", "600"],
    ["운영비", "장비 임차", "800"],
]
# merges: column A rows 2-3 (인건비), then gold treats the merged value as living in its first row
HWP_GOLD_TABLE = [["구분", "항목", "금액"], ["인건비", "연구원", "1,800"], ["보조원", "600"], ["운영비", "장비 임차", "800"]]


def flat(rows):
    return " ".join(c for r in rows for c in r if c)


def find_font():
    env = os.environ.get("D2C_TEST_FONT")
    if env and Path(env).is_file():
        return Path(env)
    dirs = [
        os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"),
        "/usr/share/fonts", "/usr/local/share/fonts", "/Library/Fonts", "/System/Library/Fonts",
        str(Path.home() / "Library/Fonts"), str(Path.home() / ".fonts"),
    ]
    for d in dirs:
        if os.path.isdir(d):
            for root, _, files in os.walk(d):
                for n in files:
                    if n in FONT_NAMES:
                        return Path(root) / n
    cache = Path(tempfile.gettempdir()) / "d2c-samples-font" / "NanumGothic-Regular.ttf"
    if not cache.is_file():
        cache.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(FONT_URL, cache)
    return cache


def new_pdf(font):
    from fpdf import FPDF

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(False)
    pdf.add_font("K", "", str(font))
    pdf.set_margins(20, 20, 20)
    return pdf


def draw_blocks(pdf, blocks):
    pdf.add_page()
    pdf.set_y(25)
    for kind, text in blocks:
        if kind == "h":
            pdf.set_font("K", size=18)
            pdf.multi_cell(0, 10, text, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
        elif kind == "p":
            pdf.set_font("K", size=11)
            pdf.multi_cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
        else:
            pdf.set_font("K", size=11)
            pdf.set_x(26)
            pdf.multi_cell(0, 7, "\u2022 " + text, new_x="LMARGIN", new_y="NEXT")
    return pdf


def make_text_pdf(out, font):
    pdf = new_pdf(font)
    for page in TEXT_PAGES:
        draw_blocks(pdf, page)
    pdf.output(str(out))


def make_table_pdf(out, font):
    pdf = new_pdf(font)
    draw_blocks(pdf, TABLE_P1)
    pdf.add_page()
    pdf.set_font("K", size=16)
    pdf.set_xy(20, 25)
    pdf.cell(0, 10, "표 1. 지역별 분기 매출")
    x0, y0, h = 20, 42, 12
    w = [26, 26, 30, 30, 30, 28]  # 170 mm
    xs = [x0]
    for v in w:
        xs.append(xs[-1] + v)

    def box(c0, r0, c1, r1, text, align="C"):
        x, y = xs[c0], y0 + r0 * h
        pdf.set_xy(x, y)
        pdf.set_font("K", size=10.5)
        pdf.set_line_width(0.4)
        pdf.cell(xs[c1] - x, (r1 - r0) * h, text, border=1, align=align)

    box(0, 0, 1, 2, "권역")
    box(1, 0, 2, 2, "지역")
    box(2, 0, 5, 1, "분기별 매출 (단위 백만원)")
    box(5, 0, 6, 2, "합계")
    for i, t in enumerate(("1분기", "2분기", "3분기")):
        box(2 + i, 1, 3 + i, 2, t)
    box(0, 2, 1, 3, "수도권")
    box(0, 3, 1, 5, "영남")
    body = [("서울", "1,250", "1,380", "1,420", "4,050"), ("부산", "640", "710", "695", "2,045"),
            ("대구", "420", "455", "480", "1,355")]
    for r, row in enumerate(body):
        box(1, 2 + r, 2, 3 + r, row[0])
        for c, t in enumerate(row[1:]):
            box(2 + c, 2 + r, 3 + c, 3 + r, t, "R")
    box(0, 5, 2, 6, "합계")
    for c, t in enumerate(("2,310", "2,545", "2,595", "7,450")):
        box(2 + c, 5, 3 + c, 6, t, "R")
    pdf.output(str(out))


def make_scan_pdf(out, font):
    from PIL import Image, ImageChops, ImageDraw, ImageFont

    w, h = 1240, 1754  # A4 at 150 dpi
    img = Image.new("L", (w, h), 247)
    d = ImageDraw.Draw(img)
    big, body = ImageFont.truetype(str(font), 44), ImageFont.truetype(str(font), 30)
    y = 150
    for i, line in enumerate(SCAN_LINES):
        d.text((130, y), line, font=big if i == 0 else body, fill=25)
        y += 110 if i == 0 else 78
    img = img.rotate(1.3, resample=Image.BICUBIC, fillcolor=247)
    rng = random.Random(7)
    noise = Image.frombytes("L", (w, h), rng.randbytes(w * h)).point(lambda v: v // 16)
    img = ImageChops.add(img, noise, 1.0, -8)
    d = ImageDraw.Draw(img)
    for _ in range(40):
        x, yy = rng.randrange(w), rng.randrange(h)
        d.ellipse((x, yy, x + 2, yy + 2), fill=170)
    img.save(out, "PDF", resolution=150, quality=72)


def make_pptx(out):
    from pptx import Presentation

    prs = Presentation()
    for title, bullets in SLIDES:
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        tf = s.placeholders[1].text_frame
        tf.text = bullets[0]
        for b in bullets[1:]:
            tf.add_paragraph().text = b
    prs.save(out)


def make_docx(out):
    from docx import Document

    doc = Document()
    doc.add_heading(DOCX["title"], 1)
    for p in DOCX["paras"]:
        doc.add_paragraph(p)
    for b in DOCX["bullets"]:
        doc.add_paragraph(b, style="List Bullet")
    rows = DOCX["table"]
    t = doc.add_table(rows=len(rows) + 1, cols=3)
    t.style = "Table Grid"
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            t.cell(r, c).text = v
    t.cell(len(rows), 0).merge(t.cell(len(rows), 1)).text = "이용료는 매년 1월에 조정됩니다"
    t.cell(len(rows), 2).text = "2026년 기준"
    doc.save(out)


def make_xlsx(out):
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in SHEETS.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(out)


def find_hwp_tool():
    env = os.environ.get("HWP_TOOL")
    if env and Path(env).is_file():
        return Path(env)
    home = Path(os.environ.get("DOC_TO_CONTEXT_HOME") or Path.home() / ".doc-to-context")
    for p in (home / "engines" / "hwp-tool").rglob("hwp_tool.py"):
        return p
    return None


def make_hwp(out_dir):
    tool = find_hwp_tool()
    if not tool:
        sys.exit("hwp-tool not found: set HWP_TOOL=<path to hwp_tool.py> or install it with the setup command")
    ops = [{"op": "p", "text": HWP_TITLE, "size": 18, "bold": True}]
    ops += [{"op": "p", "text": t} for t in HWP_PARAS]
    ops += [{"op": "p", "text": t} for t in HWP_BULLETS]
    first = 1 + len(HWP_PARAS)
    ops.append({"op": "list", "para": [first, first + len(HWP_BULLETS) - 1], "type": "bullet"})
    ops.append({"op": "table.create", "at": "end", "data": HWP_TABLE, "header": True})
    ops.append({"op": "table.merge", "table": 1, "cells": "A2:A3"})
    with tempfile.TemporaryDirectory() as tmp:
        ops_file = Path(tmp) / "ops.json"
        ops_file.write_text(json.dumps(ops, ensure_ascii=False), encoding="utf-8")
        hwpx = out_dir / "memo.hwpx"
        run(tool, "edit", "new", "-o", str(hwpx), "--ops", str(ops_file), "--engine", "direct", "--layout", "none", "--no-check")
        run(tool, "convert", str(hwpx), "-o", str(out_dir / "memo.hwp"), "--engine", "direct")


def run(tool, *args):
    r = subprocess.run([sys.executable, str(tool), *args], stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"hwp-tool {args[0]} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")


def build_gold():
    def blocks_text(blocks):
        return "\n".join(t for _, t in blocks)

    text_pages = [blocks_text(p) for p in TEXT_PAGES]
    table_pages = [blocks_text(TABLE_P1), "표 1. 지역별 분기 매출\n" + flat(MERGED_TABLE)]
    xl_text = []
    for name, rows in SHEETS.items():
        xl_text.append(name + "\n" + "\n".join(" ".join("" if c is None else str(c) for c in r) for r in rows))
    xl_tables = [[[("" if c is None else str(c)) for c in r if c is not None] for r in rows] for rows in SHEETS.values()]
    docx_rows = DOCX["table"] + [["이용료는 매년 1월에 조정됩니다", "2026년 기준"]]
    gold = {
        "text.pdf": {"pages": text_pages, "tables": []},
        "table.pdf": {"pages": table_pages, "tables": [{"page": 2, "rows": MERGED_TABLE}]},
        "scan.pdf": {"pages": ["\n".join(SCAN_LINES)], "tables": []},
        "slides.pptx": {"pages": [t + "\n" + "\n".join(b) for t, b in SLIDES], "tables": []},
        "doc.docx": {
            "pages": [DOCX["title"] + "\n" + "\n".join(DOCX["paras"] + DOCX["bullets"]) + "\n" + flat(docx_rows)],
            "tables": [{"page": 1, "rows": docx_rows}],
        },
        "sheet.xlsx": {"pages": xl_text, "tables": [{"page": i + 1, "rows": r} for i, r in enumerate(xl_tables)]},
    }
    hwp_text = HWP_TITLE + "\n" + "\n".join(HWP_PARAS + HWP_BULLETS) + "\n" + flat(HWP_TABLE)
    for name in ("memo.hwp", "memo.hwpx"):
        gold[name] = {"pages": [hwp_text], "tables": [{"page": 1, "rows": HWP_GOLD_TABLE}]}
    for g in gold.values():
        g["text"] = "\n".join(g["pages"])
    return gold


NAMES = ("text.pdf", "table.pdf", "scan.pdf", "slides.pptx", "doc.docx", "sheet.xlsx", "memo.hwpx", "memo.hwp")


def build_one(name, out):
    """Writes one sample (memo.hwp and memo.hwpx come together). Raises ImportError or SystemExit when a tool is missing."""
    out.mkdir(parents=True, exist_ok=True)
    if name in ("text.pdf", "table.pdf", "scan.pdf"):
        {"text.pdf": make_text_pdf, "table.pdf": make_table_pdf, "scan.pdf": make_scan_pdf}[name](out / name, find_font())
    elif name == "slides.pptx":
        make_pptx(out / name)
    elif name == "doc.docx":
        make_docx(out / name)
    elif name == "sheet.xlsx":
        make_xlsx(out / name)
    elif name in ("memo.hwp", "memo.hwpx"):
        make_hwp(out)
    else:
        raise ValueError(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir", nargs="?", default=None)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-hwp", action="store_true")
    a = ap.parse_args()
    out = Path(a.out_dir) if a.out_dir else Path(tempfile.gettempdir()) / "d2c-samples"
    done = set()
    for name in NAMES:
        if (a.only and name not in a.only) or (a.no_hwp and name.startswith("memo")):
            continue
        if name.startswith("memo") and "memo" in done:
            continue
        build_one(name, out)
        done.add("memo" if name.startswith("memo") else name)
        print("wrote", name)
    (HERE / "gold.json").write_text(json.dumps(build_gold(), ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote gold.json; samples in", out)


if __name__ == "__main__":
    main()
