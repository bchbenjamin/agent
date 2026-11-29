import importlib.util
import ipaddress
import socket
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "deployment"
    / "gcp"
    / "turso_relay"
    / "turso-tls-relay.py"
)
SPEC = importlib.util.spec_from_file_location("gcp_turso_tls_relay", MODULE_PATH)
assert SPEC and SPEC.loader
relay = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(relay)


def test_only_gcp_tailscale_peer_is_authorized():
    assert relay.peer_allowed("100.86.220.83")
    assert not relay.peer_allowed("100.73.46.31")
    assert not relay.peer_allowed("127.0.0.1")
    assert not relay.peer_allowed("not-an-ip")


def test_relay_upstream_is_fixed_to_turso_hostname():
    with pytest.raises(ValueError, match="fixed"):
        relay.public_addresses("example.com")


def test_non_public_upstream_dns_is_rejected(monkeypatch):
    result = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.4", 443))]
    monkeypatch.setattr(relay.socket, "getaddrinfo", lambda *args, **kwargs: result)
    with pytest.raises(ValueError, match="non-public"):
        relay.public_addresses()


def test_listener_is_tailnet_scoped_and_limits_connections():
    # Python does not classify Tailscale's CGNAT allocation as RFC1918 private.
    # Verify membership in the reserved carrier-grade NAT range explicitly.
    assert ipaddress.ip_address(relay.LISTEN_HOST) in ipaddress.ip_network("100.64.0.0/10")
    assert relay.LISTEN_PORT == 18443
    assert relay.MAX_CONNECTIONS <= 8
    assert relay.UPSTREAM_HOST == "aiida-bchbenjamin.aws-ap-south-1.turso.io"
