import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "deployment"
    / "gcp"
    / "device_access"
    / "egress_guard.py"
)
SPEC = importlib.util.spec_from_file_location("gcp_egress_guard", MODULE_PATH)
assert SPEC and SPEC.loader
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


def test_warning_and_critical_threshold_boundaries():
    warning = 500 * guard.MIB
    critical = 700 * guard.MIB
    assert guard.threshold_state(warning - 1, warning, critical) == (False, False)
    assert guard.threshold_state(warning, warning, critical) == (True, False)
    assert guard.threshold_state(critical - 1, warning, critical) == (True, False)
    assert guard.threshold_state(critical, warning, critical) == (True, True)


@pytest.mark.parametrize(
    "usage,warning,critical",
    [(-1, 1, 2), (0, 0, 2), (0, 3, 3), (0, 4, 3)],
)
def test_invalid_thresholds_are_rejected(usage, warning, critical):
    with pytest.raises(ValueError):
        guard.threshold_state(usage, warning, critical)
