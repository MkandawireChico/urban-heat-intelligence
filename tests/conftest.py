"""Shared test configuration for API contract tests."""

import pytest

from heatadapt.api import app


@pytest.fixture(autouse=True)
def bypass_planning_auth_for_legacy_tests(request: pytest.FixtureRequest):
    """Keep existing business-logic tests focused; auth tests opt out by marker."""
    app.state.test_auth_bypass = request.node.get_closest_marker("auth_boundary") is None
    yield
    app.state.test_auth_bypass = False
