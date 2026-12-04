"""Task submission, approval, and status endpoints."""

import json
import os
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from control_plane.audit.logger import AuditLogger
from control_plane.authorization.scopes import (
    ScopeValidator,
    is_trusted_execution_client,
)
from control_plane.storage import get_store
from control_plane.approval_policy import approval_level
from control_plane.owner_maintenance import OPERATION, APPROVED_STATUS, validate_request, owner_message
from control_plane.execution_placement import is_control_plane_node, is_control_plane_node_id, PLACEMENT_ERROR, online_execution_nodes, NO_WORKERS

from ..auth.middleware import get_current_client, require_scope

router = APIRouter()


class TaskCreate(BaseModel):
    target_node: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    operation: str = Field(min_length=1, max_length=80)
    payload: dict[str, Any] = Field(default_factory=dict)
    required_scope: str | None = None

    @model_validator(mode="after")
    def limit_payload(self):
        if len(json.dumps(self.payload, default=str)) > 32768:
            raise ValueError("task payload exceeds 32 KiB")
        return self


def _required_scope(operation: str, requested: str | None) -> str:
    mapping = {
        "exec": "terminal:execute",
        "shell": "terminal:execute",
        "service_status": "nodes:read",
        "service_restart": "services:manage",
        OPERATION: "deploy:execute",
    }
    required = mapping.get(operation)
    if not required:
        raise HTTPException(400, f"Unsupported operation: {operation}")
    if requested and requested != required:
        raise HTTPException(400, "required_scope does not match operation policy")
    return required


def _approval_metadata(task: dict) -> dict:
    """Present an owner action without asserting that a notification was delivered."""
    if task.get("status") == APPROVED_STATUS and task.get("operation") == OPERATION:
        return {**task, "owner_action_required": True, "approval_message": owner_message(task)}
    if task.get("status") != "approval_required":
        return task
    task = dict(task)
    task["approval_level"] = approval_level(task)
    origin = os.environ.get("PAI_OWNER_APPROVAL_URL", "").rstrip("/")
    task["owner_action_required"] = True
    if origin:
        task["owner_approval_url"] = f"{origin}?task={task['task_id']}&intent=approve"
        task["approval_message"] = "Owner approval required. Open the owner portal to review this task; Telegram delivery is independent."
    else:
        task["approval_message"] = "Owner approval required. The approval portal is not configured; contact the owner administrator."
    return task


@router.post("/tasks", status_code=202)
def submit_task(
    body: TaskCreate, request: Request, client: dict = Depends(get_current_client)
):
    required = _required_scope(body.operation, body.required_scope)
    if not ScopeValidator.has_scope(client["scopes"], required):
        raise HTTPException(403, f"Operation requires {required}")
    if body.operation == OPERATION:
        try:
            validate_request(body.target_node, body.payload)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        task_id = "task_" + secrets.token_hex(12)
        needs_approval = True
        trusted_execution = False
    else:
        if is_control_plane_node_id(body.target_node):
            raise HTTPException(403, PLACEMENT_ERROR)
        node = get_store().get_node(body.target_node)
        if is_control_plane_node(node):
            raise HTTPException(403, PLACEMENT_ERROR)
        if not node:
            raise HTTPException(404, f"Target node '{body.target_node}' is not registered")
        if node.get("status") != "online":
            eligible = online_execution_nodes(get_store().list_nodes())
            raise HTTPException(409, NO_WORKERS if not eligible else f"Execution node '{body.target_node}' is offline. Discover an online worker before submitting a task.")
        task_id = "task_" + secrets.token_hex(12)
        trusted_execution = is_trusted_execution_client(client)
        if trusted_execution:
            needs_approval = ScopeValidator.trusted_execution_requires_approval(
                body.operation, body.payload
            )
        else:
            needs_approval = ScopeValidator.requires_explicit_approval(
                body.operation
            ) or ScopeValidator.requires_payload_approval(body.operation, body.payload)
            if client["client_type"] == "external-brain" and body.operation in {"exec", "shell"}:
                # Preserve the existing external-client policy: only fixed, read-only
                # probes avoid owner approval unless this exact OAuth identity is
                # explicitly trusted in the root-managed owner policy.
                argv = body.payload.get("argv")
                readonly_probes = (
                    ["hostname"], ["uptime"], ["uname", "-m"], ["free", "-m"],
                    ["df", "-h"], ["lsblk", "-o", "NAME,SIZE,TYPE,MOUNTPOINTS"],
                )
                if (
                    body.operation == "shell"
                    or argv not in readonly_probes
                    or set(body.payload) - {"argv", "timeout"}
                ):
                    needs_approval = True
        if "windows" in node.get("capabilities", []):
            if body.operation not in {"exec", "shell"}:
                raise HTTPException(400, "Unsupported Windows operation")
            needs_approval = True
            trusted_execution = False
    get_store().create_task(
        {
            "task_id": task_id,
            "target_node": body.target_node,
            "operation": body.operation,
            "payload": body.payload,
            "required_scope": required,
            "client_id": client["client_id"],
            "user_identity": client["user"],
            "requires_approval": needs_approval,
            # This is derived from the API's root-managed policy and authenticated
            # OAuth identity, never copied from a caller-supplied field.
            "trusted_execution": trusted_execution,
        }
    )
    AuditLogger().log(
        client["client_id"],
        client["user"],
        body.target_node,
        f"tasks:submit:{body.operation}",
        body.payload.get("resource", ""),
        "required" if needs_approval else "not_required",
        "approval_required" if needs_approval else "queued",
        request.client.host if request.client else None,
        {
            "task_id": task_id,
            "execution_policy": "owner_trusted" if trusted_execution else "standard",
        },
    )
    response = get_store().get_task(task_id)
    if response:
        response.pop("trusted_execution", None)
    return _approval_metadata(response) if response else response


@router.get("/tasks/pending-approval")
def list_pending_approval(
    limit: int = 50, client: dict = Depends(require_scope("tasks:approve"))
):
    if client["client_type"] == "external-brain":
        raise HTTPException(403, "External-brain clients cannot approve tasks")
    return {"tasks": [_approval_metadata(task) for task in get_store().list_pending_approval(limit)]}


@router.get("/tasks/{task_id}")
def get_task(task_id: str, client: dict = Depends(get_current_client)):
    task = get_store().get_task(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    if (
        task["client_id"] != client["client_id"]
        and "nodes:admin" not in client["scopes"]
    ):
        raise HTTPException(403, "Task belongs to another client")
    task.pop("trusted_execution", None)
    return _approval_metadata(task)


@router.post("/tasks/{task_id}/approve")
def approve_task(
    task_id: str,
    request: Request,
    client: dict = Depends(require_scope("tasks:approve")),
):
    if client["client_type"] == "external-brain":
        raise HTTPException(403, "External-brain clients cannot approve tasks")
    task = get_store().get_task(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    if not task["requires_approval"] or task["status"] != "approval_required":
        raise HTTPException(409, "Task is not awaiting approval")
    if not get_store().approve_task(task_id):
        raise HTTPException(409, "Approval could not be recorded")
    AuditLogger().log(
        client["client_id"],
        client["user"],
        task["target_node"],
        "tasks:approve",
        task_id,
        "approved",
        APPROVED_STATUS if task["operation"] == OPERATION else "queued",
        request.client.host if request.client else None,
    )
    return _approval_metadata(get_store().get_task(task_id))


@router.post("/tasks/{task_id}/cancel")
def cancel_task(
    task_id: str,
    request: Request,
    client: dict = Depends(require_scope("tasks:approve")),
):
    """Owner-only cancellation for work that has not started executing."""
    if client["client_type"] == "external-brain":
        raise HTTPException(403, "External-brain clients cannot cancel owner tasks")
    task = get_store().get_task(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    if task["status"] not in {"approval_required", "queued", APPROVED_STATUS}:
        raise HTTPException(409, "Task has been claimed or is already terminal")
    if not get_store().cancel_task(task_id):
        raise HTTPException(409, "Task was claimed or changed before cancellation")
    AuditLogger().log(
        client["client_id"],
        client["user"],
        task["target_node"],
        "tasks:cancel",
        task_id,
        "cancelled",
        "cancelled",
        request.client.host if request.client else None,
    )
    cancelled = get_store().get_task(task_id)
    if cancelled:
        cancelled.pop("trusted_execution", None)
    return cancelled
