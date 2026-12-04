# Oracle Beeper private VCN connection

The controller is `10.0.1.42`; the Beeper VM is `10.0.1.212`. Beeper does not need Tailscale on the second VM. The controller runs an `opc` user service that should bind only `127.0.0.1:23375` and forward to Beeper's loopback `127.0.0.1:23374`.

The dedicated controller key is `/home/opc/.ssh/id_ed25519_beeper`. It is not the controller's administrative identity. The corresponding Beeper `authorized_keys` entry was configured with source restriction `10.0.1.42`, no shell/TTY/agent/X11 forwarding, and a single `permitopen=127.0.0.1:23374`. Host-key checking remains enabled; the Beeper ED25519 host key was compared with the already trusted Beeper host key before use.

## Current deployment state

Direct controller-to-Beeper VCN connectivity and SSH authentication initially succeeded. The loopback forward returned HTTP 200 from `/health`. After restarting the controller user service to test reconnect behavior, the new SSH connection failed with `Permission denied (publickey,gssapi-keyex,gssapi-with-mic)`. The controller unit has therefore been disabled to avoid an unbounded restart loop. The Beeper service itself remains active, loopback-only, and its health endpoint was healthy before the reconnect test. The Beeper account still reports `needs-login`, so messaging operations are not verified.

The Pi's existing `oci-beeper` SSH alias also currently fails public-key authentication, which prevents the Pi deployment script from transferring release artifacts. The most recent edits were limited to the dedicated controller key entry; no Beeper application data or service state was changed.

## Owner recovery step

Use the Oracle Cloud serial console for `hermes-vcn` and check/repair the `opc` SSH key file ownership and modes:

```sh
sudo stat -c '%U:%G %a %n' /home/opc/.ssh /home/opc/.ssh/authorized_keys
sudo chown opc:opc /home/opc/.ssh/authorized_keys
sudo chmod 700 /home/opc/.ssh
sudo chmod 600 /home/opc/.ssh/authorized_keys
sudo restorecon -RF /home/opc/.ssh
```

Then verify that `authorized_keys` still contains both the Pi's pre-existing administrative public key and the line ending in `coneale-controller-beeper`. Do not remove the controller key's `from=`, `command=`, `no-*` or `permitopen` restrictions. If either key line is absent, append only its public key from the Pi/controller `.pub` file. Never transfer a private key.

After SSH access is repaired, on the Oracle controller:

```sh
systemctl --user enable --now coneale-beeper-vcn-tunnel.service
curl --fail --max-time 5 http://127.0.0.1:23375/health
systemctl --user is-active coneale-beeper-vcn-tunnel.service
```

A successful health response and active service after a manual restart are the acceptance criteria. The tunnel has not passed reconnect recovery yet. To roll back, run `systemctl --user disable --now coneale-beeper-vcn-tunnel.service`; Beeper's own `127.0.0.1:23374` service is independent. Do not reinstall Tailscale on Beeper.
