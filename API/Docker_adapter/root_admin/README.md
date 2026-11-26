# Authenticated root administration API

This endpoint implements the user's explicit authorization for full root access
to the Netcup dummy server. It is separate from the theorem worker API, compiler
and artifact store. The worker's five operations remain unchanged.

The root-owned `spinal-lab-admin.service` listens only on `127.0.0.1:19438`.
Authenticated callers can submit an absolute executable and argument vector for
host-root execution. There is no implicit shell; `/bin/bash -c` can be supplied
explicitly when an authorized administration task needs a shell script.

The separate bearer credential is `/etc/spinal-lab-admin/token`, owned by
root and the runner's existing primary Unix group with mode0440 inside a
mode0750 directory. This deliberately
authorizes the existing runner account to administer the host through the API.
The credential is never put in Git, command-line arguments or service logs.
The compiler and artifact-store credentials do not authorize this endpoint.

## Bootstrap

From an exact approved repository checkout in the Netcup root SSH session:

```sh
bash API/Docker_adapter/root_admin/install.sh
```

The installer reads server bytes from the exact checked-out Git commit, installs
a root-owned immutable release and systemd unit, and checks the localhost health
response. It preserves an existing administration token and job database. It
refuses unsafe ownership, symlinks, unrelated units and a conflicting initial
listener. It does not add Docker-group membership or expose the Docker socket.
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
