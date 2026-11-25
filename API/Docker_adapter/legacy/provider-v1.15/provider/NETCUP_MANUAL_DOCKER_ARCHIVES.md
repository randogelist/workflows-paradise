# NETCUP_MANUAL_DOCKER_ARCHIVES_V1

User-mediated administrator transport for infrastructure. GitHub stores
reviewed exact source; Windows PowerShell fetches and stages an exact
revision and SHA-256 checked archive over user-controlled SSH/SCP.
No automatic privileged CI, no root credential in GitHub, no assistant
SSH, no local Lean/Lake/kernel execution. Existing exact provider pins,
legacy CI and existing evidence are preserved. Previous patch relay is
not automatically invoked.

## First installation (operator only)
Read ops/netcup-manual/README.md. The PowerShell staging script transfers
only the explicit allowlisted regular repository files. It never runs
Lean/Docker or installs server services itself. Administrator reviews
staged files and explicitly invokes the two Netcup scripts. The API
installer uses the existing five-route v5 ingress, dedicated unprivileged
accounts, root-private generated credentials and an immutable revision
directory. It starts only 127.0.0.1:19438 and checks 401 without credentials
and 503 with authorized credentials while manager is absent. This is
loopback transport evidence only; no public HTTPS, real dispatcher,
Docker admission, registry or proof. The Caddy fragment is a candidate
for reviewed existing TLS configuration; not automatically applied.
Existing services/configurations are not overwritten.

## Leaner image

Lean 4.33.0 official linux/amd64 distribution URL, SHA-256 and exact
byte count recorded in toolchain-lock.json from release asset metadata.
On Netcup only: verify download, resolve ubuntu:24.04 to immutable base
digest once (record actual value), provision Git and CA certificates once during administrator-run Netcup
image build (network only for initial OS package provisioning), record
actual package inventory and image identity, copy exact compiler distribution, record image ID and compiler
hash, check lean --version in isolated container. No mathematical
compilation. No Mathlib, no writable shared imports. The minimal image
does not assert native toolchain or complete environment certification;
actual image/core ABI/import audit and manager-owned per-lane mounts,
resource admission and approved native tooling still required. Do not
launch the example compose service until authorized by manager. Eight
logical lanes remain; no extra queue or service required by archives.

## Binary storage as inert Docker images

Retain SPINAL_COMPOSABLE_BINARY_V1 and authenticated final receipt as
the canonical proof identity. Wrap the exact certified bundle.tar.gz,
receipt.json and receipt.hmac (authentication value, never secret key)
in a minimal FROM scratch image with COPY only. No RUN, CMD, ENTRYPOINT,
compiler, OS, shell or runtime service. A Docker image is the archive
carrier, not the proof. The manager may extract actual member bytes
using docker create / docker cp without ever starting it. Verify actual
inner package, manifest, dependency closure and authentication under
v1.12/v1.13; do not rely on tag or image ID. Archive wrapper creation
does not create theorem evidence or registry eligibility.

The prepared helper copies trusted-path bytes, verifies declared bundle
size/digest, builds an inert image, reads back the three original files,
saves image.tar and records image ID, archive transport ID, inner
digests and Docker save hash/size. It explicitly does NOT authenticate
the receipt; it produces ARCHIVE_TRANSPORT_CANDIDATE only. Do not
integrate it into certified supply without trusted receipt verification
and branch/index gates. Archive package and receipt are unchanged.
Authenticate actual saved bytes and authorized scope before any Docker
load or readback. Preserve durable content-addressed archive and
registry records independently of Docker tags or pruning. No auto-prune.
GitHub publication retains unchanged certified inner package and receipt;
a Docker-save image may additionally be published as a scoped archive
asset with separate transport digest/size. No evidence promotion or
required Actions run.

The Docker archive wrapping and operator bootstrap do not alter
automatic closing, branch flag, the five public routes or old pins.
Manager/loader, finalizer, trusted exporter, archive certification
integration, public HTTPS and external authenticated client remain
unverified. Admission stays disabled.

### Windows archive byte-identity gate

Use the updated staging script. The Git archive invocation overrides
Windows checkout CRLF conversion; `.gitattributes` fixes deployment
text line endings. A SHA-256-bound exact Git tree manifest accompanies
the archive. Netcup validates every regular member against its Git blob
identity and rejects CR in Bash scripts before writing a fresh stage.
The extracted bytes are read back against the same manifest. Do not
normalize an already hash-verified stage in place or reuse a failed
stage. No server installation is implied by staging.
