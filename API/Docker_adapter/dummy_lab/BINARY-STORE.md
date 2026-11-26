# Persistent binary store

The third lab container stores arbitrary binary bytes by SHA-256 and immutable
artifact manifests in a SQLite catalog. Its named Docker volume,
`spinal-system-dummy-v1_binary_store_data`, is mounted at `/data/store` and survives
container recreation. Application data and credentials are outside image layers.

| Item | Location or behavior |
| --- | --- |
| Host endpoint | `http://127.0.0.1:19437` on Netcup |
| API-to-store endpoint | `http://binary-store:8082` on the shared backend |
| Objects | `/data/store/objects/<lowercase-sha256>` |
| Catalog | `/data/store/catalog.sqlite`, WAL with full synchronous commits |
| Upload staging | `/data/store/staging`, same filesystem as immutable objects |
| Write credential | `/opt/spinal-dummy-lab/secrets/store_write_token` |
| Read-only credential | `/opt/spinal-dummy-lab/secrets/store_read_token` |
| Maximum object | 512 MiB, streamed rather than loaded into memory |
| Maximum manifest | 16 KiB; `DUMMY` or `UNVERIFIED` only |

The authenticated storage routes are a separate internal artifact protocol,
not extra worker operations. The existing five worker operations are unchanged.
See [store-contract.json](store-contract.json) for routes and field names.

## Stored does not mean certified

Every catalog response states `certified:false` and `eligible_for_supply:false`.
The service refuses certified classifications and has no promotion, overwrite,
deletion or code-execution route. Metadata is descriptive caller input; it is
not trusted proof evidence. Uploading a `.olean` or an archive cannot certify it.
`SUPPLY_IDENTITY` continues to return `DUMMY_SUPPLY_DISABLED`.

After a simulated final compiler pass, the API transaction records the terminal
event and a pending archival job together. A separate background worker uploads
a labeled JSON source/diagnostic snapshot, registers its immutable manifest,
then reads back and verifies both identities. Only then does historical STATUS
show `artifact.state: STORED` and exactly one `DUMMY_ARTIFACT_STORED` event.
Storage outages leave a durable pending job; retries continue without STATUS
polls and resume after API restart. Older completed runs are not backfilled.

Deployment also exports the three application images, uploads that binary
archive under the DUMMY classification, and verifies it with the read credential.
This archive contains the applications; it is not a compiled Lean theorem.

## Retrieval

Authorized callers can read the catalog, retrieve a manifest by its artifact ID,
then download its object by SHA-256. Verify the downloaded hash and size against
the manifest. The writer token can read and write; the reader token can only read.
The compiler receives neither token. Keep credential values outside chat and Git.

For access from your computer, forward the store port through your existing SSH
access:

```sh
ssh -L 19437:127.0.0.1:19437 root@159.195.58.17
```

No public-domain endpoint is enabled. The API and store use a normal frontend
bridge for their localhost port mappings and therefore have outbound routing;
the compiler remains on the internal backend only.

## Durability and verification

Uploads are streamed into a temporary file, hashed, synced, then linked to an
immutable digest name without replacing an existing object. The object directory
is synced before acknowledgment and again before catalog admission. Catalog
transactions follow object persistence. A crash can leave an unreferenced object
or staging file, but the service does not treat it as a catalog admission.
Downloads verify stored bytes before serving them.

The Netcup test covers binary bytes including NUL, hash mismatch rejection,
immutable deduplication, credential roles, refusal of certified classes, catalog
lookup, restart persistence and API archival recovery after a storage outage.
Actual results, rather than prepared code, determine deployment status in
[CURRENT_STATE.json](../../../CURRENT_STATE.json).

Re-running the pinned deployment preserves both named data volumes and existing
tokens. Its final `DUMMY_LAB_DEPLOYMENT` record includes storage test results and
the runtime archive's artifact ID. No database volume is removed by deployment.

The [Netcup integration record](last-storage-integration.json), from
[source d2287d9](https://github.com/randogelist/workflows-paradise/commit/d2287d92763093399d165e9b4fde4bd6b11a22b2),
passed 265 workflow/archival checks and 28 storage checks. The test stopped storage,
observed pending archival, restarted the API, then verified automatic recovery
and retained history after further restarts. These were temporary unprivileged
processes on Netcup; they were cleaned up and do not establish persistent Docker
deployment. The runner initially reported Docker permission denied. The separately authorized
root API subsequently completed the [persistent three-container deployment](last-three-service-deployment.json):
247 workflow/archival checks, 28 storage checks and 16 transport checks passed, with
API/store restart history retained. The 44,918,714-byte Docker archive was stored
and retrieved with a matching SHA256.

The [dual-compiler upgrade](last-success-lock-deployment.json) now queues archival
only after both matching checks PASS and `success_lock` snaps. Its 346 Docker
workflow checks include exact snapshot/lock equality and restart retention.
The new 44,917,786-byte runtime archive passed store readback with matching SHA256.
