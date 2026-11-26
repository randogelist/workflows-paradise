# Authenticated root administration API

This endpoint implements the user's explicit authorization for full root access
to the Netcup dummy server. It is separate from the theorem worker API, compiler
and artifact store. The worker's five operations remain unchanged.

The root-owned `spinal-lab-admin.service` listens only on `127.0.0.1`, on the first
available port in 19438–19447 during initial installation. The chosen port is
recorded in `/etc/spinal-lab-admin/port` and preserved on subsequent upgrades.
Existing listeners are never killed or replaced. The installer and relay read
the validated root-owned port file instead of assuming a fixed port.
Authenticated callers can submit an absolute executable and argument vector for
host-root execution. There is no implicit shell; `/bin/bash -c` can be supplied
explicitly when an authorized administration task needs a shell script.

The separate bearer credential is `/etc/spinal-lab-admin/token`, owned by
root and the runner's existing primary Unix group with mode0440 inside a
mode0750 directory. This deliberately
authorizes the existing runner account to administer the host through the API.
The port file has the same root/group ownership and mode0440. Readers reject
symlinks, unsafe permissions, malformed values and ports outside the reserved range.
The credential is never put in Git, command-line arguments or service logs.
The compiler and artifact-store credentials do not authorize this endpoint.

## Bootstrap

From an exact approved repository checkout in the Netcup root SSH session:

```sh
bash API/Docker_adapter/root_admin/install.sh
```

The installer reads server bytes from the exact checked-out Git commit, installs
a root-owned immutable release and systemd unit, and checks the localhost health
response against the installed revision and systemd main PID. It preserves an
existing administration token, recorded port and job database. It
refuses unsafe ownership, symlinks and unrelated units. If all reserved ports are
occupied, it stops without replacing any listener. It does not add Docker-group
membership or expose the Docker socket.
The success marker `ROOT_ADMIN_BOOTSTRAP=` contains no credential value.

This initial installation requires the root shell because the administration
endpoint does not exist before bootstrap. Subsequent authorized jobs can use the
API through the existing Netcup runner.

## Jobs and evidence

See [contract.json](contract.json). POST `/admin/v1/jobs` accepts exactly
`request_id`, `argv`, `cwd` and `timeout_seconds`. Its202 receipt binds the
canonical request with `request_sha256`. Exact retries return that original
receipt; a conflicting body under the same ID returns409.

One background worker processes durable queued jobs. Authenticated GET
`/admin/v1/jobs/<request_id>` reports state, the bound request digest, exit code,
timeout flag and bounded stdout/stderr. It never initiates execution. At most
256KiB of combined output is retained; excess bytes are drained and discarded.
On timeout the process group is killed. Root commands can deliberately create
independent system services; this is authorized root access, not a command sandbox.

Jobs are retained in `/var/lib/spinal-lab-admin/jobs.sqlite` using SQLite WAL and
full synchronous commits. A lifetime exclusive file lock prevents a second daemon
from recovering or executing the same queue. Work starts only after a successful
localhost bind. After a service restart, any job recorded RUNNING is
marked UNKNOWN and is not silently replayed. A caller must inspect effects before
using a new ID to retry an ambiguous root action. Queued jobs resume normally.

Administrative success is not Lean verification, certified artifact admission
or theorem publication. No public-domain endpoint is enabled by this bootstrap.

## Runner relay

The explicit `request.json` pins one deployment source. Optional `observe_only: true`
reads the existing job without submitting or repeating any root command. The relay
checks the canonical request digest and reports only fixed diagnostic codes and
output hashes; it never writes raw job output or credentials to GitHub logs.

Deployment uses the root account's existing Git authentication for the fixed
private repository. Interactive credential prompts are disabled. Credential
values are neither supplied in the request nor emitted in relay logs.

The managed service is now installed on localhost19439, with authenticated UID0
execution and deployment verified by [the retained deployment receipt](../dummy_lab/last-three-service-deployment.json).
