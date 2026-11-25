# One-shot SSH native API deployment candidate

The administrator approves one exact root-owned Git snapshot. The
authorization script creates a loopback-only SSH key with a forced
command for that revision, 45-minute expiry, no forwarding or PTY and
one admitted attempt. The key stays on Netcup; no password, CI secret,
unrestricted root shell or sshd policy change. The root wrapper consumes
the grant before executing the pinned script and removes the client key.
An expired public-key line is inert and can be removed by its exact
comment. No automatic update from main. Future patches require separately
reviewed root-owned snapshots and explicit grants. A failed or interrupted
attempt requires reconciliation, not rearming.

After the administrator authorizes the revision, one immutable
ssh-deployment-events JSON addition triggers the central workflow.
The existing spinal-relay runner remains unprivileged. It pins the
local SSH host key and requests only the approved fixed operation.

The first-install script refuses existing active proxies, occupied
public ports, mismatching IPv4 DNS or preexisting dedicated HTTPS config.
It validates the installed Caddy's compatibility, installs the smoke API,
runs the existing eight-lane loopback test and starts a separate
unprivileged TLS service with automatic HTTPS. Existing Nginx/Caddy
configs are untouched. The proxy bounds headers, timeouts and upstream
connections; the API bounds request body, aggregate and lane admission,
handler threads and result storage. This is not network DDoS protection.
Failed TLS/auth verification stops the new public service and retains
the loopback installation and diagnostic state. No insecure fallback.
External client connectivity and authenticated round trip remain distinct.

Prepared, not deployed or runtime-tested. No Lean execution, compiler
admission, registry change, proof promotion or downstream pin change.
