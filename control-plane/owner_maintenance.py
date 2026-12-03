"""Bounded owner-local maintenance requests; never a worker execution route."""
import re

OPERATION = "owner_maintenance"
TARGET = "oracle"
ACTION = "deploy_hermes_control_plane"
APPROVED_STATUS = "owner_action_required"

def validate_request(target, payload):
    if target != TARGET or not isinstance(payload, dict) or set(payload) != {"action", "release"}:
        raise ValueError("Use target oracle and exactly action and release")
    if payload["action"] != ACTION or not isinstance(payload["release"], str) or not re.fullmatch(r"[0-9a-f]{40}", payload["release"]):
        raise ValueError("Use deploy_hermes_control_plane and a full reviewed Git commit SHA")
    return payload

def owner_message(task):
    return ("Owner approved maintenance review. Deploy the specified reviewed release using the "
            "documented local administrator installer. No worker or external client can execute "
            "this request. Approval is not proof of deployment.")
