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

from node_agent.windows_desktop import parser, encoded_image, target_control
from unittest.mock import MagicMock

def test_desktop_requires_window_identity():
    with pytest.raises(SystemExit):
        parser().parse_args(["screenshot"])
    args = parser().parse_args(["screenshot", "--handle", "100", "--pid", "20"])
    assert (args.handle, args.pid) == (100, 20)

def test_desktop_rejects_arbitrary_keyboard_sequences():
    with pytest.raises(SystemExit):
        parser().parse_args(["key", "--handle", "100", "--pid", "20", "--key", "^a"])

def test_duplicate_automation_ids_rejected():
    window = MagicMock()
    control = MagicMock()
    control.element_info.automation_id = "test"
    window.descendants.return_value = [control, control]
    with pytest.raises(ValueError):
        target_control(window, "test")

def test_screenshot_output_budget():
    from PIL import Image
    import base64
    data = encoded_image(Image.new("RGB", (1920, 1080), "white"))
    assert len(base64.b64decode(data["base64"])) <= 18000
    assert data["width"] <= 1200 and data["mime_type"] == "image/jpeg"
