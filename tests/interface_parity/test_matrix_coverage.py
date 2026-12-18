"""Covering-design and fixture sanity checks for the parity harness."""

from __future__ import annotations

from itertools import combinations, product

from streamlit_app.core import FormatDetector

from .cases import (
    FORMAT_FIXTURES,
    MATRIX_CASES,
    MATRIX_FACTORS,
)


def test_matrix_cases_cover_every_level_and_every_level_pair():
    levels = {name: tuple(values) for name, values in MATRIX_FACTORS}
    rows = [
        {
            name: getattr(case, name)
            for name, _values in MATRIX_FACTORS
        }
        for case in MATRIX_CASES
    ]

    # Every level of every factor appears.
    for name, values in levels.items():
        seen = {row[name] for row in rows}
        assert seen == set(values), (
            f"factor {name!r} misses levels {set(values) - seen}"
        )

    # Every pair of levels from any two distinct factors appears together.
    missing = []
    for left, right in combinations(levels, 2):
        for left_value, right_value in product(levels[left], levels[right]):
            if not any(
                row[left] == left_value and row[right] == right_value
                for row in rows
            ):
                missing.append((left, left_value, right, right_value))
    assert missing == [], f"uncovered level pairs: {missing}"


def test_matrix_case_ids_are_unique():
    ids = [case.id for case in MATRIX_CASES]
    assert len(ids) == len(set(ids))


def test_format_fixtures_detect_as_declared(tmp_path):
    for name, fixture in FORMAT_FIXTURES.items():
        query_path = tmp_path / f"{name}_query_{fixture.query_name}"
        annot_path = tmp_path / f"{name}_annot_{fixture.annot_name}"
        query_path.write_bytes(fixture.query_bytes)
        annot_path.write_bytes(fixture.annot_bytes)
        assert FormatDetector.detect(str(query_path)) == fixture.query_format
        assert FormatDetector.detect(str(annot_path)) == fixture.annot_format
