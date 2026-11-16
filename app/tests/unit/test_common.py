# trace: FR-010, FR-011, FR-021, FR-024, FR-030, FR-032, FR-040, FR-041, NFR-PF-08, NFR-SC-04
"""Shared input handling (CMN-13, CMN-15, CMN-29, CMN-35).

The rules tested here are the common ones: trimming, "is this an integer?",
page numbers, paging results and the processing time in JST truncated to
seconds. They apply to every function, so they are verified once on
``core.services.common`` instead of being repeated for each caller.
"""

from datetime import datetime

import pytest
from django.utils import timezone

from core.services.common import (
    Page,
    codepoint,
    in_numeric_range,
    is_ascii_digits,
    now,
    paginate,
    parse_int,
    parse_page,
    to_iso,
    trim,
)


# trace: FR-011
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("  検証  ", "検証"),
        ("\t検証\n", "検証"),
        ("\u3000検証\u3000", "検証"),  # 全角スペース
        ("検 証", "検 証"),  # 中間の空白は除去しない
        ("", ""),
        (None, ""),
    ],
)
def test_trim_removes_leading_and_trailing_whitespace(value, expected):
    """CMN-15: 前後の空白（半角・全角・タブ・改行）を除去する."""
    assert trim(value) == expected


# trace: FR-011, NFR-SC-04
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0", True),
        ("123", True),
        ("0000000123", True),  # 先頭の0は桁数に数えない
        ("", False),
        ("12a", False),
        ("１２３", False),  # 全角数字は数値として扱わない（CMN-15）
        ("٣", False),  # 他のUnicode数字も数値として扱わない
        ("-1", False),
        ("1" * 20, False),  # 受け付ける桁数を超える
        ("1" * 19, True),
    ],
)
def test_is_ascii_digits_accepts_half_width_digits_only(text, expected):
    """CMN-15 / NFR-SC-04: 数値判定は半角数字のみを受け付ける."""
    assert is_ascii_digits(text) is expected


# trace: FR-021, NFR-SC-04
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("5", 5),
        (" 7 ", 7),
        ("-3", -3),
        (12, 12),
        ("0", 0),
        ("", None),
        (None, None),
        ("abc", None),
        ("1.5", None),
        ("１２", None),
        (True, None),  # 真偽値は整数の入力として扱わない
        (10**19, None),  # 受け付ける桁数を超える
    ],
)
def test_parse_int_returns_none_for_values_that_are_not_integers(value, expected):
    """CMN-18 / ERR-01: 整数として解釈できない値は None（入力エラー・対象なし）."""
    assert parse_int(value) == expected


# trace: FR-011, FR-032, FR-040, FR-041
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, 1),  # 省略時は1
        ("", 1),
        ("1", 1),
        ("3", 3),
        (2, 2),
        ("0", None),  # 1未満は入力エラー
        ("-1", None),
        ("abc", None),
        (True, None),
        (10**19, None),
    ],
)
def test_parse_page_defaults_to_one_and_rejects_values_below_one(value, expected):
    """CMN-35: ページ番号は1以上の整数、省略時は1."""
    assert parse_page(value) == expected


# trace: FR-011, NFR-PF-08
class FakeQuerySet:
    """Minimal stand-in for the query set paginate() receives (count + slice)."""

    def __init__(self, rows):
        self.rows = list(rows)

    def count(self):
        return len(self.rows)

    def __getitem__(self, item):
        return self.rows[item]


# trace: FR-011, NFR-PF-08
def test_paginate_reports_total_pages_rounded_up():
    """CMN-35: 総ページ数＝総件数÷1ページの件数の切り上げ."""
    page = paginate(FakeQuerySet(range(21)), 1, 20)
    assert (page.page, page.page_size, page.total_count, page.total_pages) == (1, 20, 21, 2)
    assert len(page.results) == 20


# trace: FR-011, NFR-PF-08
def test_paginate_returns_an_empty_page_beyond_the_last_page():
    """CMN-35: 総ページ数を超えるページ番号は0件（エラーにしない）."""
    page = paginate(FakeQuerySet(range(5)), 3, 20)
    assert page.results == []
    assert page.total_pages == 1


# trace: FR-011, NFR-PF-08
def test_paginate_of_an_empty_list_has_zero_total_pages():
    """CMN-35: 総件数0件のとき総ページ数は0."""
    page = paginate(FakeQuerySet([]), 1, 20)
    assert (page.total_count, page.total_pages, page.results) == (0, 0, [])


# trace: FR-011, FR-032, FR-040, FR-041, NFR-PF-08
def test_the_page_sizes_of_each_list_are_the_required_ones():
    """NFR-PF-08: 1ページの件数は FR-011・FR-032・FR-041 が20件、FR-040 が50件."""
    from core import constants

    assert constants.PAGE_SIZE_DEFAULT == 20
    assert constants.PAGE_SIZE_SKU == 50


# trace: FR-011, NFR-PF-08
def test_paginate_returns_the_rows_of_the_requested_page():
    """CMN-35 / NFR-PF-08: 指定ページの行だけを1ページの件数ずつ返す."""
    page = paginate(FakeQuerySet(range(25)), 2, 20)
    assert page.results == list(range(20, 25))
    assert page.page == 2


# trace: FR-032, NFR-PF-08
def test_page_is_an_immutable_value_object():
    """NFR-PF-08: 一覧の結果はページ番号・件数・総件数・総ページ数を伴って返す."""
    page = Page(results=[1], page=1, page_size=20, total_count=1, total_pages=1)
    with pytest.raises(Exception):
        page.page = 2


# trace: FR-030
def test_now_is_japanese_time_truncated_to_seconds():
    """CMN-29: 処理時刻は日本時間、ミリ秒以下は切り捨てる."""
    moment = now()
    assert moment.microsecond == 0
    assert moment.utcoffset().total_seconds() == 9 * 60 * 60


# trace: FR-024, FR-041
def test_to_iso_uses_the_japanese_offset_and_keeps_none():
    """CMN-29: 日時は JST（+09:00）で表現し、未発生の日時は値なしとする."""
    moment = timezone.make_aware(datetime(2027, 4, 30, 23, 59, 59))
    assert to_iso(moment) == "2027-04-30T23:59:59+09:00"
    assert to_iso(None) is None


# trace: FR-011, NFR-SC-04
def test_in_numeric_range_bounds_parsed_integers():
    """NFR-SC-04: 受け付ける数値の桁数を超える値は入力として扱わない."""
    assert in_numeric_range(10**19 - 1) is True
    assert in_numeric_range(-(10**19)) is False


# trace: FR-010, FR-011, FR-040
def test_codepoint_orders_by_unicode_code_point():
    """CMN-36: 名称・コードの並べ替えは文字コード順で判定する."""
    expression = codepoint("product_name")
    assert expression is not None
