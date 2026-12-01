from pai_mcp.instructions import BRAIN_INSTRUCTIONS

def test_browser_cleanup_contract():
    for phrase in (
        "MANDATORY BROWSER CLEANUP",
        "Close unused agent-owned tabs immediately",
        "Before reporting completion, failure, or abandonment",
        "verify the",
        "another agent's session",
        "Idle expiry is a fallback only",
        "report\nthe cleanup blocker",
    ):
        assert phrase in BRAIN_INSTRUCTIONS
