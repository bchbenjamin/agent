"""Read-only verification of the production Turso connection and ciphertexts."""
from __future__ import annotations

import os
import sys


def main() -> int:
    required = ("TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN", "GATEWAY_MASTER_KEY")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        print("Gateway preflight failed: required environment variables missing: " + ", ".join(missing), file=sys.stderr)
        return 2

    try:
        from app.security import decrypt_credential
        import libsql

        conn = libsql.connect(
            database=os.environ["TURSO_DATABASE_URL"],
            auth_token=os.environ["TURSO_AUTH_TOKEN"],
        )
        encrypted_count = 0
        provider_count = 0
        checks = (
            ("providers", "SELECT api_key FROM providers WHERE is_active=1"),
            ("deployment_keys", "SELECT api_key FROM deployment_keys WHERE is_active=1"),
            ("api_keys", "SELECT key_ciphertext FROM api_keys WHERE key_ciphertext IS NOT NULL"),
            ("tool_continuations", "SELECT metadata_ciphertext FROM tool_continuations"),
        )
        for table, query in checks:
            rows = conn.execute(query).fetchall()
            if table == "providers":
                provider_count = len(rows)
            for row in rows:
                value = row[0]
                if value and str(value).startswith("enc:"):
                    decrypt_credential(str(value))
                    encrypted_count += 1
        conn.close()
        if provider_count == 0:
            print("Gateway preflight failed: no active provider records were found", file=sys.stderr)
            return 3
        print(f"Gateway preflight passed: authenticated Turso connection; {provider_count} active providers; {encrypted_count} encrypted values decrypted")
        return 0
    except Exception as exc:
        print(f"Gateway preflight failed: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
