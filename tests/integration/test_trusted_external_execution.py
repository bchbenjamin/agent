"""Owner-trusted execution is server-derived and carried only in the task row."""

from fastapi.testclient import TestClient


def test_trusted_oauth_identity_executes_shell_without_approval_and_others_cannot(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PAI_DB_PATH", str(tmp_path / "trusted.sqlite3"))

    import personal_ai_api.auth.middleware as middleware
    import personal_ai_api.routes.tasks as task_routes
    from control_plane.storage import get_store
    from personal_ai_api.auth.middleware import get_current_client
    from personal_ai_api.server.app import app

    previous_store = middleware.token_manager.store
    store = get_store()
    middleware.token_manager.store = store
    store.register_node(
        {
            "node_id": "pi5",
            "hostname": "raspberrypi",
            "architecture": "aarch64",
            "ram_mb": 4096,
            "tier": "primary_worker",
            "capabilities": ["terminal"],
        },
        "node-token",
    )

    trusted_identity = {
        "client_id": "oauth-test-chatgpt",
        "client_type": "external-brain",
        "user": "hermes-owner",
        "oauth_issuer": "https://issuer.example/pi",
        "scopes": {"terminal:execute"},
    }
    untrusted_identity = {
        **trusted_identity,
        "client_id": "oauth-other-client",
    }
    active_identity = {"value": trusted_identity}
    monkeypatch.setattr(task_routes, "is_trusted_execution_client", lambda client: (
        client["client_id"] == trusted_identity["client_id"]
        and client.get("user") == "hermes-owner"
        and client.get("oauth_issuer") == "https://issuer.example/pi"
    ))
    app.dependency_overrides[get_current_client] = lambda: active_identity["value"]
    try:
        with TestClient(app) as client:
            trusted = client.post(
                "/v1/tasks",
                json={
                    "target_node": "pi5",
                    "operation": "shell",
                    "payload": {"command": "ps -eo pid,comm | head -n 2"},
                    # Caller-supplied flags have no effect on server trust.
                    "trusted_execution": False,
                },
            )
            assert trusted.status_code == 202
            assert trusted.json()["status"] == "queued"
            assert "trusted_execution" not in trusted.json()
            trusted_task_id = trusted.json()["task_id"]
            claimed = store.claim_next_task("pi5")
            assert claimed["task_id"] == trusted_task_id
            assert claimed["trusted_execution"] is True

            active_identity["value"] = untrusted_identity
            ordinary_client = client.post(
                "/v1/tasks",
                json={
                    "target_node": "pi5",
                    "operation": "shell",
                    "payload": {
                        "command": "printf unsafe",
                        "trusted_execution": True,
                    },
                },
            )
            assert ordinary_client.status_code == 202
            assert ordinary_client.json()["status"] == "approval_required"
            assert store.claim_next_task("pi5") is None
            assert store.verify_audit_chain()
    finally:
        app.dependency_overrides.pop(get_current_client, None)
        middleware.token_manager.store = previous_store
