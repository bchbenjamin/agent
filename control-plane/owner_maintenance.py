"""Bounded Oracle maintenance requests."""
import re

OPERATION = "owner_maintenance"
TARGET = "oracle"
ACTION = "deploy_hermes_control_plane"
APPROVED_STATUS = "owner_action_required"

def validate_request(target, payload):
    if target != TARGET or not isinstance(payload, dict) or set(payload) not in ({"action", "release"}, {"action", "release", "artifact_sha256"}):
        raise ValueError("Use target oracle, action, release, and optional artifact_sha256")
    if payload["action"] != ACTION or not isinstance(payload["release"], str) or not re.fullmatch(r"[0-9a-f]{40}", payload["release"]):
        raise ValueError("Use deploy_hermes_control_plane and a full reviewed Git commit SHA")
    digest = payload.get("artifact_sha256")
    if "artifact_sha256" in payload and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("Artifact SHA-256 must be 64 lowercase hexadecimal digits")
    return payload

def owner_message(task):
    return ("Owner approved maintenance review. Deploy the specified reviewed release using the "
            "documented local administrator installer. No worker or external client can execute "
            "this request. Approval is not proof of deployment.")
