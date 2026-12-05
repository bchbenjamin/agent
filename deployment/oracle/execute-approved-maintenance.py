#!/usr/bin/env python3
"""Install a root-staged, independently approved control-plane release on Oracle."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import sqlite3
import stat
import subprocess
import tempfile
import time
from types import SimpleNamespace
import urllib.error
import urllib.request

from control_plane.audit.logger import AuditLogger
from control_plane.owner_maintenance import OPERATION, validate_request
from control_plane.storage import SQLiteStore, canonical_json, utcnow

ROOT = Path("/var/lib/coneale-maintenance")
API = Path("/opt/personal-ai")
AUTH = Path("/opt/hermes-auth")
UNITS = ("personal-ai-api.service", "personal-ai-mcp.service", "hermes-auth.service")
FILES = {
    str(API / name): API / name for name in (
        "control-plane/approval_policy.py", "control-plane/authorization/scopes.py",
        "control-plane/execution_placement.py", "control-plane/owner_maintenance.py",
        "control-plane/storage.py", "control-plane/task-router/router.py",
        "personal-ai-api/routes/nodes.py", "personal-ai-api/routes/tasks.py",
        "pai_mcp/server.py", "pai_mcp/adapter.py", "pai_mcp/instructions.py",
        "pai_mcp/capability_catalog.json",
    )
}
FILES.update({str(AUTH / "src" / name): AUTH / "src" / name for name in (
    "approval-bridge.js", "same-bot-relay.js", "interaction-ui.js", "policy.js", "server.js",
)})


def protected(path: Path, *, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if info.st_uid != 0 or info.st_mode & 0o022 or not expected(info.st_mode):
        raise ValueError("Unsafe release file or directory")
    return info


def command(*args):
    subprocess.run(args, check=True, timeout=45, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)


def health():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for unit in UNITS:
        command("/usr/bin/systemctl", "is-active", "--quiet", unit)
    for url, expected in (
        ("http://127.0.0.1:8000/health", 200),
        ("http://127.0.0.1:8765/mcp", 401),
        ("http://100.124.153.66:18083/health", 200),
    ):
        try:
            with opener.open(url, timeout=4) as result:
                actual = result.status
        except urllib.error.HTTPError as error:
            actual = error.code
            error.close()
        if actual != expected:
            raise RuntimeError("Control plane health probe failed")


def restart():
    for unit in UNITS:
        command("/usr/bin/systemctl", "restart", unit)
    for attempt in range(15):
        try:
            health()
            return
        except (OSError, RuntimeError, subprocess.SubprocessError):
            if attempt == 14:
                raise
            time.sleep(2)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, data, info):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".coneale-", delete=False) as temp:
        scratch = Path(temp.name)
        try:
            os.fchown(temp.fileno(), info.st_uid, info.st_gid)
            os.fchmod(temp.fileno(), stat.S_IMODE(info.st_mode))
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(scratch, path)
            sync_dir(path.parent)
        finally:
            scratch.unlink(missing_ok=True)


def reviewed_files(release, digest):
    directory = ROOT / "releases" / release
    for parent in (directory.parent, directory):
        protected(parent, directory=True)
    manifest = directory / "manifest.json"
    protected(manifest)
    raw_manifest = manifest.read_bytes()
    if hashlib.sha256(raw_manifest).hexdigest() != digest:
        raise ValueError("Release manifest checksum differs from approval")
    review = json.loads(raw_manifest)
    if review.get("release") != release or not isinstance(review.get("files"), dict):
        raise ValueError("Release manifest does not match approval")
    if not review["files"] or not review["files"].keys() <= FILES.keys():
        raise ValueError("Release contains an unsupported destination")
    result = {}
    for index, name in enumerate(sorted(review["files"])):
        artifact = directory / f"{index}.artifact"
        if protected(artifact).st_size > 4 * 1024 * 1024:
            raise ValueError("Artifact is too large")
        data = artifact.read_bytes()
        if hashlib.sha256(data).hexdigest() != review["files"][name]:
            raise ValueError("Release artifact checksum mismatch")
        result[FILES[name]] = data
    return result


def install(store, task, run, audit):
    payload = validate_request(task["target_node"], task["payload"])
    upgrades = reviewed_files(payload["release"], payload["artifact_sha256"])
    health()
    run.mkdir(mode=0o700)
    backups = []
    for index, path in enumerate(upgrades):
        info = protected(path)
        backup = run / f"{index}.original"
        with backup.open("xb") as file:
            file.write(path.read_bytes())
            file.flush()
            os.fsync(file.fileno())
        backups.append({"path": str(path), "uid": info.st_uid, "gid": info.st_gid,
                        "mode": stat.S_IMODE(info.st_mode)})
    snapshot = run / "control-plane.sqlite3"
    command("/usr/bin/install", "-o", "root", "-g", "root", "-m", "0600", "/dev/null", str(snapshot))
    with sqlite3.connect(snapshot) as dst:
        with sqlite3.connect(Path(store.path).as_uri() + "?mode=ro", uri=True) as src:
            src.backup(dst)
        if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise RuntimeError("Protected SQLite backup failed verification")
    journal = run / "rollback.json"
    with journal.open("x") as file:
        json.dump(backups, file)
        file.flush()
        os.fsync(file.fileno())
    sync_dir(run)
    sync_dir(run.parent)
    audit("backup_verified", task)
    for path, data in upgrades.items():
        replace(path, data, protected(path))
    restart()
    audit("post_deployment_healthy", task)


def rollback(run):
    journal = run / "rollback.json"
    if not journal.is_file():
        return False
    for index, entry in enumerate(json.loads(journal.read_text())):
        path = FILES[entry["path"]]
        replace(path, (run / f"{index}.original").read_bytes(), SimpleNamespace(
            st_uid=entry["uid"], st_gid=entry["gid"], st_mode=entry["mode"],
        ))
    restart()
    return True


class MaintenanceStore(SQLiteStore):
    def __init__(self, path, uid):
        self.path = path
        self.uid = uid

    @contextmanager
    def connect(self):
        os.seteuid(self.uid)
        try:
            with super().connect() as connection:
                yield connection
        finally:
            os.seteuid(0)


def main():
    os.umask(0o077)
    if os.geteuid() != 0 or os.uname().nodename.split(".")[0] != "hermes-network-vnic":
        raise SystemExit("Run maintenance on the Oracle controller as root")
    protected(ROOT, directory=True)
    jobs = ROOT / "jobs"
    jobs.mkdir(mode=0o700, exist_ok=True)
    protected(jobs, directory=True)
    # Use the existing path but avoid invoking SQLiteStore.__init__ as root.
    store = MaintenanceStore(os.environ["PAI_DB_PATH"], pwd.getpwnam("pai-api").pw_uid)
    logger = AuditLogger(store=store)

    def audit(phase, task):
        logger.log("coneale-maintenance", "system", "oracle", OPERATION,
                   task["task_id"], "telegram_approved", phase, None,
                   {"release": task["payload"].get("release")})

    with (ROOT / "executor.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM tasks WHERE operation=? AND approved=1 AND "
                "status IN ('maintenance_queued','running') ORDER BY status='running' DESC,created_at LIMIT 1",
                (OPERATION,),
            ).fetchone()
            if row is None:
                return
            task = store._task_dict(row)
            task_id = task["task_id"]
            if not re.fullmatch(r"task_[a-f0-9]{24}", task_id):
                raise ValueError("Invalid task identifier")
            now = utcnow()
            db.execute("UPDATE tasks SET status='running',updated_at=?,claimed_at=? WHERE task_id=?",
                       (now, now, task_id))
            db.commit()
        run = jobs / task_id
        status, code, result = "failed", 1, "Deployment ended before activation."
        try:
            if task["status"] == "running":
                raise RuntimeError("Interrupted deployment")
            audit("started", task)
            install(store, task, run, audit)
            status, code, result = "completed", 0, "Pre- and post-deployment health checks passed."
        except Exception:
            try:
                if rollback(run):
                    result = "Deployment failed. Release files restored and rollback health checks passed."
                    audit("rollback_healthy", task)
            except Exception:
                result = "Deployment failed and rollback could not be verified."
                audit("rollback_failed", task)
        audit(status, task)
        with store.connect() as db:
            now = utcnow()
            db.execute(
                "UPDATE tasks SET status=?,result_json=?,error=?,updated_at=?,completed_at=? "
                "WHERE task_id=? AND status='running'",
                (status, canonical_json({"returncode": code, "verification": result}),
                 None if code == 0 else result, now, now, task_id),
            )


if __name__ == "__main__":
    main()
