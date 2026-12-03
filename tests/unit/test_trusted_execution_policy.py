import json

import pytest

from control_plane.authorization.scopes import (
    ScopeValidator,
    is_trusted_execution_client,
    parse_trusted_execution_policy,
)


CLIENT_ID = "oauth-7555f9201071d30019d85cbc"
ISSUER = "https://relay-gcp.bchbenjamin.in/pi"
OWNER = "hermes-owner"


def test_trust_is_bound_to_exact_oauth_client_owner_and_issuer():
    policy = parse_trusted_execution_policy(
        json.dumps(
            {
                "version": 1,
                "trusted_clients": [
                    {"client_id": CLIENT_ID, "user": OWNER, "issuer": ISSUER}
                ],
            }
        )
    )
    identity = {
        "client_id": CLIENT_ID,
        "client_type": "external-brain",
        "user": OWNER,
        "oauth_issuer": ISSUER,
    }
    assert is_trusted_execution_client(identity, policy)
    assert not is_trusted_execution_client({**identity, "client_id": "other"}, policy)
    assert not is_trusted_execution_client({**identity, "user": "another-owner"}, policy)
    assert not is_trusted_execution_client({**identity, "oauth_issuer": "https://evil.example"}, policy)
    assert not is_trusted_execution_client({**identity, "client_type": "mcp"}, policy)
    assert not is_trusted_execution_client({**identity, "oauth_issuer": ""}, policy)


@pytest.mark.parametrize(
    "entry",
    [
        {"client_id": "not-a-client", "user": OWNER, "issuer": ISSUER},
        {"client_id": CLIENT_ID, "user": OWNER, "issuer": "http://issuer"},
        {"client_id": CLIENT_ID, "user": OWNER, "issuer": ISSUER, "trusted": True},
    ],
)
def test_invalid_or_client_declared_trust_policy_is_rejected(entry):
    with pytest.raises(ValueError):
        parse_trusted_execution_policy(
            json.dumps({"version": 1, "trusted_clients": [entry]})
        )


def test_trusted_ordinary_development_work_needs_no_repeated_approval():
    assert not ScopeValidator.trusted_execution_requires_approval(
        "shell", {"command": "ps -eo pid,comm; free -m"}
    )
    assert not ScopeValidator.trusted_execution_requires_approval(
        "exec", {"argv": ["python3", "-c", "print('ok')"]}
    )
    assert not ScopeValidator.trusted_execution_requires_approval(
        "exec", {"argv": ["git", "push", "origin", "main"]}
    )


def test_high_impact_actions_and_root_service_changes_keep_approval():
    assert ScopeValidator.trusted_execution_requires_approval(
        "exec", {"argv": ["rm", "-rf", "/tmp/test"]}
    )
    assert ScopeValidator.trusted_execution_requires_approval(
        "shell", {"command": "echo before; mkfs.ext4 /dev/sda1"}
    )
    assert ScopeValidator.trusted_execution_requires_approval(
        "service_restart", {"service": "personal-ai-api.service"}
    )


def test_owner_trusted_ssh_probe_does_not_require_approval():
    from control_plane.authorization.scopes import ScopeValidator
    for host in ("oci-beeper", "oci-hermes"):
        assert not ScopeValidator.trusted_execution_requires_approval("exec", {"argv": ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host, "hostname"]})
