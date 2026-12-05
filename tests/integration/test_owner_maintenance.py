from fastapi.testclient import TestClient
import pytest

def test_owner_maintenance_is_review_not_worker_execution(tmp_path,monkeypatch):
    from control_plane.storage import get_store
    from personal_ai_api.auth import middleware
    from personal_ai_api.server.app import app
    monkeypatch.setenv("PAI_DB_PATH",str(tmp_path/"owner-maintenance.sqlite3"))
    monkeypatch.setenv("PAI_BOOTSTRAP_TOKEN","fixture-admin")
    monkeypatch.setenv("PAI_OWNER_APPROVAL_URL","https://example.test/pi/auth/approvals")
    store=get_store()
    monkeypatch.setattr(middleware.token_manager,"store",store)
    token=store.issue_token("fixture-deployer","external-brain","owner",{"deploy:execute"})
    denied=store.issue_token("fixture-reader","external-brain","owner",{"nodes:read"})
    hdr={"Authorization":"Bearer "+token}
    admin={"Authorization":"Bearer fixture-admin"}
    request={"target_node":"oracle","operation":"owner_maintenance","payload":{"action":"deploy_hermes_control_plane","release":"a"*40}}
    with TestClient(app) as c:
        assert c.post("/v1/tasks",headers={"Authorization":"Bearer "+denied},json=request).status_code==403
        for bad in ({**request,"target_node":"pi5"},{**request,"payload":{**request["payload"],"command":"hostname"}},{**request,"payload":{**request["payload"],"release":"main"}}):
            assert c.post("/v1/tasks",headers=hdr,json=bad).status_code==400
        r=c.post("/v1/tasks",headers=hdr,json=request)
        assert r.status_code==202,r.text
        task=r.json(); tid=task["task_id"]
        assert task["status"]=="approval_required" and tid in task["owner_approval_url"]
        assert task["approval_reason"] and task["approval_consequences"] and task["approval_expires_at"]
        assert c.post(f"/v1/tasks/{tid}/approve",headers=hdr).status_code==403
        approval_client=store.issue_token("owner-approval-bridge-test","admin","owner",{"tasks:approve"})
        approval={"Authorization":"Bearer "+approval_client}
        assert c.get(f"/v1/tasks/{tid}/approval-status",headers=hdr).status_code==403
        assert c.get(f"/v1/tasks/{tid}/approval-status",headers=approval).json()["status"]=="approval_required"
        assert c.post(f"/v1/tasks/{tid}/approve",headers=admin).json()["status"]=="owner_action_required"
        assert c.get(f"/v1/tasks/{tid}/approval-status",headers=approval).json()["approved"] is True
        assert store.claim_next_task("oracle") is None
        assert store.claim_next_task("pi5") is None
        assert c.get(f"/v1/tasks/{tid}",headers=hdr).json()["owner_action_required"]
        assert c.post(f"/v1/tasks/{tid}/cancel",headers=admin).json()["status"]=="cancelled"
        assert store.verify_audit_chain()

def test_mcp_only_forwards_bounded_maintenance(monkeypatch):
    from pai_mcp import server as m
    calls=[]
    monkeypatch.setattr(m,"_api",lambda *a,**k: calls.append(a) or {"status":"approval_required"})
    payload={"action":"deploy_hermes_control_plane","release":"a"*40}
    assert m.submit_task("oracle","owner_maintenance",payload)["status"]=="approval_required"
    with pytest.raises(ValueError): m.submit_task("pi5","owner_maintenance",payload)
    with pytest.raises(PermissionError): m.submit_task("oracle","exec",{"argv":["hostname"]})
    assert len(calls)==1


def test_only_telegram_bridge_can_queue_pinned_production_deployment(tmp_path, monkeypatch):
    from control_plane.storage import get_store
    from personal_ai_api.auth import middleware
    from personal_ai_api.server.app import app

    monkeypatch.setenv("PAI_DB_PATH", str(tmp_path / "control-plane.sqlite3"))
    monkeypatch.setenv("PAI_BOOTSTRAP_TOKEN", "fixture-admin")
    monkeypatch.setenv("PAI_TELEGRAM_APPROVALS", "1")
    monkeypatch.setenv("PAI_OWNER_APPROVAL_URL", "https://example.test/approvals")
    monkeypatch.setenv("PAI_MAINTENANCE_EXECUTOR", "1")
    store = get_store()
    monkeypatch.setattr(middleware.token_manager, "store", store)
    request_token = store.issue_token("deployer", "external-brain", "owner", {"deploy:execute"})
    bridge_token = store.issue_token("owner-approval-bridge-test", "admin", "owner", {"tasks:approve"})
    request = {"target_node": "oracle", "operation": "owner_maintenance", "payload": {
        "action": "deploy_hermes_control_plane", "release": "a" * 40, "artifact_sha256": "b" * 64,
    }}
    with TestClient(app) as client:
        request_headers = {"Authorization": "Bearer " + request_token}
        bridge_headers = {"Authorization": "Bearer " + bridge_token}
        task = client.post("/v1/tasks", headers=request_headers, json=request).json()
        assert "owner_approval_url" not in task and "Telegram" in task["approval_message"]
        path = f"/v1/tasks/{task['task_id']}/approve-telegram"
        assert client.post(path, headers=request_headers).status_code == 403
        assert client.post(path, headers={"Authorization": "Bearer fixture-admin"}).status_code == 403
        assert client.post(path, headers=bridge_headers).json()["status"] == "maintenance_queued"
        assert client.post(path, headers=bridge_headers).status_code == 409
        assert store.claim_next_task("oracle") is None
        assert store.claim_next_task("pi5") is None

        second = client.post("/v1/tasks", headers=request_headers, json=request).json()
        path = f"/v1/tasks/{second['task_id']}/approve"
        assert client.post(path, headers=bridge_headers).json()["status"] == "owner_action_required"
        assert store.verify_audit_chain()
