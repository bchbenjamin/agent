import importlib.util
from pathlib import Path
import sqlite3
import pytest
from control_plane.storage import SQLiteStore

path = Path(__file__).resolve().parents[2] / "deployment/backup/control-plane-snapshot.py"
spec = importlib.util.spec_from_file_location("snapshot_helper", path)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)

def test_snapshot_preserves_context_and_client_identity(tmp_path):
    original = tmp_path / "original.sqlite3"
    copy = tmp_path / "copy.sqlite3"
    store = SQLiteStore(str(original))
    token = store.issue_token("migration-client", "external-brain", "owner", {"context:read"})
    doc = store.add_document("synthetic", "migration context", "test")
    assert helper.snapshot(original, copy, quiescent=True) == {}
    assert copy.stat().st_mode & 0o777 == 0o600
    restored = SQLiteStore(str(copy))
    assert restored.verify_token(token)["client_id"] == "migration-client"
    assert restored.get_document(doc)["body"] == "migration context"
    assert restored.verify_audit_chain()
    with pytest.raises(FileExistsError):
        helper.snapshot(original, copy)

def test_snapshot_rejects_incompatible_database(tmp_path):
    original = tmp_path / "wrong.sqlite3"
    with sqlite3.connect(original) as c:
        c.execute("CREATE TABLE unrelated (id INT)")
    copy = tmp_path / "copy.sqlite3"
    with pytest.raises(ValueError):
        helper.snapshot(original, copy)
    assert not copy.exists()

def test_migration_rejects_queued_tasks(tmp_path):
    store = SQLiteStore(str(tmp_path / "source.sqlite3"))
    store.create_task({"task_id":"task_test","target_node":"pi5","operation":"exec",
        "payload":{"argv":["hostname"]},"required_scope":"terminal:execute",
        "client_id":"test","user_identity":"owner","requires_approval":False})
    with pytest.raises(ValueError, match="outstanding tasks"):
        helper.snapshot(Path(store.path), tmp_path / "copy.sqlite3", quiescent=True)
    assert helper.snapshot(Path(store.path), tmp_path / "ordinary.sqlite3") == {"queued":1}

def test_snapshot_rejects_broken_audit_chain(tmp_path):
    original = tmp_path / "tampered.sqlite3"
    store = SQLiteStore(str(original))
    store.append_audit({"operation": "test", "result": "success"})
    with sqlite3.connect(original) as conn:
        conn.execute("UPDATE audit_events SET result='tampered' WHERE seq=1")
    with pytest.raises(ValueError, match="Audit-chain"):
        helper.snapshot(original, tmp_path / "rejected.sqlite3")
    assert not (tmp_path / "rejected.sqlite3").exists()

def test_verify_fresh_partial_recovery_with_credentials_and_audit(tmp_path):
    import subprocess
    import sys
    original = tmp_path / "partially-enrolled.sqlite3"
    store = SQLiteStore(str(original))
    token = store.issue_token("fresh-chatgpt", "external-brain", "owner", {"context:read", "nodes:read"})
    store.append_audit({"operation": "auth:verify", "result": "success"})
    # Same stdin script invocation used with the service identity in recovery.
    proc = subprocess.run([sys.executable, "-", "verify", str(original)],
                          input=path.read_text(), text=True, capture_output=True)
    assert proc.returncode == 0, proc.stderr
    assert "audit chain" in proc.stdout
    assert token not in proc.stdout + proc.stderr
    assert store.verify_token(token)["client_id"] == "fresh-chatgpt"

def test_verify_cli_reports_validation_failure_without_overwrite(tmp_path):
    import subprocess
    import sys
    original = tmp_path / "invalid.sqlite3"
    with sqlite3.connect(original) as conn:
        conn.execute("CREATE TABLE unrelated (id INTEGER)")
    before = original.read_bytes()
    proc = subprocess.run([sys.executable, str(path), "verify", str(original)],
                          text=True, capture_output=True)
    assert proc.returncode == 1
    assert "Not a Personal AI control-plane database" in proc.stderr
    assert original.read_bytes() == before
