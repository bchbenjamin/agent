#!/usr/bin/env python3
"""Bounded transport readiness checks; never send a real credential."""
import argparse
import subprocess
import time

LOCAL = "http://127.0.0.1:8765/mcp"
PUBLIC = "https://ai.bchbenjamin.in/_ingress/http/mcp/mcp"
TRANSIENT = {"000", "502", "503", "504"}

def probe(endpoint, invalid, timeout):
    args = ["curl", "--noproxy", "*", "--silent", "--show-error",
            "--max-time", str(timeout), "--output", "/dev/null",
            "--write-out", "%{http_code}"]
    if invalid:
        args += ["-H", "Authorization: Bearer invalid-readiness-probe"]
    result = subprocess.run(args + [endpoint], capture_output=True, text=True,
                            timeout=timeout+2, check=False)
    return result.stdout.strip() or "000", result.returncode

def wait_for_rejection(endpoint, invalid, wait=60):
    label = "invalid bearer" if invalid else "missing bearer"
    deadline = time.monotonic() + wait
    while True:
        remaining = deadline - time.monotonic()
        timeout = max(1, min(8, int(remaining)))
        try:
            code, rc = probe(endpoint, invalid, timeout)
        except subprocess.TimeoutExpired:
            code, rc = "000", 28
        if code == "401" and rc == 0:
            print(f"PASS {endpoint} ({label}): HTTP 401", flush=True)
            return True
        # Unexpected success or policy denial is not a startup delay.
        if (code not in TRANSIENT or time.monotonic() >= deadline):
            print(f"FAIL {endpoint} ({label}): HTTP {code}, curl exit {rc}", flush=True)
            return False
        print(f"Waiting for {endpoint} ({label}): HTTP {code}, curl exit {rc}", flush=True)
        time.sleep(min(2, max(0, deadline-time.monotonic())))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-only", action="store_true")
    args = parser.parse_args()
    for endpoint in ([LOCAL] if args.local_only else [LOCAL, PUBLIC]):
        for invalid in (False, True):
            if not wait_for_rejection(endpoint, invalid):
                return 1
    print("Transport rejection checks passed; authenticated discovery still required.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
