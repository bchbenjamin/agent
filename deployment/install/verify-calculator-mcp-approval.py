#!/usr/bin/env python3
"""Open the installed Calculator via public MCP and independent owner approval."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = "https://ai.bchbenjamin.in/_ingress/http/mcp/mcp"
API = "http://127.0.0.1:8000"


def tool_value(result) -> dict:
    if result.isError:
        raise RuntimeError("MCP tool call failed")
    if isinstance(result.structuredContent, dict):
        return result.structuredContent
    parts = [x.text for x in result.content if getattr(x, "type", None) == "text"]
    return json.loads(parts[0]) if len(parts) == 1 else {"content": parts}


async def run(external_token: str, admin_token_path: str) -> None:
    async with streamablehttp_client(
        URL, headers={"Authorization": f"Bearer {external_token}"}, timeout=90,
        sse_read_timeout=90,
        httpx_client_factory=lambda **kw: httpx.AsyncClient(**kw, trust_env=False),
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            identity = tool_value(await session.call_tool("client_capabilities", {}))
            scopes = set(identity.get("scopes", []))
            if identity.get("client_type") != "external-brain" or "terminal:execute" not in scopes or scopes & {"tasks:approve", "nodes:admin"}:
                raise RuntimeError("External client identity/scope check failed")
            argv = [
                "python3", "-c",
                "import os,subprocess; e=os.environ.copy(); e.update({'DISPLAY':':0','WAYLAND_DISPLAY':'wayland-0','XDG_RUNTIME_DIR':'/run/user/1000','DBUS_SESSION_BUS_ADDRESS':'unix:path=/run/user/1000/bus'}); subprocess.Popen(['/usr/bin/galculator'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=e,start_new_session=True)",
            ]
            created = tool_value(await session.call_tool("submit_task", {
                "node_id": "pi5", "operation": "exec", "payload": {"argv": argv, "timeout": 20}
            }))
            task_id = created.get("task_id")
            if created.get("status") != "approval_required" or not task_id:
                raise RuntimeError("Calculator request did not enter the approval queue")

            # Use a separate root-only owner credential. It is never sent to MCP.
            admin = Path(admin_token_path).read_text().strip()
            if not admin.startswith("pai_admin_"):
                raise RuntimeError("Owner approval credential is unavailable")
            async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
                identity_response = await client.get(API + "/v1/auth/me", headers={"Authorization": f"Bearer {admin}"})
                identity_response.raise_for_status()
                admin_identity = identity_response.json()
                if "tasks:approve" not in set(admin_identity.get("scopes", [])) or admin_identity.get("client_type") == "external-brain":
                    raise RuntimeError("Independent owner credential lacks the approval role")
                approval = await client.post(API + f"/v1/tasks/{task_id}/approve", headers={"Authorization": f"Bearer {admin}"})
                approval.raise_for_status()

            deadline = time.monotonic() + 75
            completed = None
            while time.monotonic() < deadline:
                completed = tool_value(await session.call_tool("get_task", {"task_id": task_id}))
                if completed.get("status") in {"completed", "failed"}:
                    break
                await asyncio.sleep(2)
            result = (completed or {}).get("result") or {}
            if completed.get("status") != "completed" or result.get("returncode") != 0:
                raise RuntimeError("Approved Calculator launch task did not complete")

    env = os.environ.copy()
    env.update({"DISPLAY": ":0", "XDG_RUNTIME_DIR": "/run/user/1000"})
    visible = subprocess.run(
        ["/usr/bin/xdotool", "search", "--onlyvisible", "--name", "(Galculator|Calculator)"],
        env=env, capture_output=True, text=True, timeout=8,
    )
    if visible.returncode != 0 or not visible.stdout.strip():
        raise RuntimeError("Task completed but Calculator is not visible on the desktop")
    print("PASS: public external MCP requested Calculator; separate owner credential approved it; Pi desktop window is visible; task result returned.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: verify-calculator-mcp-approval.py CHATGPT_TOKEN_FILE ADMIN_TOKEN_FILE")
    token_path = Path(sys.argv[1])
    if token_path.is_symlink() or not token_path.is_file() or token_path.stat().st_mode & 0o077:
        raise SystemExit("Unsafe or missing external client token file")
    asyncio.run(run(token_path.read_text().strip(), sys.argv[2]))
