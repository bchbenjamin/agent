"""The current installer uses the existing bot, not a second credential."""
from pathlib import Path
import importlib.util
import hashlib
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
INSTALL = ROOT / "deployment/oracle/update-owner-controls.sh"
PATCH = ROOT / "deployment/oracle/patch-same-bot-adapter.py"


def test_installer_no_longer_requests_a_dedicated_bot():
    source = INSTALL.read_text()
    assert "Dedicated approval bot token (hidden" not in source
    assert '"PAI_SAME_BOT_APPROVALS":"1"' in source
    assert '"PAI_ROUTINE_APPROVAL_BOT_TOKEN_FILE":""' in source
    assert 'install-same-bot-transport.sh' in source
    subprocess.run(["bash", "-n", str(INSTALL)], check=True)
    subprocess.run(["bash", "-n", str(ROOT / "deployment/oracle/install-same-bot-transport.sh")], check=True)


def test_pinned_patcher_rejects_unknown_source_and_only_changes_polling(monkeypatch):
    spec = importlib.util.spec_from_file_location("native_patch", PATCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fixture = ("async def fixture():\n"
               "            if True:\n" + module.OLD + "\n").encode()
    with pytest.raises(ValueError):
        module.patch(fixture)
    monkeypatch.setattr(module, "EXPECTED_SHA", hashlib.sha256(fixture).hexdigest())
    patched = module.patch(fixture)
    assert patched.decode() == fixture.decode().replace(module.OLD, module.NEW)
    assert module.patch(patched) == patched
    with pytest.raises(ValueError):
        module.patch(patched + b"\n# unexpected change")
