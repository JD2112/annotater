"""Interface parity over the ADR 0003 case matrix.

Every case runs the API adapter (compared against the committed pre-refactor
golden baseline) and the framework-free core adapter (compared against the
API on canonical result fields, provenance, and exports).
"""

from __future__ import annotations

import pytest

from streamlit_app.core.engine_registry import engine_available

from .adapters import ApiAdapter, assert_api_core_parity, run_core_case
from .cases import MATRIX_CASES, matrix_actions


@pytest.mark.parametrize("case", MATRIX_CASES, ids=[case.id for case in MATRIX_CASES])
def test_interface_parity_matrix_case(
    api_client, baseline_recorder, tmp_path, case
):
    if not engine_available(case.engine):
        pytest.skip(f"{case.engine} engine unavailable")

    adapter = ApiAdapter(api_client)
    api_obs = adapter.run_actions(
        matrix_actions(case),
        provenance_roles=("query", "annot"),
    )
    baseline_recorder.check("matrix", case.id, api_obs)

    core_run = run_core_case(case, tmp_path)
    assert_api_core_parity(case, api_obs, core_run)
