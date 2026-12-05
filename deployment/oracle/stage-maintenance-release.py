#!/usr/bin/env python3
"""Register an independently reviewed checkout export on Oracle before requesting approval."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import sys
import tempfile

EXECUTOR = Path("/usr/local/lib/coneale/execute-approved-maintenance.py")


def main():
    os.umask(0o077)
    if os.geteuid() != 0 or len(sys.argv) != 4:
        raise SystemExit("Usage: stage-maintenance-release.py REVIEWED_EXPORT COMMIT SHA256SUMS")
    release = sys.argv[2]
    if not re.fullmatch(r"[a-f0-9]{40}", release):
        raise SystemExit("Expected full reviewed commit SHA")
    source = Path(sys.argv[1])
    reviewed = Path(sys.argv[3])
    sys.path.insert(0, "/opt/personal-ai")
    module = runpy.run_path(str(EXECUTOR))
    module["protected"](source, directory=True)
    module["protected"](reviewed)
    targets = {}
    for line in reviewed.read_text().splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  (/.+)", line)
        if not match or match[2] not in module["FILES"] or match[2] in targets:
            raise SystemExit("SHA256SUMS must specify one SHA-256 and allowlisted absolute destination per line")
        targets[match[2]] = match[1]
    if not targets:
        raise SystemExit("At least one reviewed destination is required")
    root = module["ROOT"] / "releases"
    module["protected"](root, directory=True)
    target = root / release
    if target.exists() or target.is_symlink():
        raise SystemExit("Release already registered")
    staging = Path(tempfile.mkdtemp(dir=root, prefix=".staging-"))
    try:
        for index, name in enumerate(sorted(targets)):
            if name.startswith("/opt/hermes-auth/src/"):
                artifact = source / "deployment/gcp/hermes_auth/src" / Path(name).name
            else:
                artifact = source / Path(name).relative_to("/opt/personal-ai")
            if module["protected"](artifact).st_size > 4 * 1024 * 1024:
                raise SystemExit("Artifact exceeds size limit")
            data = artifact.read_bytes()
            if hashlib.sha256(data).hexdigest() != targets[name]:
                raise SystemExit("Artifact differs from reviewed SHA-256")
            (staging / f"{index}.artifact").write_bytes(data)
        manifest = json.dumps({"release": release, "files": targets}, sort_keys=True).encode()
        (staging / "manifest.json").write_bytes(manifest)
        staging.rename(target)
        module["sync_dir"](root)
        print(json.dumps({"action": "deploy_hermes_control_plane", "release": release,
                          "artifact_sha256": hashlib.sha256(manifest).hexdigest()}))
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == "__main__":
    main()
