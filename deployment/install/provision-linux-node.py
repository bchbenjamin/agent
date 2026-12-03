"""Local owner-only provisioning; enrollment endpoint stays disabled."""
import argparse
import os
import re
import secrets
import sys
from pathlib import Path

from control_plane.audit.logger import AuditLogger
from control_plane.storage import SQLiteStore, canonical_json, utcnow


def provision(store, node_id, hostname, architecture, ram_mb, tailscale_ip, operating_system="linux"):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", node_id):
        raise ValueError("Invalid node ID")
    token = "pai_node_" + secrets.token_urlsafe(40)
    with store.connect() as db:
        # INSERT (not upsert): never replace an existing node's credential.
        db.execute(
            """INSERT INTO nodes(node_id,hostname,architecture,ram_mb,tier,
               capabilities_json,tailscale_ip,node_token_hash,registered_at,last_seen,metadata_json)
               VALUES(?,?,?,?,?,?,?,?,?,NULL,?)""",
            (node_id, hostname, architecture, ram_mb, "worker",
             canonical_json(["terminal", "windows", "interactive-session", "desktop-qa"] if operating_system == "windows" else ["terminal", "systemd", "context"]), tailscale_ip,
             store.token_hash(token), utcnow(), "{}"),
        )
    AuditLogger(store=store).log("local-owner", "hermes-owner", node_id,
        "nodes:provision", node_id, "owner_local", "success")
    return token


def main():
    p = argparse.ArgumentParser()
    p.add_argument("node_id")
    p.add_argument("--hostname", required=True)
    p.add_argument("--os", choices=["linux", "windows"], default="linux")
    p.add_argument("--architecture", default="x86_64")
    p.add_argument("--ram-mb", type=int, default=0)
    p.add_argument("--tailscale-ip", required=True)
    args = p.parse_args()
    import ipaddress
    if ipaddress.ip_address(args.tailscale_ip) not in ipaddress.ip_network("100.64.0.0/10"):
        p.error("Expected a Tailscale IPv4 address")
    path = os.environ.get("PAI_DB_PATH")
    if not path or not Path(path).is_file():
        p.error("Existing control-plane database required")
    if not sys.stdout.isatty():
        p.error("Run locally in a terminal; do not log or redirect the credential")
    if args.ram_mb < 0 or args.ram_mb > 1048576:
        p.error("Invalid RAM size")
    token = provision(SQLiteStore(path), args.node_id, args.hostname,
                      args.architecture, args.ram_mb, args.tailscale_ip, args.os)
    print("Paste this node-specific credential into the worker installer locally. Do not paste it into chat.")
    print(token)


if __name__ == "__main__":
    main()
