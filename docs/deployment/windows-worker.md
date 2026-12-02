# Windows worker (first implementation)
Owner provisions a distinct node on the Pi using the existing local provisioning utility with --os windows, hostname, architecture, RAM, and Tailscale IP. Never send its token in chat. On the Windows PC, connect Tailscale, install Python 3.11+ and Git, check out the reviewed worker revision, then run deployment/install/enroll-windows-worker.ps1 -NodeId <id> in a non-elevated PowerShell session. The script uses a private ACL directory and verifies an authenticated heartbeat before registering a limited interactive logon task. No inbound Windows service, public port, administrator execution, or Linux systemd operations.
The worker supports approved argv and PowerShell tasks, bounded output and timeouts with best-effort process-tree termination, status telemetry and durable result retries. All Windows commands require independent owner approval at the API and worker. Focused-window UI Automation, bounded JPEG screenshots and selected keyboard actions are available through the approved desktop helper; the logged-in user must bring the intended window into the foreground. Native interactive verification is pending. Do not run untrusted apps or assume job-object containment. Real Windows enrollment, installer, Tailscale access, application launch and cleanup require native tests. To stop the worker, stop and unregister its named scheduled task locally; revoke its node credential on the control plane. Preserve any existing enrollment.

## Desktop QA
Use approved exec/PowerShell tasks invoking the installed worker Python at
`$env:LOCALAPPDATA\HermesWindowsWorker\.venv\Scripts\python.exe`, from the worker directory.
Run `-m node_agent.windows_desktop windows` to identify the intended application,
then `screenshot --handle HANDLE --pid PID` or `controls --handle HANDLE --pid PID`.
The `invoke`, `set-text`, and `key` actions require the same exact foreground
window; invoke/set-text additionally require a unique automation ID. Screenshot
results are bounded base64 JPEGs. Avoid private windows, passwords and unrelated
user data. The output is diagnostic, not a remote video stream.
The worker is intentionally non-elevated; use local UAC for administrative setup.
To disable or unregister its scheduled task use
`deployment/install/stop-windows-worker.ps1 -NodeId <id> [-Unregister]`.
Revoke the credential separately if access is no longer required.
