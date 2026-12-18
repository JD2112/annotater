"""Declaration / provenance parity cases (extension-neutral and custom)."""

from __future__ import annotations

import pytest

from .adapters import ApiAdapter
from .cases import DECLARATION_CASES


@pytest.mark.parametrize(
    "case", DECLARATION_CASES, ids=[case.id for case in DECLARATION_CASES]
)
def test_declaration_case_matches_golden(api_client, baseline_recorder, case):
    adapter = ApiAdapter(api_client)
    observation = adapter.run_actions(
        case.actions,
        provenance_roles=case.provenance_roles,
    )
    baseline_recorder.check("declarations", case.id, observation)

    for role in case.provenance_roles:
        key = f"{role}_source_coordinate_system"
        assert observation["provenance"][key] == case.expected_provenance[role]

    preview = observation["steps"][case.preview_step_label]["body"]["preview"]
    first = preview[0]
    assert {
        key: first.get(key) for key in case.expected_preview_first
    } == case.expected_preview_first
