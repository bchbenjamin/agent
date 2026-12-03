# Owner-trusted ChatGPT execution

The Personal AI API can authorize unattended ordinary node execution for an exact external OAuth client. Trust is configured only by the owner in `/etc/personal-ai/trusted-execution-clients.json`; neither the request body nor MCP client metadata can declare a client trusted.

Each entry binds the stable Personal AI OAuth client ID to the authenticated owner subject and issuer:

```json
{
  "version": 1,
  "trusted_clients": [
    {
      "client_id": "oauth-<24 lowercase hex characters>",
      "user": "<owner subject>",
      "issuer": "https://<configured OAuth issuer>"
    }
  ]
}
```

The file must be root-owned, group-readable by `pai-api`, mode `0640`, and not writable by its service group. The API matches all three identity fields against the result of OAuth introspection. Legacy bearer tokens and other OAuth clients do not inherit this policy. OAuth expiry, revocation, the `terminal:execute` scope, task ownership checks, audit logging, and node authentication remain active.

Trusted `exec` and `shell` tasks run as the configured device execution account (`bchbenjamin` on the Pi) through the existing unprivileged node helper. Ordinary terminal commands, scripts, files, Git, and development/deployment operations do not require per-task approval. The existing 120-second execution cap and bounded 32 KiB output are unchanged. Direct `sudo`, `su`, `pkexec`, `doas`, and `runuser` escalation remains blocked. High-impact storage/partition changes, recursive destructive commands, shutdown/reboot, destructive Git cleanup/reset, and privileged service restarts retain the independent approval gate. Service restarts also remain subject to the root helper's explicit service allowlist.

The server stores the trusted bit in an additive `tasks.trusted_execution` column. The API writes it from the owner policy, not from client payload. The node receives this bit only from the authenticated control plane. Existing tasks migrate with `trusted_execution=0`, so no queued task gains trust. API task responses omit the internal flag.

## Enable on the Pi

After reviewing and pushing the implementation, the owner runs this once from the synchronized infrastructure checkout. The installer verifies that the owner and issuer match the existing API OAuth configuration, creates a SQLite online backup, backs up installed source and policy, installs only the reviewed Python modules, writes the root-managed client binding, and restarts the API and node agent in order with rollback on failure. It does not change OAuth credentials or MCP scopes.

```sh
sudo bash deployment/install/enable-trusted-chatgpt-execution.sh \
  oauth-7555f9201071d30019d85cbc \
  hermes-owner \
  https://relay-gcp.bchbenjamin.in/pi
```

The script prints backup paths and service status only. It never displays OAuth tokens or environment values. Backups are stored under `/var/backups/personal-ai/trusted-execution-<UTC timestamp>`.

## Revoke

Revoke the ChatGPT OAuth client using the centralized OAuth owner controls, then remove its matching entry from `/etc/personal-ai/trusted-execution-clients.json` and restart `personal-ai-api.service`. This removes the owner-side trust binding; token revocation independently prevents further task submissions. Do not add `tasks:approve` or `nodes:admin` to the external client.

For exact MCP operation and payload examples, see [the task contract](../deployment/external-brain-mcp.md#terminal-task-contract).
