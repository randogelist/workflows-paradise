# NETCUP_ADMIN_BROKER

Separate, root-owned, local Unix-socket administrative API. It is not
a public HTTPS root shell, not part of the five mathematical endpoints,
and not a generic command executor. The existing spinal-relay CI runner
is the caller via explicit immutable events. Socket permissions and
Linux peer UID authenticate the spinal-runner account. No root password,
private key or Docker socket is given to CI or GPT.

STATUS reads managed API state. APPLY_APPROVED_API activates only
native_v5.py and openapi.json from an already root-approved immutable
revision, as an unprivileged systemd service under a fixed unit. Verify
hashes, five exact routes, expected active revision and absence of the
v5 manager socket. Existing non-managed units, manager presence,
partial installation, pending transaction or conflicting release block.
The broker cannot change its own code, arbitrary paths, service unit
content, credentials, Docker, TLS, SSH, proof or compiler state.
First increment is bootstrap/idle frontend activation only.

## Operator bootstrap

Stage the exact reviewed provider revision via stage-provider.ps1.
It now includes ops/netcup-admin-broker. On Netcup, from the fresh
root-private staged directory, run bash ops/netcup-admin-broker/install.sh REV.
This installs fixed root-owned socket activation and helper, provisions
private mathematical API credentials (not printed), approves the staged
API files and verifies STATUS from the runner account. It does not
activate the mathematical API. Do not overwrite a conflicting existing
service. Report only non-secret output. Reconcile a partial install.

Additional exact reviewed staged releases can be approved by root:
  python3 -I /opt/spinal/admin-broker/broker.py approve REV /root/spinal-manual/STAGED_DIR
The approval verifies actual files against the staged Git blob manifest.
The remote caller cannot create approvals. A future unattended approval
policy would need independently authenticated signed releases and a
reviewed trust boundary; not supplied here.

## CI calls

An immutable main commit containing only one new file in
ops/netcup-admin-broker/events/ID.json triggers the restricted workflow.
STATUS request:
  {"schema":"spinal-admin-request-v1","request_id":"ID","operation":"STATUS"}
APPLY uses operation APPLY_APPROVED_API and includes revision and
expected_active_revision (null for first activation). The operation
checks exact approval and current pointer, journals the transition,
installs only the fixed unprivileged service if absent, and verifies
real loopback 401/503 with the actual listening process matched to the managed service PID. A failed transition attempts rollback and retains
the journal for reconciliation. Idempotent request IDs, immutable receipts and journal retention until the successful receipt is durable; no automatic retry under a new ID. No public listener.
Only operator-approved releases can be activated. GitHub CI observes
infrastructure state, not proof evidence. No local Lean/Lake/kernel
audit or CI compilation. Existing pins and proof evidence unchanged.

The broker's root access is confined to these predefined operations.
Direct GPT private-network/API connectivity is not established; the
actual available caller is the existing CI runner. All runtime
deployment and service smoke verification remain outstanding.

The service permits AF_NETLINK for fixed listener inspection with ss;
network connections remain restricted to local Unix/loopback. The
installer validates the actual systemd units before socket activation.

The operator may explicitly invoke stage-provider.ps1 -Revision REV
-InstallAdminBroker. This is a user-mediated root authorization for
the fixed broker bootstrap after verified fresh staging; not a general
remote shell grant. Template unit paths with @ are valid. Runtime
receipt must still be observed before administrative calls.

A separately operator-installed Docker extension is described in
[NETCUP_DOCKER_ADAPTER.md](NETCUP_DOCKER_ADAPTER.md). The original
broker and its approved API activation remain intact.
