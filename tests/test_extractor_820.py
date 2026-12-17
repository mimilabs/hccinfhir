"""Tests for the X12 820 payment remittance parser's date handling."""

import pytest

from hccinfhir.extractor_820 import _parse_date, extract_payment_820
from hccinfhir import get_820_sample


@pytest.mark.parametrize(("raw", "expected"), [
    ("20250108", "2025-01-08"),
    ("20240229", "2024-02-29"),   # valid leap day
    ("20230229", None),           # 2023 is not a leap year
    ("20240431", None),           # April has 30 days
    ("00009999", None),           # previously returned "0000-99-99"
    ("2025010", None),            # wrong length
    ("2025-01-08", None),         # already formatted
    ("", None),
])
def test_parse_date_validates_calendar(raw, expected):
    assert _parse_date(raw) == expected


def test_sample_dates_still_parse():
    """The bundled samples must keep producing real ISO dates."""
    payment = extract_payment_820(get_820_sample(1))[0]
    assert payment.report_date is not None
    periods = [
        entry.coverage_period_start
        for member in payment.members
        for entry in member.remittance_entries
        if entry.coverage_period_start is not None
    ]
    assert periods
    for value in periods:
        assert len(value) == 10 and value[4] == "-" and value[7] == "-"
