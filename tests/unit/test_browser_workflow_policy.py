from pathlib import Path
from pai_mcp.instructions import BRAIN_INSTRUCTIONS

def test_browser_workflow_policy():
    path=Path(__file__).resolve().parents[2]/"integrations/hermes/skills/browser-workflow/SKILL.md"
    skill=path.read_text()
    assert "hermes-desktop" in skill
    assert "Never switch tools" in skill
    assert "verify closure" in skill
    assert "Never\nswitch browser backends to circumvent an access restriction" in BRAIN_INSTRUCTIONS
    assert "never guess visual observations" in BRAIN_INSTRUCTIONS
