# Trusted development worker runtime

The two Pi execution workers are user-command runtimes. Allow executable memory for V8 JIT and WebAssembly; the API, MCP, OAuth, Oracle controller and unrelated services retain their existing hardening. No change to node scopes, sudoers, privilege escalation filters or independent approval gates.

## Owner-admin application to existing Pi

The installed units do not automatically follow the repository templates. From the owner's authenticated Pi administrator session, create the following drop-in for each worker, verify units and reload systemd. Restart workers when no other task is active. Existing node credentials and environment files must remain unchanged.

```sh
for unit in personal-ai-node.service personal-ai-node-oracle-staging.service; do
  sudo install -d -m 0755 "/etc/systemd/system/$unit.d"
  printf '[Service]\nMemoryDenyWriteExecute=false\n' | sudo tee "/etc/systemd/system/$unit.d/90-development-runtime.conf" >/dev/null
done
sudo systemd-analyze verify personal-ai-node.service personal-ai-node-oracle-staging.service
sudo systemctl daemon-reload
sudo systemctl restart personal-ai-node.service personal-ai-node-oracle-staging.service
systemctl show personal-ai-node.service personal-ai-node-oracle-staging.service -p MemoryDenyWriteExecute -p ActiveState
```

Rollback: remove only the two newly created 90-development-runtime.conf drop-ins from an administrator session, daemon-reload and restart. Confirm the previous effective settings.

Acceptance: submit a normal authenticated MCP exec task using Node without --jitless; instantiate a minimal WebAssembly module and run the project's existing build/test commands. Check Pi memory and protect running services. Existing owner-authorized SSH works; direct sudo remains rejected by current MCP runner and helper. A separate owner-approved administrator operation requires explicit implementation and deployment rather than bypassing that restriction.
