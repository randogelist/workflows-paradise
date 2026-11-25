# SPINAL native eight-lane frontend (smoke edition)

One HTTPS frontend, two API families, eight immutable logical lane names
Leaner_01 through Leaner_08. The authenticated key determines the lane;
a feed cannot select another lane. All status reads are scoped by the
credential and request ID. There is no public container port or arbitrary
host execution. GET /api/v1/status is also an eight-card browser console:
only the logged-in lane's diagnostics are visible, other cards are
unconnected/UNVERIFIED, not claimed occupied or free. Use separate private
browser profiles or separate action credentials for independent clients.
A browser cookie binds one lane; logging out clears that cookie (not the
underlying key). Each key/cookie is smoke-only.

Install or explicitly upgrade using bash install-native-api.sh on the
authorized Netcup host. It creates eight distinct root-protected keys
in /etc/spinal-native-api/lane-keys.json (preserves existing keys), installs
the loopback service, and performs the concurrent eight-lane loopback
smoke. It keeps the old v1 smoke.key and smoke.sqlite3; the new isolated
lanes.sqlite3 uses (lane,request_id) keys. Old v1 clients must adopt v2
explicitly. No modification of existing proxy, Lean, containers, gateway,
CI or mathematical registry. Do not share any key in chat/Git. Configure
existing TLS reverse proxy only after review; rate/connection/body limits
are required. Do not expose ports 19434 or 19435 directly.

Use openapi.json with a private authorized API client; configure the
specific lane key outside the conversation. For browser testing, sign in
at https://randogelion.xyz/api/v1/status with one lane key. No assumption
of a direct authenticated HTTP tool in an ordinary chat. The example
packet is inert; generate fresh request IDs/challenges as appropriate.

The smoke backend receives code bytes, verifies SHA-256, returns synthetic
tail-15, and persists at most 64 results per lane for seven days. Real
COMPILE is refused. Test checks eight concurrent request/status pairs,
cross-lane rejection, per-lane same-ID namespace, authentication,
idempotency, hash rejection, and no compiler launch. No live tests have
yet been performed. The eight planned Docker Leaners are not instantiated
by this frontend. Production routing must resolve the exact registry
lease, fencing generation and actual container ID via the one authoritative
manager; static smoke keys cannot authorize real work. Preserve cache-only
preflight, one in-flight request per lease, global CPU/RAM limits, and final
artifact certification. See ../../provider/LEANER_NATIVE_LANES_PROTOCOL.md.
