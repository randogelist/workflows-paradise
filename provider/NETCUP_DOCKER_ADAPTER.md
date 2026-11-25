# NETCUP_DOCKER_ADAPTER — first host-local control API

An independently root-installed extension alongside the proven
NETCUP_ADMIN_BROKER, not a public Docker proxy and not a replacement
for the existing mathematical frontend. A separate Unix socket
/run/spinal-docker-adapter/control.sock authenticates spinal-runner via
Linux SO_PEERCRED and permissions. The runner is not in the docker
group and must not have writable Docker socket access. No public port,
root token, SSH grant, Docker credentials or general command execution.
Only the adapter/approved host build unit controls /run/docker.sock.
Check actual engine socket ownership and daemon peer UID. Fixed GET
/_ping, /version and exact managed image/container inspections use
the Engine API. Mutating operations use fixed Docker CLI arguments on
Netcup through the trusted host service. CI sends requests only.

## Bootstrap and operations

Use stage-provider.ps1 -Revision REV -InstallDockerAdapter on Windows.
The exact verified stage includes the new adapter. The root operator
installs the socket, immutable adapter code, fixed systemd build unit,
and approved Leaner build files. Existing admin broker/frontend are
not changed. Require the local root Docker daemon, docker CLI, curl,
zstd, tar and python3. Missing engine/tools block before installation;
do not automatically replace the host Docker installation. A failed
partial install requires explicit reconciliation. No engine listener
or Docker group membership changes. No automatic mathematical work.

Each sole new ops/netcup-docker-adapter/events/ID.json main commit
invokes the dedicated API-only CI caller. Request fields: schema
spinal-docker-request-v1, request_id, operation, plus only the fields
specified below. Exact response request digest is checked. Mutation
requests are durably journaled by request ID; identical retries return
the same receipt. Interrupted requests remain blocked for reconciliation.

DOCKER_STATUS: ping, version, approved revision, fixed image build state.
IMAGE_BUILD: revision (exact installed operator-approved commit).
  Ask systemd to start the separate host-owned build unit. Return accepted
  or actual existing build state, not premature image certification.
IMAGE_INSPECT: require successful completed build, exact live image
  and matching image, compiler and OS package inventory receipt.
CONTAINER_CREATE: image_id from IMAGE_INSPECT. A single isolated
  infrastructure smoke container executes only fixed sleep; no Lean,
  project mount, credentials, Docker socket, network or production lease.
CONTAINER_STOP: exact container_id of that managed smoke container.
  No arbitrary stop, prune, image deletion, exec or host bind operation.
ARCHIVE_SMOKE: build fixed FROM scratch transport-only image, read back
  exact non-proof bytes via a stopped temporary container, save image.tar,
  record SHA-256/size and immutable SQLite index entry. No fake receipt.
ARCHIVE_LIST: bounded list of archive transport records.
ARCHIVE_GET: archive_id (64 hex). Verify saved archive and index
  bytes, live inert image and actual readback of its payload. Return
  verified transport metadata; no arbitrary file download.

IMAGE_BUILD starts an independent host service, not a CI Docker or Lean
process. It runs only the exact installed build script and checks
Lean --version and Git --version on Netcup. It never compiles a proof.
Initial OS package provisioning is not fully pre-pinned; record actual
base, installed inventory and image ID. Build admission stays disabled;
a version smoke is not foundation or proof certification. An active
manager blocks build, smoke-container operations and archive creation.
The fixed build unit must not be enabled as an automatic boot job.

## Database boundary

State root /var/lib/spinal/docker-adapter, private SQLite index
archives.sqlite3 and content-addressed archives/ID/{image.tar,transport.json}.
Docker tag is a convenience; exact image ID, saved bytes and inner
payload hash are authoritative for transport. No automatic prune or
image load. Archive smoke objects are explicitly TRANSPORT_SMOKE and
registry_admission=false; they are not selectable by SUPPLY_IDENTITY.
The proof archive Dockerfile and v1.12/v1.13 certification/publication/
branch flag remain the mathematical path. Authenticated proof archive
ingestion, identity mapping, compatible dependency materialization
and production container lifecycle require the independent manager.
Do not claim a full binary theorem database from this smoke index.

Five mathematical API routes unchanged. No proof or pin mutation.
No direct GPT private-socket connectivity asserted: GitHub is the
available authenticated relay. Actual adapter installation and
Engine/image/round-trip evidence must be observed independently.

The dedicated runner's UID is the authenticated administrative principal;
GitHub event filtering is orchestration policy, not isolation between
jobs running under that UID. Keep the repository and runner restricted
to authorized operators. A root Docker daemon ping is required before
installing adapter files.

Optional operator-approved Mathlib performance image: [LEANER_MATHLIB_433_FAST_START.md](LEANER_MATHLIB_433_FAST_START.md). The already-installed adapter remains unchanged.
