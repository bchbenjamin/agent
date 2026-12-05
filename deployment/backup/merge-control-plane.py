#!/usr/bin/env python3
"""Build an Oracle control-plane candidate from quiescent, protected snapshots."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import os
from pathlib import Path
import runpy
import sqlite3
import sys

snapshot = runpy.run_path(str(Path(__file__).with_name("control-plane-snapshot.py")))
TABLES = ("clients", "tokens", "nodes", "tasks", "context_documents")
BUSY = ("queued", "running", "approval_required", "maintenance_queued")


def column_names(db, table):
    return tuple(row[1] for row in db.execute(f"PRAGMA table_info({table})"))


def validate(db):
    snapshot["validate"](db, quiescent=True)
    if db.execute("SELECT 1 FROM tasks WHERE status IN (?,?,?,?)", BUSY).fetchone():
        raise ValueError("Drain or reconcile active tasks before producing the candidate")


def check_schema(oracle, pi):
    required = {*TABLES, "audit_events", "sqlite_sequence"}
    for db in (oracle, pi):
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables != required:
            raise ValueError("Unrecognized snapshot tables; review their migration explicitly")
    for table in (*TABLES, "audit_events"):
        if column_names(oracle, table) != column_names(pi, table):
            raise ValueError(f"Snapshot schemas differ in {table}")


def compare(oracle, pi):
    additions, collisions = {}, Counter()
    for table in TABLES:
        key = column_names(oracle, table)[0]
        records = {row[0]: row for row in oracle.execute(f"SELECT * FROM {table}")}
        additions[table] = []
        for row in pi.execute(f"SELECT * FROM {table} ORDER BY {key}"):
            existing = records.get(row[0])
            if existing is None:
                additions[table].append(row)
            elif existing != row:
                collisions[table] += 1
    return additions, collisions


def merge(oracle_path, pi_path, output):
    if output.parent.stat().st_mode & 0o077:
        raise ValueError("Output directory must be private")
    if output.exists() or output.is_symlink():
        raise ValueError("Refusing to replace a database")
    with (
        closing(snapshot["connect_readonly"](oracle_path)) as oracle,
        closing(snapshot["connect_readonly"](pi_path)) as pi,
    ):
        for db in (oracle, pi):
            db.execute("BEGIN")
            validate(db)
        check_schema(oracle, pi)
        additions, collisions = compare(oracle, pi)
        if collisions:
            summary = ", ".join(f"{table}={count}" for table, count in sorted(collisions.items()))
            raise ValueError(f"Conflicting record identities require explicit resolution: {summary}")

        fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            with closing(sqlite3.connect(output)) as candidate:
                candidate.execute("PRAGMA foreign_keys=ON")
                oracle.backup(candidate)
                with candidate:
                    for table, rows in additions.items():
                        if rows:
                            slots = ",".join("?" for column in rows[0])
                            candidate.executemany(f"INSERT INTO {table} VALUES ({slots})", rows)
                    # Preserve the independent Pi chain exactly, including sequence
                    # numbers and hashes. Oracle remains the active append chain.
                    candidate.execute("CREATE TABLE imported_pi_audit AS SELECT * FROM audit_events WHERE 0")
                    audit = tuple(pi.execute("SELECT * FROM audit_events ORDER BY seq"))
                    columns = ",".join("?" for column in column_names(pi, "audit_events"))
                    candidate.executemany(f"INSERT INTO imported_pi_audit VALUES ({columns})", audit)
                    validate(candidate)
                    archived = tuple(candidate.execute("SELECT * FROM imported_pi_audit ORDER BY seq"))
                    if archived != audit:
                        raise ValueError("Imported Pi audit chain differs from verified snapshot")
        except BaseException:
            output.unlink(missing_ok=True)
            raise
    return {**{table: len(rows) for table, rows in additions.items()}, "imported_pi_audit": len(audit)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("pi", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        print(merge(args.oracle, args.pi, args.candidate))
    except (OSError, ValueError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
