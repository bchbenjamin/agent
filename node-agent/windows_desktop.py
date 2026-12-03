"""Explicit-window desktop QA helpers, invoked through approved worker commands.

No unattended desktop scanning, credential access, or elevation. Screenshots
contain the selected foreground window only; avoid personal windows.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import io
import json
import os
from ctypes import wintypes

MAX_IMAGE_BYTES = 18000
MAX_WINDOWS = 80
MAX_CONTROLS = 80


def encoded_image(image):
    """Keep JSON and base64 within the worker's 32 KiB output budget."""
    image = image.convert("RGB")
    image.thumbnail((1200, 900))
    for size in (1200, 900, 640, 480, 320):
        image.thumbnail((size, size))
        for quality in (80, 60, 40, 25):
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=quality, optimize=True)
            if output.tell() <= MAX_IMAGE_BYTES:
                return {"mime_type": "image/jpeg", "width": image.width,
                        "height": image.height,
                        "base64": base64.b64encode(output.getvalue()).decode("ascii")}
    raise ValueError("Image exceeds output budget")


def window_list():
    from pywinauto import Desktop
    windows = Desktop(backend="uia").windows(visible_only=True)
    return [{"handle": int(w.handle), "pid": w.process_id(),
             "title": w.window_text()[:160]} for w in windows[:MAX_WINDOWS]]


def selected_window(handle, pid):
    from pywinauto import Desktop
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    if not user32.IsWindow(handle) or not user32.IsWindowVisible(handle) or user32.IsIconic(handle):
        raise ValueError("Target must be a visible, non-minimized window")
    actual_pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(handle, ctypes.byref(actual_pid))
    if actual_pid.value != pid or user32.GetForegroundWindow() != handle:
        raise PermissionError("Target window identity or foreground focus changed")
    return Desktop(backend="uia").window(handle=handle).wrapper_object()


def target_control(window, automation_id):
    # Reject duplicate IDs rather than accidentally acting on a different field.
    matches = [c for c in window.descendants() if c.element_info.automation_id == automation_id]
    if len(matches) != 1:
        raise ValueError("Control automation ID must identify exactly one element")
    control = matches[0]
    if not control.is_visible() or not control.is_enabled():
        raise ValueError("Control is not visible and enabled")
    return control


def desktop_action(args):
    if args.action == "windows":
        return {"windows": window_list()}
    window = selected_window(args.handle, args.pid)
    if args.action == "screenshot":
        # Recheck focus after capture; return no data if the window changed.
        picture = window.capture_as_image()
        selected_window(args.handle, args.pid)
        return encoded_image(picture)
    if args.action == "controls":
        # Avoid collecting edit field contents or document text.
        return {"controls": [{"id": c.element_info.automation_id[:160],
                              "type": c.element_info.control_type[:80]}
                             for c in window.descendants()[:MAX_CONTROLS]]}
    if args.action in {"invoke", "set-text"}:
        control = target_control(window, args.control_id)
        selected_window(args.handle, args.pid)
        if args.action == "invoke":
            control.invoke()
        else:
            if getattr(control.element_info.element, "CurrentIsPassword", True):
                raise PermissionError("Password or unknown edit controls are not supported")
            control.set_edit_text(args.text)
    elif args.action == "key":
        from pywinauto.keyboard import send_keys
        selected_window(args.handle, args.pid)
        send_keys({"enter": "{ENTER}", "escape": "{ESC}", "tab": "{TAB}",
                   "shift-tab": "+{TAB}", "up": "{UP}", "down": "{DOWN}",
                   "left": "{LEFT}", "right": "{RIGHT}"}[args.key])
    else:
        raise ValueError("Unknown desktop action")
    return {"ok": True}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("windows")
    for action in ("screenshot", "controls", "invoke", "set-text", "key"):
        a = sub.add_parser(action)
        a.add_argument("--handle", required=True, type=int)
        a.add_argument("--pid", required=True, type=int)
        if action in ("invoke", "set-text"):
            a.add_argument("--control-id", required=True)
        if action == "set-text":
            a.add_argument("--text", required=True)
        if action == "key":
            a.add_argument("--key", required=True, choices=("enter", "escape", "tab", "shift-tab", "up", "down", "left", "right"))
    return p


def main():
    p = parser()
    args = p.parse_args()
    if os.name != "nt" or ctypes.windll.shell32.IsUserAnAdmin():
        p.error("Requires a non-elevated interactive Windows session")
    if args.action != "windows" and (args.handle <= 0 or args.pid <= 0):
        p.error("Invalid window identity")
    if hasattr(args, "control_id") and not 0 < len(args.control_id) <= 160:
        p.error("Invalid control ID")
    if hasattr(args, "text") and len(args.text) > 4096:
        p.error("Text exceeds 4096 characters")
    try:
        print(json.dumps(desktop_action(args), ensure_ascii=True))
    except Exception as exc:
        # Avoid including UI text or sensitive fields from underlying exceptions.
        p.exit(1, f"Desktop operation failed: {type(exc).__name__}\n")


if __name__ == "__main__":
    main()
