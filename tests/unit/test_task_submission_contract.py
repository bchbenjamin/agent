import pytest
from pai_mcp import server as module


def test_exact_operations_exposed():
    tool = next(t for t in module.server._tool_manager.list_tools() if t.name == "submit_task")
    assert set(tool.parameters["properties"]["operation"]["enum"]) == {
        "exec", "shell", "service_status", "service_restart", "owner_maintenance"
    }


@pytest.mark.parametrize("op,payload", [
    ("terminal", {"command":"hostname"}),
    ("exec", {"command":"hostname"}),
    ("exec", {"argv":[]}),
    ("exec", {"argv":["hostname",1]}),
    ("exec", {"argv":["hostname"],"timeout":121}),
    ("shell", {"argv":["hostname"]}),
    ("shell", {"command":""}),
    ("service_status", {}),
])
def test_invalid_requests_rejected_before_api(monkeypatch, op, payload):
    monkeypatch.setattr(module,"_api",lambda *a,**k: pytest.fail("invalid request forwarded"))
    with pytest.raises(ValueError):
        module.submit_task("pi5",op,payload)


@pytest.mark.parametrize("op,payload", [
    ("exec", {"argv":["hostname"],"timeout":10}),
    ("exec", {"argv":"hostname"}),
    ("shell", {"command":"pwd; ls","timeout":30}),
    ("service_status", {"service":"beeper.service"}),
    ("service_restart", {"service":"beeper.service"}),
])
def test_valid_requests_preserve_api_policy(monkeypatch, op, payload):
    monkeypatch.setattr(module,"_api",lambda method,path,body: {"method":method,"path":path,"body":body})
    result=module.submit_task("pi5",op,payload)
    assert result["body"]=={"target_node":"pi5","operation":op,"payload":payload}
