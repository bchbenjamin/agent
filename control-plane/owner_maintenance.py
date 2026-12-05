"""Owner-approved production maintenance request contract."""
import re

OPERATION = "owner_maintenance"
TARGET = "oracle"
ACTION = "deploy_hermes_control_plane"
APPROVED_STATUS = "queued"

def validate_request(target, payload):
    if target != TARGET or not isinstance(payload, dict) or set(payload) != {"action", "release"}:
        raise ValueError("Use target oracle and exactly action and release")
    if payload["action"] != ACTION or not isinstance(payload["release"], str) or not re.fullmatch(r"[0-9a-f]{40}", payload["release"]):
        raise ValueError("Use deploy_hermes_control_plane and a full reviewed Git commit SHA")
    return payload

def owner_message(task):
    return ("Telegram approval authorizes only the exact reviewed Coneale control-plane release. "
            "The constrained Oracle deployment executor verifies the task and release, backs up "
            "current files, runs health checks, and rolls back on failure.")
