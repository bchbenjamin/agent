# Hermes infrastructure agent guidance

- `DESIGN.md` is the owner-supplied canonical visual reference for all Hermes interfaces, including auth, consent, errors, dashboards, chat and mobile layouts.
- Use the exact black / neutral surface stack, #0075ff action accent, typography and radius tokens in DESIGN.md. Inter is preferred; use only the specified local fallback fonts on security-sensitive pages. Do not load third-party assets from OAuth screens.
- Preserve protocol, authorization and independent approval boundaries when changing UI. Test real redirects, errors, mobile viewport layout and the installed live revision, not just source snapshots.
- Never print, commit or transfer secrets as part of a UI or deployment change.
