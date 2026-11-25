# Branch model

## Provider repository

The provider repository uses only `main`. User-authorized workflow updates are reviewed and committed directly and atomically to `main`, with an exact expected parent and no force push. Do not create provider proposal branches. The provider contains no downstream theorem payload. Historical already-merged branches may be removed separately; this policy does not itself delete refs.

## Downstream repositories

```text
main
├── observer/...
├── spine/Spine_NNNN/top
├── spine/Spine_NNNN/bottom
├── bridge_assembler/Spine_NNNN/<layer>/<source>-to-<destination>
├── endpoint_recompiler/EPxxxxxx
├── identity_recompiler/IDxxxxxx
├── adapter/<name>
├── seal/Spine_NNNN
├── admission/...
└── archive/...
```

### `main`

Presents the project, canonical registries, frozen interfaces, released binaries, integrated status, and seals. Active unfinished bridge proof payloads remain off `main`.

### Observer

Observer branches may perform B-tier route discovery and read-only evidence collection/indexing. Use `observer/global/artifact-index`, `observer/global/endpoint-index`, `observer/global/bridge-index`, `observer/global/reach` or an existing route-specific observer branch. Index exact source revisions, theorem/interface identifiers, axiom records, authenticated receipts, published artifact IDs/digests, replay evidence where required, dependency locks and reach. Separate unconditional endpoints (proof of the proposition) from unconditional bridges (proof of an implication); conditional or unknown claims stay separate. Observation may update its own indices with authorization but may not compile, certify, publish proof binaries, reserve a Leaner, mutate frozen sources or change goals. Existing valid historical evidence retains its recorded provider version; new promotions must satisfy the active pin.

Observers may propose nodes, edges, tools and estimates, and must label those as candidates.

### Spine

Defines canonical nodes, endpoint ABI, exact adjacent bridge signatures, conditional composition, and layer-local state.

### Bridge Assembler

Exactly one bridge. Its public signature is only:

```text
SOURCE_NODE -> DESTINATION_NODE
```

Any unresolved extra mathematical premise means the bridge is not closed.

### Adapter

Converts between canonical endpoint families. Adapter premises remain explicit.

### Seal

Pins exact frozen bridge packages, compiles integrated composition externally, and audits the final root.

### Admission

Certifies entry into an already sealed Spine. Admission search must not mutate the sealed Spine or frozen bridge packages.

## Top-level submodule projects

A project may pin multiple upstream repositories as submodules and construct
its Spine in the parent repository. Observer branches index exact roots,
edges, bridges, binary evidence and reach; bridge assembler branches own
one exact obligation with a global Leaner reservation. The provider remains
main-only. See [distributed Spine protocol](DISTRIBUTED_SPINE_PROTOCOL.md).

A Leaner session is bound to the exact authorized bridge branch and lease.
Its CI observer executes only in workflows-paradise/main; the bridge branch
is pinned project source data, not executable workflow code. See
[session protocol](LEANER_SESSION_PROTOCOL.md).

Project branches and submodules do not register their own governed runners or run governed Leaner CI after adoption of central orchestration. The provider main branch is the only control repository. Scoped operational/evidence writes still target the assigned mathematical branch. See CENTRAL_CI_PROTOCOL.md.
