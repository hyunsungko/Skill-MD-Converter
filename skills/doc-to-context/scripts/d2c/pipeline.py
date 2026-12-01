"""Turn files into the AI_Context folder. One document at a time; a failed document never leaves half a result."""

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import engines, office, output
from .config import Config
from .pages import Document, Page, merge

HWP_EXTS = {".hwp", ".hwpx"}
SUPPORTED = {".pdf"} | HWP_EXTS | office.OFFICE_EXTS | office.LEGACY_EXTS
ENGINES = ("auto", "marker", "granite")

HWP_WARNING = "hwp-tool로 읽었습니다. 자동 번호와 글머리표는 사라지고, 머리말·꼬리말·각주의 글이 본문에 섞여 나올 수 있습니다."


@dataclass
class Result:
    name: str
    source: str
    status: str  # done | skipped | failed
    message: str = ""
    pages: int = 0
    warnings: list[str] = field(default_factory=list)


def collect(paths: list[Path], out: Path) -> list[tuple[Path, str]]:
    """(file, name in the output). A file found in a folder is named by its path below that folder. Anything inside the output folder and Office lock files are left out."""
    found: list[tuple[Path, str]] = []
    out = out.resolve()
    for p in paths:
        if p.is_dir():
            found += sorted((f, f.relative_to(p).as_posix()) for f in p.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED
                            and not f.name.startswith("~$") and out not in f.resolve().parents)
        else:
            found.append((p, p.name))
    seen, unique = set(), []
    for f, name in found:
        key = f.resolve()
        if key not in seen:
            seen.add(key)
            unique.append((f, name))
    return unique


def spread_paragraphs(text: str) -> str:
    """hwp-tool puts one paragraph per line; Markdown would run them together. Tables keep their lines."""
    out, in_table, previous = [], False, ""
    for line in text.split("\n"):
        in_table = in_table or line.startswith("<table")
        apart = previous.strip() and line.strip() and not in_table and not (previous.startswith("|") and line.startswith("|"))
        out += ["", line] if apart else [line]
        if "</table>" in line:
            in_table = False
        previous = line
    return "\n".join(out).strip()


def _pdf_pages(cfg: Config, pdf: Path, engine: str, work: Path, log) -> tuple[Document, engines.MarkerResult | None]:
    if engine == "granite":
        done = engines.run_granite(cfg, pdf, None, log=work / "granite.log", on_progress=lambda n, t, p: log(f"  granite {n}/{t} ({p}쪽)"))
        return Document([Page("granite", done[n]) for n in sorted(done)]), None
    log("  Marker로 읽는 중")
    result = engines.run_marker(cfg, pdf, work / "marker")
    if not result.tables:
        return merge(result.pages, [], None), result
    if engine == "marker":
        return merge(result.pages, result.tables, None, "--engine marker로 지정함"), result
    granite, why = engines.granite_check(cfg)
    if granite is None:
        return merge(result.pages, result.tables, None, why), result
    log(f"  표가 든 {len(result.tables)}쪽을 granite로 읽는 중")
    done = engines.run_granite(cfg, pdf, result.tables, log=work / "granite.log",
                               on_progress=lambda n, t, p: log(f"  granite {n}/{t} ({p}쪽)"))
    return merge(result.pages, result.tables, done), result


def _pdf_route(cfg: Config, pdf: Path, engine: str, work: Path, log) -> tuple[Document, Path | None]:
    doc, marker = _pdf_pages(cfg, pdf, engine, work, log)
    if marker is None:
        return doc, None
    ocr = [n for n in marker.ocr if doc.pages[n - 1].engine == "marker"]
    note = [f"글자 정보가 없는 쪽({', '.join(map(str, ocr))})을 그림에서 읽었습니다. 잘못 읽은 글자가 있을 수 있습니다."] if ocr else []
    return Document(doc.pages, doc.warnings + note), marker.images


def _blank_page_warning(doc: Document) -> list[str]:
    blank = [n for n, p in enumerate(doc.pages, 1) if not p.markdown.strip()]
    if not blank:
        return []
    listed = ", ".join(map(str, blank))
    return [f"글이 읽히지 않은 쪽이 있습니다({listed}쪽). 스캔한 그림이거나 글자를 읽지 못한 쪽일 수 있으니 원본을 확인하십시오."]


def _read(cfg: Config, src: Path, engine: str, work: Path, log) -> tuple[Document, Path | None]:
    ext = src.suffix.lower()
    if ext in HWP_EXTS:
        md = engines.run_hwp_tool(cfg, src, work / "hwp.md")
        warnings = [HWP_WARNING]
        if engine != "auto":
            warnings.append(f"--engine {engine}은 HWP에 적용되지 않습니다. HWP는 hwp-tool만 씁니다.")
        return Document([Page("hwp-tool", spread_paragraphs(md))], warnings), None
    pdf = src
    if ext != ".pdf":
        log("  PDF로 바꾸는 중")
        pdf = office.to_pdf(cfg, src, work / "office")
    doc, images = _pdf_route(cfg, pdf, engine, work, log)
    return Document(doc.pages, doc.warnings + _blank_page_warning(doc)), images


def convert_one(cfg: Config, src: Path, name: str, out: Path, engine: str, images: bool, force: bool, log) -> Result:
    if src.suffix.lower() not in SUPPORTED:
        return Result(name, str(src), "failed", f"지원하지 않는 형식입니다({src.suffix or '확장자 없음'})")
    sha = output.sha256_file(src)
    option = output.engine_option(engine, images)
    if not force and output.is_current(out, name, sha, option):
        return Result(name, str(src), "skipped", "이미 변환되어 있습니다")
    log(f"{name}")
    work = Path(tempfile.mkdtemp(prefix="d2c-"))
    try:
        doc, image_dir = _read(cfg, src, engine, work, log)
        output.write_document(out, name, src.resolve(), sha, option, doc, image_dir, images)
        return Result(name, str(src), "done", pages=len(doc.pages), warnings=doc.warnings)
    except engines.EngineError as e:
        return Result(name, str(src), "failed", str(e))
    except Exception as e:
        return Result(name, str(src), "failed", f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def convert_all(cfg: Config, paths: list[Path], out: Path, engine: str = "auto", merged: bool = False,
                images: bool = True, force: bool = False, log=lambda s: None) -> list[Result]:
    files = collect(paths, out)
    results: list[Result] = []
    owner: dict[str, Path] = {}
    for src, name in files:
        previous = owner.setdefault(name.casefold(), src.resolve())
        if previous != src.resolve():
            results.append(Result(name, str(src), "failed",
                                  f"같은 이름의 파일이 둘 있습니다({previous}). 하나를 옮기거나 이름을 바꿔 따로 변환하십시오"))
            continue
        results.append(convert_one(cfg, src, name, out, engine, images, force, log))
    if output.records(out):
        output.write_index(out)
    if merged and output.records(out):
        output.write_all(out)
    return results
