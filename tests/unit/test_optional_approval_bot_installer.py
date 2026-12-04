"""Exercise the optional installer preflight without root or network access."""
import os
from pathlib import Path
import subprocess

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "deployment/oracle/update-owner-controls.sh"


@pytest.mark.parametrize(
    "candidate,existing,verification_exit,enabled,expected",
    [
        ("", "", 1, False, ""),
        ("fixture-new", "", 1, False, ""),
        ("fixture-new", "", 0, True, "fixture-new\n"),
        ("", "fixture-existing", 1, False, "fixture-existing"),
        ("", "fixture-existing", 0, True, "fixture-existing"),
    ],
)
def test_optional_bot_failure_does_not_abort_core_install(
    tmp_path, candidate, existing, verification_exit, enabled, expected
):
    text = SCRIPT.read_text()
    start = text.index("# Validate the optional candidate before installing it.")
    end = text.index("# Dedicated non-external identity", start)
    preflight = text[start:end]
    token_file = tmp_path / "dedicated-token"
    if existing:
        token_file.write_text(existing)
    backup = tmp_path / "backup"
    backup.mkdir()
    # Stub only external verification and root-owned install, retaining the
    # actual Bash branching, temporary file handling and errexit behavior.
    harness = """
set -Eeuo pipefail
routine_bot_verified=0
routine_bot_token="$CANDIDATE"
routinebotfile="$TOKEN_FILE"
backup="$BACKUP"
botfile="$BACKUP/primary"
chat=123
python3() { cat >/dev/null; return "$VERIFY_EXIT"; }
install() { cp -- "${@: -2}"; }
trap 'echo "unexpected rollback"; exit 99' ERR
""" + preflight + '\nprintf "core-continues:%s\\n" "$routine_bot_verified"\n'
    result = subprocess.run(
        ["bash", "-c", harness],
        env={
            **os.environ,
            "CANDIDATE": candidate,
            "TOKEN_FILE": str(token_file),
            "BACKUP": str(backup),
            "VERIFY_EXIT": str(verification_exit),
        },
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"core-continues:{int(enabled)}" in result.stdout
    assert (token_file.read_text() if token_file.exists() else "") == expected
    assert not (backup / "new-routine-bot-token").exists()
    assert "unexpected rollback" not in result.stdout
