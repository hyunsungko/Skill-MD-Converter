import pytest

import scoring

ROWS = [["권역", "지역", "합계"], ["수도권", "서울", "1,250"], ["영남", "부산", "640"], ["대구", "420"]]

PIPE = """
| 권역 | 지역 | 합계 |
|---|---|---|
| 수도권 | 서울 | 1250 |
| 영남 | 부산 | 640 |
|  | 대구 | 420 |
"""

HTML = """<table>
<tr><th>권역</th><th>지역</th><th>합계</th></tr>
<tr><td>수도권</td><td>서울</td><td>1,250</td></tr>
<tr><td rowspan="2">영남</td><td>부산</td><td>640</td></tr>
<tr><td>대구</td><td>420</td></tr>
</table>"""


def test_cer_zero_for_same_text_with_different_markup_and_spacing():
    gold = "분기 운영 점검\n서버 로그는 매주 확인"
    out = "# 분기  운영 점검\n\n**서버** 로그는 매주 확인\n"
    assert scoring.cer(gold, out) == 0


def test_cer_counts_one_substitution():
    assert scoring.cer("가나다라", "가나다마") == pytest.approx(0.25)


def test_cer_normalises_fullwidth_and_ignores_html_and_page_markers():
    out = "{0}------------------------------------------------\n<p>ＡＢＣ １２３</p>\n![그림](assets/a.png)"
    assert scoring.cer("ABC 123", out) == 0


def test_cer_rejects_empty_gold():
    with pytest.raises(ValueError):
        scoring.cer("  \n", "x")


def test_edit_distance_basics():
    assert scoring.edit_distance("", "abc") == 3
    assert scoring.edit_distance("kitten", "sitting") == 3


@pytest.mark.parametrize("md", [PIPE, HTML])
def test_table_score_full_for_pipe_and_html(md):
    s = scoring.table_score(ROWS, md)
    assert s.cell_recall == 1 and s.complete_rows == 1


def test_table_score_detects_value_in_the_wrong_row():
    swapped = PIPE.replace("| 수도권 | 서울 | 1250 |", "| 수도권 | 서울 | 640 |").replace(
        "| 영남 | 부산 | 640 |", "| 영남 | 부산 | 1250 |"
    )
    s = scoring.table_score(ROWS, swapped)
    assert s.complete_rows < 1 and s.cell_recall < 1


def test_table_score_zero_when_table_is_flattened_to_text():
    s = scoring.table_score(ROWS, "수도권 서울 1250 영남 부산 640 대구 420")
    assert s.cell_recall == 0


def test_table_score_partial_when_a_cell_is_missing():
    s = scoring.table_score(ROWS, PIPE.replace("부산", "부사"))
    assert 0 < s.cell_recall < 1 and s.complete_rows == pytest.approx(3 / 4)


def test_table_score_ignores_text_outside_tables():
    s = scoring.table_score([["수도권", "서울"]], "수도권 서울\n\n| a | b |\n|---|---|\n| x | y |")
    assert s.cell_recall == 0


def test_number_recall_ignores_commas_and_counts_multiplicity():
    gold = "1,250원 그리고 3명 그리고 3개"
    assert scoring.number_recall(gold, "1250 원, 3명") == pytest.approx(2 / 3)
    assert scoring.number_recall(gold, "1,250 3 3") == 1


def test_number_recall_needs_numbers_in_gold():
    with pytest.raises(ValueError):
        scoring.number_recall("숫자 없음", "1")


def test_gold_scores_perfectly_against_itself():
    import json
    from pathlib import Path

    gold = json.loads((Path(__file__).parent / "samples" / "gold.json").read_text(encoding="utf-8"))
    assert len(gold) == 8
    for name, g in gold.items():
        assert scoring.cer(g["text"], g["text"]) == 0, name
        if scoring.numbers(g["text"]):
            assert scoring.number_recall(g["text"], g["text"]) == 1, name
        for t in g["tables"]:
            pipe = "\n".join("| " + " | ".join(r) + " |" for r in t["rows"])
            assert scoring.table_score(t["rows"], pipe).complete_rows == 1, name
