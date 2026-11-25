# Native Netcup API — transport smoke edition

Prepared, not installed or runtime-tested. Two public route families:
POST /api/v1/feed and GET /api/v1/status/{request_id}. The bare status
path is a capability/optional browser test console. JSON clients use a
dedicated random Bearer key. The browser console uses same-origin forms
with a private login, Secure HttpOnly SameSite=Strict 24-hour cookie and
CSRF token. Do not reuse existing root passwords, GitHub PATs or relay
credentials. Rotate the smoke key and restart to revoke cookies. The
smoke principal has no compiler or mathematical project authority.

Install once on the authorized Netcup host as root, using exact reviewed
provider source, with bash install-native-api.sh. This installs an
unprivileged loopback service at 127.0.0.1:19435 and runs the local
smoke test. Existing gateway, runner, Docker, caches and HTTPS proxy
are untouched. The test checks authentication, hash rejection, feed,
persisted status, idempotency, tail-15 and refusal to compile.

Before public exposure, inspect the actual HTTPS vhost and TLS certificate.
Merge the appropriate example into the existing server only, enforce
rate/connection/size/time limits and validate configuration before reload.
Never expose 19435 or trusted gateway 19434 directly. Do not log secrets.
Examples are not automatic proxy installation.

For the authenticated browser round-trip open
https://randogelion.xyz/api/v1/status and sign in privately with the key
in /etc/spinal-native-api/smoke.key. Never paste it into chat or Git.
A connected browser profile may save that login after explicit user
action. The browser form submits the JSON to feed and links its status.
A future approved custom ChatGPT tool can use direct authenticated HTTP
where supported; no general POST capability is assumed.

SMOKE validates the UTF-8 code SHA-256 and returns a synthetic 20-line
transport transcript (last 15 lines). No Lean executed. Only response
metadata is retained, seven days and 512 records maximum. COMPILE is
refused with COMPILER_BACKEND_NOT_INTEGRATED, not falsely queued.
Real native code work requires a reviewed adapter into the one
authoritative fenced manager, not a separate compiler/lease queue.
The old gateway accepts GitHub artifact references, not native inline
packets. Actual source staging, trusted plan, lease and cache checks,
live worker output capture, quotas and scoped production authentication
must be integrated independently before admission. Existing CI publication
and proof evidence rules remain unchanged.

## Private custom GPT Action

openapi.json describes the two smoke operations for a private custom GPT
using API key authentication with Bearer scheme. Use the smoke-only key
in the authentication settings, not the instructions/chat. Use a supported
action-capable model; GPT Actions are not available in Pro mode per the
current OpenAI help documentation. Test the exact example in smoke-packet.json
using a fresh request ID and challenge, then read its exact status. Keep
the GPT private. This is separate from this ordinary conversation's tool
set. Browser-console sign-in remains a possible alternative with an
approved saved browser profile. Do not enable real Lean until the trusted
native adapter and scoped production authorization pass review.
