import pytest
from node_agent.windows_worker import command_for, CAPABILITIES

def test_windows_approval_required_even_for_trusted_client():
    with pytest.raises(PermissionError):
        command_for({"operation":"shell","trusted_execution":True,"payload":{"command":"Get-Date"}})

def test_windows_shell():
    assert command_for({"operation":"shell","approved":True,"payload":{"command":"Get-Date"}}) == [
        "powershell.exe","-NoLogo","-NoProfile","-NonInteractive","-Command","Get-Date"]

def test_windows_argv_keeps_spaces():
    argv = [r"C:\Program Files\App\app.exe", "one argument"]
    assert command_for({"operation":"exec","approved":True,"payload":{"argv":argv}}) == argv

@pytest.mark.parametrize("payload", [{"argv":[]},{"argv":"cmd"},{"argv":["test.cmd"]},{"argv":["bad\x00"]}])
def test_invalid_argv(payload):
    with pytest.raises(ValueError):
        command_for({"operation":"exec","approved":True,"payload":payload})

def test_no_systemd_capability():
    assert "systemd" not in CAPABILITIES
