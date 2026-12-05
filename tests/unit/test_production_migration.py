from contextlib import closing
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3

import pytest

from control_plane.storage import SQLiteStore

ROOT = Path(__file__).resolve().parents[2]


def test_merge_preserves_both_independent_audit_chains(tmp_path):
    module = runpy.run_path(str(ROOT / "deployment/backup/merge-control-plane.py"))
    oracle = tmp_path / "oracle.db"
    pi = tmp_path / "pi.db"
    for path, name in ((oracle, "oracle"), (pi, "pi")):
        store = SQLiteStore(str(path))
        store.issue_token(name, "external-brain", "owner", {"nodes:read"})
        store.append_audit({"operation": "fixture", "target_resource": name})
    candidate = tmp_path / "candidate.db"
    counts = module["merge"](oracle, pi, candidate)
    assert counts["clients"] == counts["tokens"] == counts["imported_pi_audit"] == 1
    with (
        closing(sqlite3.connect(candidate)) as result,
        closing(sqlite3.connect(pi)) as original,
    ):
        assert result.execute("SELECT * FROM imported_pi_audit").fetchall() == (
            original.execute("SELECT * FROM audit_events").fetchall()
        )
        assert module["snapshot"]["verify_audit_chain"](result)
    with pytest.raises(ValueError, match="refusing|Refusing"):
        module["merge"](oracle, pi, candidate)


def test_merge_stops_on_conflicting_client_identity(tmp_path):
    module = runpy.run_path(str(ROOT / "deployment/backup/merge-control-plane.py"))
    oracle = tmp_path / "oracle.db"
    pi = tmp_path / "pi.db"
    for path, identity in ((oracle, "owner"), (pi, "other")):
        SQLiteStore(str(path)).issue_token("same", "external-brain", identity, {"nodes:read"})
    output = tmp_path / "candidate.db"
    with pytest.raises(ValueError, match="clients=1"):
        module["merge"](oracle, pi, output)
    assert not output.exists()


def test_artifact_manifest_and_each_file_are_pinned(tmp_path, monkeypatch):
    module = runpy.run_path(str(ROOT / "deployment/oracle/execute-approved-maintenance.py"))
    reviewed_files = module["reviewed_files"]
    monkeypatch.setitem(reviewed_files.__globals__, "ROOT", tmp_path)
    monkeypatch.setitem(reviewed_files.__globals__, "protected", lambda path, **_: path.stat())
    target = Path("/opt/personal-ai/pai_mcp/server.py")
    release = "a" * 40
    folder = tmp_path / "releases" / release
    folder.mkdir(parents=True)
    artifact = folder / "0.artifact"
    artifact.write_bytes(b"reviewed")
    manifest = json.dumps({"release": release, "files": {
        str(target): hashlib.sha256(b"reviewed").hexdigest(),
    }}).encode()
    (folder / "manifest.json").write_bytes(manifest)
    digest = hashlib.sha256(manifest).hexdigest()
    assert reviewed_files(release, digest) == {target: b"reviewed"}
    with pytest.raises(ValueError, match="manifest checksum"):
        reviewed_files(release, "b" * 64)
    artifact.write_bytes(b"modified")
    with pytest.raises(ValueError, match="artifact checksum"):
        reviewed_files(release, digest)


def test_failed_activation_restores_original_artifact(tmp_path, monkeypatch):
    module = runpy.run_path(str(ROOT / "deployment/oracle/execute-approved-maintenance.py"))
    install = module["install"]
    rollback = module["rollback"]
    target = tmp_path / "server.py"
    target.write_bytes(b"previous")
    store = SQLiteStore(str(tmp_path / "active.db"))
    token = store.issue_token("preserved", "external-brain", "owner", {"nodes:read"})
    run = tmp_path / "operation"
    phases = []
    attempts = iter((False, True))

    def restart():
        if not next(attempts):
            raise RuntimeError("Fixture failed health check")

    for name, value in {
        "FILES": {str(target): target},
        "protected": lambda path, **_: path.stat(),
        "reviewed_files": lambda *args: {target: b"candidate"},
        "health": lambda: None,
        "command": lambda *args: Path(args[-1]).touch(mode=0o600),
        "restart": restart,
    }.items():
        monkeypatch.setitem(install.__globals__, name, value)

    task = {"target_node": "oracle", "payload": {
        "action": "deploy_hermes_control_plane", "release": "a" * 40, "artifact_sha256": "b" * 64,
    }}
    with pytest.raises(RuntimeError, match="Fixture failed"):
        install(store, task, run, lambda phase, task: phases.append(phase))
    assert phases == ["backup_verified"]
    assert target.read_bytes() == b"candidate"
    assert rollback(run)
    assert target.read_bytes() == b"previous"
    assert store.verify_token(token)["client_id"] == "preserved"
