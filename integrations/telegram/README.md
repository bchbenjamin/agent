# Telegram Integration

## Architecture
Coneale interfaces with Telegram clients via the Personal AI API webhook.
- **Isolation Policy**: Telegram bot settings are decoupled from the upstream Hermes Agent runtime configuration.
- **Authentication**: Telegram webhook requests are authenticated against the Coneale Personal AI API using dedicated bot credentials.
- **Permissions**: Restricted to authorized user IDs and assigned scope `context:read` and `terminal:execute` (with confirmation).
