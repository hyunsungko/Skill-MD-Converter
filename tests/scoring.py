"""Scores converted Markdown against gold text. Standard library only.

Text:    character error rate after NFKC and whitespace removal, with Markdown/HTML markup stripped from both sides.
Tables:  each gold row (the cells that must sit together) is looked up row by row in every table of the output,
         pipe or HTML. Works with merged cells: a merged value only has to appear in some row with its neighbours.
Numbers: recall of the numbers in the gold text, commas ignored.
"""

import html
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

SEP = "\x1f"
_TAG = re.compile(r"<[^>]+>")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_PAGE_MARK = re.compile(r"\{\d+\}-{3,}")
_TABLE_RULE = re.compile(r"^\s*\|?[\s:\-|]+\|?\s*$")
_MARKS = re.compile(r"[#*_>`~|\u2022\u25cb\u25a1\u25aa●-]")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def normalize(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def strip_markup(md: str) -> str:
    md = re.sub(r"^> 주의:.*$", "", html.unescape(md), flags=re.M)
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md = _IMAGE.sub("", md)
    md = _PAGE_MARK.sub("", md)
    md = "\n".join(line for line in md.splitlines() if not _TABLE_RULE.match(line))
    md = _TAG.sub(" ", md)
    return normalize(_MARKS.sub("", md))


def edit_distance(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def prose(md: str) -> str:
    """The output without its tables: a repeated merged value is table_score's business, not a wrong letter."""
    md = re.sub(r"<table\b.*?</table>", "", md, flags=re.S | re.I)
    return "\n".join(line for line in md.splitlines() if not line.lstrip().startswith("|"))


def gold_prose(entry: dict) -> str:
    """The gold text without the lines that hold table cells."""
    joined = set()
    for table in entry["tables"]:
        rows = ["".join(normalize(c) for c in row) for row in table["rows"]]
        joined |= {*rows, "".join(rows)}
    return chr(10).join(line for line in entry["text"].splitlines() if normalize(line) not in joined)


def cer(gold_text: str, output_md: str) -> float:
    g = strip_markup(gold_text)
    if not g:
        raise ValueError("gold text is empty after normalisation")
    return edit_distance(g, strip_markup(output_md)) / len(g)


def _cell_key(s: str) -> str:
    s = normalize(html.unescape(_TAG.sub("", s)))
    return re.sub(r"(?<=\d),(?=\d)", "", s)


def extract_rows(md: str) -> list[list[str]]:
    rows = []
    for tr in re.findall(r"<tr\b.*?</tr>", md, flags=re.S | re.I):
        rows.append([_cell_key(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, flags=re.S | re.I)])
    in_html = re.sub(r"<table\b.*?</table>", "", md, flags=re.S | re.I)
    for line in in_html.splitlines():
        line = line.strip()
        if line.count("|") >= 2 and not _TABLE_RULE.match(line):
            cells = line.strip("|").split("|")
            rows.append([_cell_key(c) for c in cells])
    return rows


@dataclass(frozen=True)
class TableScore:
    cell_recall: float
    complete_rows: float


def table_score(gold_rows: list[list[str]], output_md: str) -> TableScore:
    out = [SEP.join(r) for r in extract_rows(output_md)]
    found = 0
    total = 0
    complete = 0
    for gold in gold_rows:
        keys = [_cell_key(c) for c in gold if c]
        if not keys:
            continue
        best = max((sum(k in row for k in keys) for row in out), default=0)
        found += best
        total += len(keys)
        complete += best == len(keys)
    if not total:
        raise ValueError("gold table has no cells")
    return TableScore(found / total, complete / len([g for g in gold_rows if any(g)]))


def numbers(text: str) -> Counter:
    t = unicodedata.normalize("NFKC", html.unescape(text))
    return Counter(n.replace(",", "") for n in _NUMBER.findall(t))


def number_recall(gold_text: str, output_md: str) -> float:
    want = numbers(gold_text)
    if not want:
        raise ValueError("gold text has no numbers")
    got = numbers(output_md)
    return sum(min(c, got[n]) for n, c in want.items()) / sum(want.values())
