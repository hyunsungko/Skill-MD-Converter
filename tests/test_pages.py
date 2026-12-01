import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import pages as P

BREAK = "-" * 48
TEXT = f"{{0}}{BREAK}\n\n하나\n\n{{1}}{BREAK}\n\n| a | b |\n\n{{2}}{BREAK}\n\n![](x.jpeg)\n"
STATS = [{"block_counts": [["Text", 1]]}, {"block_counts": [["Table", 2]]}, {"block_counts": [["Diagram", 1]]}]


def test_only_the_page_with_a_table_goes_to_granite():
    marker, tables = P.split_marker_pages(TEXT, STATS)
    assert tables == [2]
    doc = P.merge(marker, tables, {2: "표 결과"})
    assert [(p.engine, p.markdown) for p in doc.pages[:2]] == [("marker", "하나"), ("granite", "표 결과")]


def test_no_table_means_no_granite_and_no_warning():
    marker, _ = P.split_marker_pages(TEXT, STATS)
    assert P.merge(marker, [], None).warnings == []


def test_missing_granite_is_said_out_loud_with_the_page_and_the_reason():
    marker, tables = P.split_marker_pages(TEXT, STATS)
    doc = P.merge(marker, tables, None, "그래픽 카드가 없음")
    assert {p.engine for p in doc.pages} == {"marker"}
    assert "2" in doc.warnings[0] and "그래픽 카드가 없음" in doc.warnings[0]


def test_a_table_page_granite_did_not_return_is_an_error():
    marker, tables = P.split_marker_pages(TEXT, STATS)
    with pytest.raises(P.EngineOutputError, match="page 2"):
        P.merge(marker, tables, {})


def test_pictures_carry_a_note():
    marker, _ = P.split_marker_pages(TEXT, STATS)
    assert P.PICTURE_NOTE in marker[2].markdown


def test_page_count_mismatch_is_an_error():
    with pytest.raises(P.EngineOutputError):
        P.split_marker_pages(TEXT, STATS[:2])


def test_a_page_whose_text_looks_like_a_rule_is_not_split():
    marker, _ = P.split_marker_pages(f"{{0}}{BREAK}\n\n앞\n\n{BREAK}\n\n뒤\n", STATS[:1])
    assert "앞" in marker[0].markdown and "뒤" in marker[0].markdown
