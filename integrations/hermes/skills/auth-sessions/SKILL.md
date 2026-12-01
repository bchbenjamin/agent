---
name: auth-sessions
description: Open the owner-only Hermes OAuth session manager to inspect connected clients, select grant validity, or revoke access.
---
# Authentication session controls

When invoked as /auth-sessions or when the owner asks to inspect, change or revoke connected client sessions, give the owner this link:

https://relay-gcp.bchbenjamin.in/pi/auth/sessions

The owner authenticates in the Hermes page, views client grants, scopes and expiry, and chooses a duration or revocation. Never request a password, TOTP, refresh token or bearer credential in Telegram. Never impersonate the owner, perform the management action on their behalf, or treat a chat message as a substitute for owner authentication. Do not claim the page is live until deployment has been verified. If unavailable, say that the GCP authorization-service update may still be pending. A grant is not an individual chat or device session. Revocation affects future authorization, not already-running tasks.
