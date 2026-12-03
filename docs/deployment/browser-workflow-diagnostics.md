# Browser workflow, auxiliary vision and context diagnostics

Verified on pi5 on 1 December 2026 following a native Telegram browser task.

## Root causes and evidence

The reported task used curl/urllib and browser_exec, then vision_analyze,
not the native Wayland desktop controller. The browser encountered an access
verification page. Do not circumvent that verification through another
browser, profile, input method or automation backend. If the owner needs
to complete verification, ask them to do so directly.

Native agent.log recorded vision auto-routing through custom:ai-gateway
(ai-gateway-fast). The vision request failed HTTP 503: no approved healthy
deployment matched the requested capabilities. A fresh synthetic two-shape
image test through the general ai-gateway route reproduced the same 503.
This is a routing/availability issue; it does not prove that the screenshot
is defective or that every configured model lacks vision. Do not enable
unverified capability flags or invent an alternative provider.

The 502/400 and timeout errors earlier in the task belong to the auxiliary
approval call, not the summarization call. Three compression operations
actually committed and reclaimed 2,891, 1,128 and 4,292 estimated history
tokens. Recent protected history reached 11,860 tokens; fixed prompt/tool
overhead and retained history could still leave the total above 24,576.
A prune attempt reported nothing_eligible. Do not mislabel this as three
failed summaries.

## Native profile changes

Installed and verified enabled browser-workflow skill from
integrations/hermes/skills/browser-workflow/SKILL.md and added a SOUL.md
instruction directing the native agent to use the appropriate connected
browser/desktop tool for ordinary permitted work, bounded observations,
and verified task-owned tab cleanup. Security verification remains an
owner interaction boundary. No new browser or daemon installed.

Updated ~/.hermes-pi/config.yaml (previous file preserved in owner-only
backup hermes-config-before-auxiliary-tuning-20261201T121904Z.yaml):

| Setting | Previous | Updated |
|---|---:|---:|
| compression.threshold_tokens | 24576 | 32768 |
| compression.protect_last_n | 12 | 8 |
| compression.min_tail_user_messages | 3 | 2 |
| compression.proactive_prune_tokens | 20480 | 24576 |
| compression.proactive_prune_min_reclaim_tokens | 4096 | 1024 |
| compression.proactive_prune_min_result_chars | unset (default 8000) | 3000 |

Auxiliary compression explicitly uses custom:ai-gateway / ai-gateway-fast,
timeout 60s. Auxiliary vision explicitly uses the existing custom:ai-gateway
/ ai-gateway route, timeout 30s and max_concurrency 1. Vision remains
unavailable in the synthetic acceptance probe. These settings are not a
guarantee of successful vision, approval or compression in a live turn.
The main inference provider and authorization rules are unchanged. No
history was deleted. Existing long-lived Telegram session adoption and
post-change compaction are not yet verified; no gateway restart performed.

## Acceptance results

- 7 focused browser workflow, cleanup and desktop controller tests passed.
- Native browser-workflow skill discovery and SOUL marker verified.
- Fresh native Hermes vision probe actually returned the HTTP 503 error.
- Isolated graphical Chrome launched in a bounded owner user unit using
  a temporary profile; local HTTP fixture received no request and the
  expected window title was never observed. Form submission test did
  not proceed. This is an ordinary localhost fixture, not a protected site.
- Temporary browser unit stopped; zero Chrome processes and no test
  browser units remained. AWARESPAN/API/MCP/node active, 2307 MiB RAM
  available. Existing logged-in profile not touched.
- No journal records for that transient unit were recovered, so the
  precise Chrome startup/navigation root cause is still unresolved.
  Node runner PrivateNetwork=no, IPAddressDeny empty,
  MemoryDenyWriteExecute=yes; no sandbox modification.
- Playwright extension attachment remains unverified.
- Cloud-client guidance committed in MCP source; live external instructions
  were checked and do not yet include the new marker. Apply the reviewed
  capability upgrade through the existing administrator path if requested.

Do not advertise a complete repair: vision needs a verified available
vision-capable deployment, and real browser/long-session acceptance remains
pending. Preserve the user's existing authorization and application sessions.

## Subsequent browser repair

See [disposable localhost QA](browser-control.md#disposable-local-frontend-qa-2026-12-01).
The local form path is now verified in a disposable, credential-free
headless profile. This does not resolve the owner keyring prompt or
prove authenticated browser attachment. The GCP SSH probe returned
255, preventing a live provider inventory/diagnostic; the previous
synthetic vision 503 remains unresolved. Compression tuning was not
retested against a long conversation. No inference provider, credentials,
or authentication boundaries were changed.

## Keyring follow-up (2026-12-01)

Secret Service metadata confirms the default collection is locked and
contains one item; its secret contents and identity were not retrieved.
An Unlock Keyring dialog is present, and Chrome has zero running processes.
A local encrypted-keyring backup attempt was blocked by the tool safety
boundary; no backup, reset, password change, deletion, unlock attempt or
credential-store change was completed. Preserve the original keyring.
The old password is unknown, so an ordinary password change cannot be
assumed possible. A reset must be explicitly understood as potentially
invalidating browser cookies/saved credentials and requiring fresh login.
Do not weaken the authenticated Chrome profile's credential storage to
avoid prompts. Reference: https://help.gnome.org/seahorse/keyring-update-password.html
and Chromium security documentation
https://github.com/chromium/chromium/blob/main/docs/security/faq.md.

Gateway health on the private GCP route returned HTTP 200, but SSH
previously returned exit 255. Health is not a vision-capability test;
vision 503 remains uncorrected, post-tuning compaction and authenticated
Playwright attachment remain unverified. AWARESPAN/API/MCP/node active.
