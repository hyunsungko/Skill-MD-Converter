"""Office files to PDF, so that one PDF route reads every format.

docx, pptx, xlsx: our own HTML (office_to_html), printed to PDF by Chrome or Edge.
doc, ppt, xls: LibreOffice.
"""

import tempfile
import time
from pathlib import Path

from . import office_to_html
from .config import Config
from . import engines
from .engines import EngineError, EngineUnavailable, run_tree

OFFICE_EXTS = {".docx", ".pptx", ".xlsx"}
LEGACY_EXTS = {".doc", ".ppt", ".xls"}
PRINT_TIMEOUT = 300


def to_pdf(cfg: Config, src: Path, work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    if ext in OFFICE_EXTS:
        return _html_route(cfg, src, work)
    if ext in LEGACY_EXTS:
        return _soffice_route(cfg, src, work)
    raise EngineError(f"PDF로 바꿀 수 없는 형식입니다: {ext}")


def _html_route(cfg: Config, src: Path, work: Path) -> Path:
    browser = engines.detect_module().find_browser(cfg)
    if browser is None:
        raise EngineUnavailable(f"{src.suffix} 파일을 PDF로 바꿀 Chrome 또는 Edge가 없습니다")
    try:
        page = office_to_html.convert(src)
    except office_to_html.OfficeFormatError as e:
        raise EngineError(str(e)) from None
    html_file, pdf = work / "source.html", work / f"{src.stem}.pdf"
    html_file.write_text(page, encoding="utf-8")
    profile = Path(tempfile.mkdtemp(prefix="profile-", dir=work))
    code, tail = run_tree([
        str(browser), "--headless", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
        "--no-pdf-header-footer", "--print-to-pdf-no-header", f"--print-to-pdf={pdf}", html_file.as_uri(),
    ], PRINT_TIMEOUT)
    # older headless browsers return before the file is flushed
    deadline = time.time() + 15
    while time.time() < deadline and not (pdf.is_file() and pdf.stat().st_size > 0):
        time.sleep(0.2)
    if not pdf.is_file() or pdf.stat().st_size == 0:
        raise EngineError(f"브라우저가 PDF를 만들지 못했습니다(exit {code}): {tail.strip()}")
    return pdf


def _soffice_route(cfg: Config, src: Path, work: Path) -> Path:
    soffice = engines.detect_module().find_soffice(cfg)
    if soffice is None:
        raise EngineUnavailable(f"{src.suffix} 파일은 LibreOffice가 있어야 읽습니다. {src.suffix}x 형식으로 저장해 다시 넣거나 LibreOffice를 설치하십시오")
    profile = Path(tempfile.mkdtemp(prefix="profile-", dir=work))
    code, tail = run_tree([str(soffice), f"-env:UserInstallation={profile.as_uri()}", "--headless", "--convert-to", "pdf",
                           "--outdir", str(work), str(src)], PRINT_TIMEOUT)
    pdf = work / f"{src.stem}.pdf"
    if not pdf.is_file():
        raise EngineError(f"LibreOffice가 PDF를 만들지 못했습니다(exit {code}): {tail.strip()}")
    return pdf
