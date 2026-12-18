"""In-scope error-path parity against the pre-refactor golden baseline."""

from __future__ import annotations

import pytest

from .adapters import ApiAdapter
from .cases import ERROR_CASES


@pytest.mark.parametrize(
    "case", ERROR_CASES, ids=[case.id for case in ERROR_CASES]
)
def test_error_case_matches_golden(
    api_client, baseline_recorder, tmp_path, case
):
    adapter = ApiAdapter(api_client)
    observation = adapter.run_actions(case.actions)
    baseline_recorder.check("errors", case.id, observation)

    if case.core_probe is None:
        return
    assert case.core_error is not None
    with pytest.raises(case.core_error) as info:
        case.core_probe(tmp_path)
    # Error parity by class/message: the API 400 detail is the core message
    # (or a documented prefix like "Column mapping failed: ").
    last_step = list(observation["steps"].values())[-1]
    assert last_step["status"] == 400, last_step
    body = last_step.get("body")
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, str):
        assert str(info.value) in detail, (
            f"API detail {detail!r} does not carry core message "
            f"{str(info.value)!r}"
        )
