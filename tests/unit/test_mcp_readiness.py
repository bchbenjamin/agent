import importlib.util
from pathlib import Path
from unittest.mock import patch

path = Path(__file__).resolve().parents[2] / "deployment/install/verify-mcp-readiness.py"
spec = importlib.util.spec_from_file_location("mcp_readiness", path)
readiness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(readiness)

def test_retry_connection_refused_and_bad_gateway_before_401():
    with patch.object(readiness, "probe", side_effect=[("000", 7), ("502", 0), ("401", 0)]) as probe, patch.object(readiness.time, "sleep"):
        assert readiness.wait_for_rejection(readiness.LOCAL, True)
        assert probe.call_count == 3

def test_never_accept_unexpected_success_or_policy_denial():
    for code in ("200", "403"):
        with patch.object(readiness, "probe", return_value=(code, 0)) as probe:
            assert not readiness.wait_for_rejection(readiness.PUBLIC, False)
            probe.assert_called_once()

def test_reports_failure_at_deadline():
    with patch.object(readiness, "probe", return_value=("000", 28)) as probe:
        assert not readiness.wait_for_rejection(readiness.PUBLIC, True, wait=0)
        probe.assert_called_once()
