import json
from pathlib import Path
import pytest
from pai_mcp import server as m

ROOT = Path(__file__).resolve().parents[2]

def test_catalog_is_documented_and_unique():
    rows = json.loads((ROOT/"pai_mcp/capability_catalog.json").read_text())["capabilities"]
    assert len({r["id"] for r in rows}) == len(rows)
    assert all((ROOT/r["doc"]).is_file() for r in rows)

def test_catalog_scope_filter(monkeypatch):
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":["context:read"]})
    ids = {r["id"] for r in m.list_shared_capabilities()["capabilities"]}
    assert "unslop-anything" in ids and "beeper" not in ids

def test_skill_read_pagination_and_traversal(monkeypatch):
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":["context:read"]})
    a=m.read_shared_skill("unslop-anything",limit=100)
    assert len(a["text"])==100 and a["next_offset"]==100
    b=m.read_shared_skill("unslop-anything","reference/web.md")
    assert b["text"]
    with pytest.raises(ValueError):
        m.read_shared_skill("unslop-anything","../../server.py")

def test_skill_scope(monkeypatch):
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":[]})
    with pytest.raises(PermissionError):
        m.read_shared_skill("unslop-anything")
