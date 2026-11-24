# Branch model

## Provider repository

The provider repository uses:

```text
main
proposal/vX.Y.Z/<topic>
archive/proposal/...
```

`main` is canonical. Provider proposals change workflow architecture only. They contain no downstream theorem payload.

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

B-tier route discovery. It may propose nodes, edges, endpoints, tools, branches, and estimates. It cannot claim external proof closure.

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
