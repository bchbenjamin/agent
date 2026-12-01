from pai_mcp import server as m
import pytest

def test_owner_soul_fixed_scope_and_route(monkeypatch):
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":["context:read"]})
    with pytest.raises(PermissionError):m.read_owner_soul()
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":["context:read","terminal:execute"]})
    monkeypatch.setattr(m,"submit_task",lambda n,o,p:(n,o,p))
    n,o,p=m.read_owner_soul()
    assert (n,o)==("pi5","exec")
    assert p["argv"][:2]==["python3","-c"]
    assert ".hermes-pi/SOUL.md" in p["argv"][2]
    assert "O_NOFOLLOW" in p["argv"][2]
    assert "read_owner_soul" in m.BRAIN_INSTRUCTIONS
