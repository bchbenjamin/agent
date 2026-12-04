"""Patch only the reviewed native Telegram transport call site.

Reject an unknown upstream revision. This is a release installation helper,
not a way for an external MCP client to modify the production gateway.
"""
import hashlib
import sys
from pathlib import Path

EXPECTED_SHA = "b9ddd39526ece8f1fa5dd706d467dcb95d297ad558538e38b2f3854ac6122130"
OLD = """                result = await super().do_request(*args, **kwargs)
                adapter._observe_polling_request_result(self, generation, result)"""
NEW = """                # Owner approval relay: route only the getUpdates request.
                from plugins.platforms.telegram.owner_approval_transport import poll_through_owner_relay
                result = await poll_through_owner_relay(*args, **kwargs)
                adapter._observe_polling_request_result(self, generation, result)"""


def patch(raw: bytes) -> bytes:
    source = raw.decode("utf-8")
    if source.count(NEW) == 1 and OLD not in source:
        original = source.replace(NEW, OLD).encode("utf-8")
        if hashlib.sha256(original).hexdigest() == EXPECTED_SHA:
            return raw
    if hashlib.sha256(raw).hexdigest() != EXPECTED_SHA or source.count(OLD) != 1:
        raise ValueError("Native Telegram adapter differs from the reviewed upstream source")
    updated = source.replace(OLD, NEW)
    compile(updated, "adapter.py", "exec")
    return updated.encode("utf-8")


if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    output.write_bytes(patch(source.read_bytes()))
