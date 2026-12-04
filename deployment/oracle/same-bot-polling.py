"""Native Telegram polling transport only. No approval credential or decision API.

The root-managed loopback service forwards actual Telegram updates. Preserve
PTB's response contract, including update IDs used for offset advancement.
"""
import json
import re

import httpx


async def poll_through_owner_relay(url, method, request_data=None, **kwargs):
    match = re.fullmatch(r"https://api\.telegram\.org/bot([0-9]+:[A-Za-z0-9_-]+)/getUpdates", url)
    if method != "POST" or not match:
        raise ValueError("Unexpected Telegram poll endpoint")
    params = {}
    for name, value in (request_data.json_parameters if request_data else {}).items():
        if name not in {"offset", "limit", "timeout", "allowed_updates"}:
            raise ValueError("Unexpected Telegram poll parameter")
        params[name] = json.loads(value)
    # The local request deliberately does not inherit proxy settings or
    # forward the user's bot credential to a third-party host.
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(75.0, connect=3.0)) as client:
            result = await client.post(
                "http://127.0.0.1:18085/getUpdates",
                headers={"Authorization": "Bearer " + match[1]},
                json=params,
            )
            return result.status_code, result.content
    except httpx.HTTPError:
        # Do not disclose a credential or request URL through exception logs.
        return 502, b'{"ok":false,"error_code":502,"description":"Owner polling relay unavailable"}'
