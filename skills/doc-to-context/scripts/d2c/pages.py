"""Which engine reads which page, and what a converted document is."""

import re
from dataclasses import dataclass, field

PICTURE_NOTE = "[그림: 안의 글과 숫자는 읽지 않음 / picture: text and numbers inside were not read]"
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_PAGE_BREAK = re.compile(r"^\{\d+\}-{48}$", re.M)


@dataclass(frozen=True)
class Page:
    engine: str
    markdown: str


@dataclass(frozen=True)
class Document:
    pages: list[Page]
    warnings: list[str] = field(default_factory=list)


class EngineOutputError(Exception):
    pass


def split_marker_pages(markdown: str, page_stats: list[dict]) -> tuple[list[Page], list[int]]:
    """Marker's paginated Markdown and page_stats → pages, and the 1-based numbers of pages that hold a table."""
    texts = _PAGE_BREAK.split(markdown)[1:]
    if len(texts) != len(page_stats):
        raise EngineOutputError(f"Marker returned {len(texts)} page texts but {len(page_stats)} page records")
    tables = [n for n, p in enumerate(page_stats, 1) if any(name == "Table" for name, _ in p["block_counts"])]
    return [Page("marker", note_pictures(t).strip()) for t in texts], tables


def note_pictures(markdown: str) -> str:
    return _IMAGE.sub(lambda m: f"{m.group(0)}\n\n{PICTURE_NOTE}", markdown)


def merge(marker_pages: list[Page], tables: list[int], granite: dict[int, str] | None, why_not: str = "") -> Document:
    """Table pages come from granite. Without granite they stay with Marker, and the document says so."""
    if not tables:
        return Document(marker_pages)
    if granite is None:
        listed = ", ".join(map(str, tables))
        return Document(marker_pages, [
            f"표가 든 쪽({listed})을 granite 없이 Marker로 읽었습니다. 까닭: {why_not}. "
            "병합된 표는 값이 다른 행이나 열에 붙어 나올 수 있습니다. 표를 쓰기 전에 원본과 맞춰 보십시오."
        ])
    missing = [n for n in tables if n not in granite]
    if missing:
        raise EngineOutputError(f"granite returned no text for page {', '.join(map(str, missing))}")
    pages = [Page("granite", granite[n].strip()) if n in granite else p for n, p in enumerate(marker_pages, 1)]
    return Document(pages, [
        f"표가 든 쪽({', '.join(map(str, tables))})을 granite로 읽었습니다. "
        "표에서 값이 빠질 수 있으니 숫자가 중요하면 원본과 맞춰 보십시오."
    ])
