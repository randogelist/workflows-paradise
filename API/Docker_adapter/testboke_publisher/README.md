# Archived Testboke automatic publisher

This host service belonged to the retired Netcup runner. It describes the historical Testboke dummy publication path.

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

## Deployment record

The [historical rollout guide](https://github.com/randogelist/workflows-paradise/blob/b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555/API/Docker_adapter/testboke_publisher/README.md) records the installation and readiness checks. The [end-to-end receipt](../dummy_lab/last-testboke-e2e.json) identifies the test-branch publication observed for the pinned run.
