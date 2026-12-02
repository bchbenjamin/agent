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

import os
import sys
from unittest.mock import patch
from node_agent.windows_worker import WindowsRunner, telemetry

@pytest.mark.skipif(os.name != 'nt', reason='requires native Windows')
def test_native_windows_runtime():
    total, available, uptime = telemetry()
    assert total > 0 and 0 <= available <= total and uptime >= 0
    # Hosted Windows CI may be elevated; test only the process transport with a harmless fixture.
    with patch('node_agent.windows_worker.elevated', return_value=False):
        result = WindowsRunner().execute({'operation':'exec','approved':True,'payload':{'argv':[sys.executable,'-c','print(12345)']}})
        assert result['returncode'] == 0 and '12345' in result['stdout']
        result = WindowsRunner().execute({'operation':'shell','approved':True,'payload':{'command':'Write-Output "hermes-windows"'}})
        assert result['returncode'] == 0 and 'hermes-windows' in result['stdout']
    with patch('node_agent.windows_worker.elevated', return_value=True):
        assert WindowsRunner().execute({'approved':True})['returncode'] == 126
