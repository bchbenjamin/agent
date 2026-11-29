#!/usr/bin/env python3
"""Persistent vnStat monitor with a narrowly scoped nftables egress brake."""

from __future__ import annotations

import json
import errno
import os
import re
import socket
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

INTERFACE = "ens4"
TABLE = "device_access_guard"
CHAIN = "output"
TEST_TABLE = "device_access_guard_test"
STATE_PATH = Path("/var/lib/device-access/egress-guard.json")
MIB = 1024 * 1024
DEFAULT_WARNING = 500 * MIB
DEFAULT_CRITICAL = 700 * MIB


def threshold_state(tx_bytes: int, warning: int, critical: int) -> tuple[bool, bool]:
    if tx_bytes < 0 or warning <= 0 or critical <= warning:
        raise ValueError("invalid egress byte counts or thresholds")
    return tx_bytes >= warning, tx_bytes >= critical


def read_vnstat() -> tuple[str, int]:
    result = subprocess.run(
        ["vnstat", "--json", "-i", INTERFACE],
        check=True,
        text=True,
        capture_output=True,
        timeout=10,
    )
    data = json.loads(result.stdout)
    interface = next(
        item for item in data["interfaces"] if item.get("name") == INTERFACE
    )
    now = datetime.now(timezone.utc)
    current = next(
        (
            item
            for item in interface["traffic"]["month"]
            if item["date"]["year"] == now.year
            and item["date"]["month"] == now.month
        ),
        None,
    )
    if current is None:
        return now.strftime("%Y-%m"), 0
    return now.strftime("%Y-%m"), int(current["tx"])


def _nft(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["nft", *args], text=True, capture_output=True, timeout=10, check=check
    )


def _ensure_chain() -> None:
    if _nft("list", "table", "inet", TABLE, check=False).returncode:
        _nft("add", "table", "inet", TABLE)
    if _nft("list", "chain", "inet", TABLE, CHAIN, check=False).returncode:
        _nft(
            "add",
            "chain",
            "inet",
            TABLE,
            CHAIN,
            "{ type filter hook output priority -10; policy accept; }",
        )


def apply_restriction(restricted: bool) -> None:
    _ensure_chain()
    current = _nft("-a", "list", "chain", "inet", TABLE, CHAIN).stdout
    already_restricted = 'comment "egress-budget-lockdown"' in current
    if restricted == already_restricted:
        return
    _nft("flush", "chain", "inet", TABLE, CHAIN)

    # Keep the control channel, cloud metadata, private VPC traffic and Tailscale
    # transport alive when ordinary Internet egress is paused.
    safe_rules = [
        ["oifname", "lo", "accept"],
        ["oifname", INTERFACE, "meta", "mark", "&", "0x00ff0000", "!=", "0", "accept"],
        ["ip", "daddr", "169.254.0.0/16", "accept"],
        ["ip", "daddr", "10.0.0.0/8", "accept"],
        ["ip", "daddr", "172.16.0.0/12", "accept"],
        ["ip", "daddr", "192.168.0.0/16", "accept"],
        ["ip6", "daddr", "fd00::/8", "accept"],
        ["ip6", "daddr", "fe80::/10", "accept"],
        ["ip", "daddr", "35.235.240.0/20", "tcp", "sport", "22", "ct", "direction", "reply", "accept"],
    ]
    for rule in safe_rules:
        _nft("add", "rule", "inet", TABLE, CHAIN, *rule)
    if restricted:
        _nft(
            "add", "rule", "inet", TABLE, CHAIN, "oifname", INTERFACE,
            "limit", "rate", "2/minute", "log", "prefix",
            '"DEVICE_ACCESS_EGRESS_LIMIT "', "comment", '"egress-budget-log"',
        )
        _nft(
            "add", "rule", "inet", TABLE, CHAIN, "oifname", INTERFACE,
            "counter", "drop", "comment", '"egress-budget-lockdown"',
        )


def self_test() -> int:
    """Verify an nftables drop against an RFC 5737 test address only."""
    if _nft("list", "table", "inet", TEST_TABLE, check=False).returncode == 0:
        _nft("delete", "table", "inet", TEST_TABLE)
    try:
        _nft("add", "table", "inet", TEST_TABLE)
        _nft(
            "add", "chain", "inet", TEST_TABLE, "output",
            "{ type filter hook output priority -20; policy accept; }",
        )
        _nft(
            "add", "rule", "inet", TEST_TABLE, "output",
            "oifname", INTERFACE, "ip", "daddr", "192.0.2.247",
            "counter", "drop",
        )
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.sendto(b"nft-egress-guard-self-test", ("192.0.2.247", 9))
        except OSError as exc:
            # A host firewall may report an immediate REJECT as EPERM. The nft
            # counter below is authoritative for whether this test table dropped it.
            if exc.errno not in {errno.EPERM, errno.ENETUNREACH, errno.EHOSTUNREACH}:
                raise
        finally:
            probe.close()
        result = _nft("list", "chain", "inet", TEST_TABLE, "output")
        match = re.search(r"counter packets (\d+)", result.stdout)
        if not match or int(match.group(1)) < 1:
            print("nftables self-test did not observe a dropped test packet.", file=sys.stderr)
            return 1
        print("PASS: nftables dropped a test-net packet on ens4; no Internet traffic was generated.")
        return 0
    finally:
        _nft("delete", "table", "inet", TEST_TABLE, check=False)


def _load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text())
    except FileNotFoundError:
        return {}


def _save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".egress-guard-", dir=STATE_PATH.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, STATE_PATH)
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def main() -> int:
    if os.geteuid() != 0:
        print("Run through the root-owned systemd unit.", file=sys.stderr)
        return 2
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        return self_test()
    warning = int(os.environ.get("EGRESS_WARN_BYTES", DEFAULT_WARNING))
    critical = int(os.environ.get("EGRESS_CRITICAL_BYTES", DEFAULT_CRITICAL))
    previous = _load_state()
    try:
        month, tx_bytes = read_vnstat()
        same_month = previous.get("month") == month
        if same_month:
            tx_bytes = max(tx_bytes, int(previous.get("max_tx_bytes", 0)))
        warn, critical_reached = threshold_state(tx_bytes, warning, critical)
        state = {
            "month": month,
            "max_tx_bytes": tx_bytes,
            "warning_logged": (bool(previous.get("warning_logged")) if same_month else False) or warn,
            "restricted": critical_reached,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        apply_restriction(critical_reached)
        if warn and not (same_month and previous.get("warning_logged")):
            print(f"WARNING: {INTERFACE} monthly egress reached {tx_bytes} bytes (warning threshold {warning}).")
        if critical_reached and not (same_month and previous.get("restricted")):
            print(f"CRITICAL: {INTERFACE} monthly egress reached {tx_bytes} bytes; ordinary Internet egress restricted. Tailscale, IAP SSH replies, metadata and private VPC traffic remain allowed.")
        if previous.get("restricted") and not critical_reached:
            print(f"RECOVERY: egress restriction cleared for month {month}; measured egress {tx_bytes} bytes.")
        print(f"ens4 {month} tx={tx_bytes} bytes warning={warning} critical={critical} restricted={critical_reached}")
    except Exception as exc:
        # A missing or invalid counter is not evidence that usage is below budget.
        apply_restriction(True)
        state = {
            "month": datetime.now(timezone.utc).strftime("%Y-%m"),
            "max_tx_bytes": int(previous.get("max_tx_bytes", 0)),
            "warning_logged": bool(previous.get("warning_logged")),
            "restricted": True,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "reason": "vnstat counter unavailable",
        }
        _save_state(state)
        print(f"CRITICAL: vnStat counter unavailable; ordinary Internet egress restricted ({type(exc).__name__}).")
        return 1
    _save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
