"""The AI_Context folder: one Markdown per document, a record per document, an index, and optionally one merged file.

    INDEX.md
    <file.ext>.md
    assets/<file.ext>/...
    records/<file.ext>.json
    ALL.md
"""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .pages import Document

_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def engine_option(engine: str, images: bool) -> str:
    return engine if images else f"{engine}+no-images"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def read_record(out: Path, name: str) -> dict | None:
    try:
        return json.loads((out / "records" / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def records(out: Path) -> list[dict]:
    folder = out / "records"
    found = [read_record(out, p.relative_to(folder).as_posix()[:-5]) for p in sorted(folder.rglob("*.json"))] if folder.is_dir() else []
    return [r for r in found if r]


def is_current(out: Path, name: str, sha: str, option: str) -> bool:
    rec = read_record(out, name)
    return bool(rec) and rec.get("sha256") == sha and rec.get("version") == __version__ \
        and rec.get("engine_option") == option and (out / f"{name}.md").is_file()


def _body(name: str, doc: Document, images: Path | None, keep_images: bool, out: Path) -> str:
    assets = out / "assets" / name
    up = "../" * name.count("/")
    shutil.rmtree(assets, ignore_errors=True)

    def fix(match: re.Match) -> str:
        alt, target = match.groups()
        source = images / target if images and not re.match(r"[a-z]+:", target) else None
        if not keep_images or source is None or not source.is_file():
            return "" if not keep_images else match.group(0)
        assets.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, assets / source.name)
        return f"![{alt}]({up}assets/{quote(name)}/{quote(source.name)})"

    parts = []
    many = len(doc.pages) > 1
    for number, page in enumerate(doc.pages, 1):
        text = _IMAGE.sub(fix, page.markdown) if images or not keep_images else page.markdown
        parts.append((f"<!-- 쪽 {number} · {page.engine} -->\n\n" if many else "") + text.strip())
    header = "".join(f"> 주의: {w}\n" for w in doc.warnings)
    return (header + "\n" if header else "") + "\n\n".join(parts) + "\n"


def write_document(out: Path, name: str, source: Path, sha: str, option: str, doc: Document,
                   images: Path | None, keep_images: bool) -> None:
    _write(out / f"{name}.md", _body(name, doc, images, keep_images, out))
    record = {
        "source": str(source), "sha256": sha, "version": __version__, "engine_option": option,
        "pages": [{"number": n, "engine": p.engine} for n, p in enumerate(doc.pages, 1)],
        "warnings": doc.warnings, "output": f"{name}.md",
    }
    _write(out / "records" / f"{name}.json", json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def write_index(out: Path) -> None:
    rows = ["| 문서 | 쪽 | 엔진 | 경고 | 링크 |", "|---|---|---|---|---|"]
    for r in sorted(records(out), key=lambda r: r["output"]):
        engines = {}
        for p in r["pages"]:
            engines[p["engine"]] = engines.get(p["engine"], 0) + 1
        used = ", ".join(f"{e} {n}" for e, n in engines.items())
        warn = "<br>".join(_cell(w) for w in r["warnings"]) or "-"
        rows.append(f"| {_cell(r['output'][:-3])} | {len(r['pages'])} | {used} | {warn} | [{_cell(r['output'])}]({quote(r['output'])}) |")
    _write(out / "INDEX.md", "# 문서 목록\n\n" + "\n".join(rows) + "\n")


def write_all(out: Path) -> None:
    parts = []
    for r in sorted(records(out), key=lambda r: r["output"]):
        md = out / r["output"]
        if md.is_file():
            text = md.read_text(encoding="utf-8").replace("](" + "../" * r["output"].count("/") + "assets/", "](assets/")
            parts.append(f"# {r['output'][:-3]}\n\n{text.strip()}\n")
    _write(out / "ALL.md", "\n---\n\n".join(parts))
