# Testboke automatic publisher

The host service consumes the API's durable publication outbox after an opted-in
registration has a matched dual-compiler `success_lock` and its artifact is
`STORED`. Its fixed destination is `randogelist/Testboke`, with a new branch
`test/case016-<registration UUID>` from the base commit frozen at registration.
It never uses the unconditional-publication suffix.

The API owns queue state and exposes the result through historical `STATUS`.
The publisher polls independently of GPT observation and uses a separate internal
API token. The five worker operations remain unchanged. GitHub authentication
uses the root account's existing credential helper outside the containers.

Before Git publication, the worker validates the source hash, prompt/worker
binding, both exact compiler results, the snapped lock, artifact manifest and
actual stored bytes. It adds only these inert files to the frozen base tree:

- `test-results/<registration UUID>/Target.lean`
- `test-results/<registration UUID>/manifest.json`

Git plumbing constructs the tree without checking out files or running source,
attributes, filters or hooks. The commit author, message and snap-derived timestamp
are fixed. Its manifest binds the earlier API job and storage identities without
including its own commit hash. No Lean command is executed.

Branch creation uses an explicit empty expected-ref lease: the remote branch must
be absent atomically. An existing branch is accepted only if it already equals
the exact deterministic commit. Conflicting branches are blocked, never changed.
After pushing, the publisher fetches and checks the remote ref, parent, tree,
allowed path diff and both file bytes before acknowledging `PUBLISHED` to the API.

A lifetime `flock` permits one host worker. Queue state survives in the API's
SQLite database. A crash after push but before callback is handled by recomputing
and reading back the same commit, then replaying the idempotent callback. Temporary
failures remain pending with API-managed backoff; permanent conflicts are blocked.

## Deployment

Run the pinned `install.sh` on the authorized Netcup host as root after the updated
API is healthy. The deployment provides `/opt/spinal-dummy-lab/secrets/publisher_token`
and the existing `store_read_token`; neither value is logged. The installed
`spinal-testboke-publisher.service` has private state under
`/var/lib/spinal-testboke-publisher` and pinned source under
`/opt/spinal-testboke-publisher/releases/<provider commit>`.

Readiness requires an authenticated API queue read, a fresh heartbeat and a matching
systemd PID. `TESTBOKE_PUBLISHER_INSTALLED` contains only safe service metadata.

This is real test-branch publication of a DUMMY source/evidence package. It does
not establish Lean verification, a production `SUCCESS_SNAP`, certified binaries
or unconditional supply.
