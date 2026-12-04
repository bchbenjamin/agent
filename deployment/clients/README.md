# External chatbot clients

No inference API key is needed. Use a separate external-brain credential for each client, never the administrator or node credential. After the core MCP upgrade, run on the Pi:
```sh
sudo bash deployment/clients/issue-external-brain-token.sh chatgpt
```
The token is saved in the owner's existing protected credential directory. Enter its value directly into the chosen host's supported credential form; do not send it to the assistant, commit it, add it to a URL, or put it in a plugin archive. Re-running this helper retains the existing token.

## ChatGPT

The existing private ChatGPT custom MCP connection is the Coneale Personal AI integration. It uses the GCP relay's OAuth-protected Streamable HTTP endpoint; the current URL is `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`. The checked-in `chatgpt-plugin/` package is a sanitized historical compatibility manifest, not the live account registration. Keep the existing connection and grants; a connector refresh is needed to show the current server name and full tool schema. The connector does not grant approval or admin scope.

## Claude

For Claude web, open Customize > Connectors, add a custom remote connector, use the same public MCP URL and, where available, add the request header Authorization: Bearer <Claude-specific token>. Never use the ChatGPT credential for Claude. Sign-in and token entry must be completed by the owner.

For Claude Code running directly on the Pi, merge the example MCP entry in claude-code-local.json into the existing client MCP configuration, without replacing other servers. The executable headers helper reads only the owner-local Claude token.

For Claude Code or a compatible MCP host running on an authenticated tailnet device, use an SSH tunnel instead of Render (replace PI_SSH_HOST with the actual known Pi Tailscale hostname or address):
```sh
ssh -N -T -o ExitOnForwardFailure=yes -L 127.0.0.1:18765:127.0.0.1:8765 bchbenjamin@PI_SSH_HOST
```
Use http://127.0.0.1:18765/mcp in that local client and a securely transferred client-specific token in its credential store. Do not disable SSH host-key verification. This is private and requires working SSH on the Pi; browser-hosted Claude/Gemini cannot reach a loopback address on your device.

## Gemini

The owner's Gemini web Developer Mode offers an HTTPS MCP URL and optional OAuth client ID and secret. It does not show a custom bearer header input. OAuth resource-server integration is still required for this client unless Google adds a supported token flow. Do not disable authentication or pass a token in the URL.

## Tests

Run the existing local protocol verifier with the client token file (no secret is printed). Verify client identity, tool list, then queue a read-only hostname task and poll its ID. Inspect optional integrations individually and preserve existing approvals.

## Optional integration configuration (separate from core upgrade)

After core activation, configure each available integration independently with the existing authorized Coneale credential. These operations update only the protected MCP environment; they do not overwrite upstream Hermes Agent credentials or restart any service:
```sh
sudo python3 deployment/clients/integration-env.py box
sudo python3 deployment/clients/integration-env.py history
sudo python3 deployment/clients/integration-env.py beeper
sudo systemctl restart personal-ai-mcp.service
```
A missing, ambiguous or expired credential is reported without printing it. In particular, a Beeper access token is not a refresh token; if its expiry is missing or it is expired, use Beeper's supported dedicated access-token flow. Do not blindly copy the refresh token. Test one integration at a time after restarting MCP.
