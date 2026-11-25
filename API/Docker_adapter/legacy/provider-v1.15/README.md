# workflows-paradise

`workflows-paradise` is the canonical workflow provider for SPINAL-style formal proof projects.

It defines the architecture that downstream repositories and branches follow. It does **not** contain a mathematical proof payload and it does **not** compile Lean. Its `main` branch is the workflow source of truth; consumer branches pin an exact provider commit before using the protocol.

<!-- LEANER-OCCUPATION:BEGIN -->
## Global Leaner occupation

Source: [workers/OCCUPATION.json](workers/OCCUPATION.json). Registry revision: 0.
Registered: 0 / 8. Verified accessible compiler slots: unknown (deployment not verified).

| Leaner | Reservation | Compiler availability | Project | Bridge |
|---|---|---|---|---|
| `Leaner_01` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_02` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_03` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_04` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_05` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_06` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_07` | UNREGISTERED | UNVERIFIED | — | — |
| `Leaner_08` | UNREGISTERED | UNVERIFIED | — | — |
<!-- LEANER-OCCUPATION:END -->

## Central CI authority

All governed Leaner CI runs, registration/session triggers, work and diagnostic relays, exit, finalization publication, clean Netcup replay coordination and timeout reconciliation are owned by `randogelist/workflows-paradise/main`. A mathematical repository or submodule supplies exact source, interfaces, B-Tier chains, provider pins, assignments and evidence; it does not run or install its own governed Leaner CI. Central CI identity is distinct from project source identity. Artifacts are uploaded in the central repository and indexed against the exact originating project/branch. Independent Netcup service controls persistent compiler containers; CI runners, including Dockerized runners, are transport-only. The central runtime, restricted runner capacity and adapters must be independently verified. See [central orchestration protocol](provider/CENTRAL_CI_PROTOCOL.md).

## Persistent container transport and soft polling

Each assigned Leaner has a lightweight persistent Netcup work container with an independently responsive control/heartbeat agent, pinned Lean and optional native outputs, minimal C/build and packaging tools, private candidate storage, and shared immutable caches. The central GitHub relay uses an authenticated restricted gateway; Netcup resolves the designated container from the exact lease/session. The reporting and GPT polling default is **300 seconds, SOFT and adaptive**. Earlier or later polling is allowed; no artificial wait, no mandatory barrier. Internal compiler control, terminal-result persistence and exit processing remain responsive independently of reporting cadence. Container status and GitHub check colors are infrastructure observations, not proof evidence. See [container and polling protocol](provider/LEANER_CONTAINER_TRANSPORT_PROTOCOL.md).




## CI GPT-worker simulation

The [API-only smoke client](ops/netcup-gpt-smoke/README.md) runs on the restricted
Netcup runner. It probes real transport, then can submit a seeded
constructive bridge under a separately authorized external smoke assignment
and poll for the actual autonomous source/flag commit. CI executes no Lean
or Docker, writes no proof, and reports observation evidence only. The
Leaner image candidate now includes Git; initial host-only package
provisioning records actual package inventory and image identity.


## Branch-bound identity-lock registration (v1.15.0)

Every new native Leaner registration binds A -> B and the exact authorized
GitHub repository/branch/head/tree before code submission. The existing
RESET_TARGET assignment digest references a separately approved immutable
registration object; the materialized contract digest is the identity-lock.
An exact independently recognized work proof snaps the lock into automatic
closing on that branch, never a later caller-selected destination. The
branch flag and matching published evidence precede GPT's sign. See
[branch-bound identity-lock](provider/LEANER_BRANCH_BOUND_IDENTITY_LOCK.md). Five routes unchanged; actual
manager registration and closure runtime remain NOT_VERIFIED.

## User-mediated Docker and API bootstrap (v1.14.0)

Windows PowerShell stages an exact reviewed provider revision through the
user's own SSH/SCP; administrator executes Netcup-only bootstrap scripts.
Lean 4.33.0 is pinned to its official release asset digest. The isolated
v5 API loopback installer does not implement the manager or expose HTTPS.
Binary archive images use FROM scratch and intact certified package/receipt
bytes; wrapping is transport, not proof certification. See [manual Docker
bootstrap](ops/netcup-manual/README.md) and [archive protocol](provider/NETCUP_MANUAL_DOCKER_ARCHIVES.md).
No CI compilation, automatic privileged patch, evidence promotion or
admission. Existing exact pins unchanged; runtime NOT_VERIFIED.


### Windows archive byte-identity gate

Use the updated staging script. The Git archive invocation overrides
Windows checkout CRLF conversion; `.gitattributes` fixes deployment
text line endings. A SHA-256-bound exact Git tree manifest accompanies
the archive. Netcup validates every regular member against its Git blob
identity and rejects CR in Bash scripts before writing a fresh stage.
The extracted bytes are read back against the same manifest. Do not
normalize an already hash-verified stage in place or reuse a failed
stage. No server installation is implied by staging.



## Netcup Docker adapter

The [local Docker control API](provider/NETCUP_DOCKER_ADAPTER.md) extends the administrator
transport with eight fixed operations and a private transport-smoke
SQLite/archive store. Initial image build is an independent approved
Netcup systemd job, not CI compilation. No public Docker socket,
unrestricted root commands, proof admission or production leases.
Operator installation and actual Engine/image/round-trip verification
are required.

## Local administrator broker

A root-owned [NETCUP_ADMIN_BROKER](provider/NETCUP_ADMIN_BROKER.md) accepts only authenticated
local runner requests for status and activation of explicitly approved
v5 API releases. Separate from mathematical endpoints; no general root
shell, public privileged listener, compiler or proof mutation. Operator
bootstrap and runtime verification are required.

## Netcup infrastructure patch transport

The central [patch relay](.github/workflows/netcup-patch-relay.yml) stages exact revision files on
Netcup and can install a root-owned v5 release via a one-use administrator-
authorized forced SSH command. Explicit immutable events only; no root
password, arbitrary shell, service activation or CI Lean. See
[NETCUP_PATCH_MANAGER](provider/NETCUP_PATCH_MANAGER.md). Runtime NOT_VERIFIED.

## Central Netcup CI deployment

The central provider now contains a restricted [Netcup control relay](.github/workflows/netcup-control-relay.yml) and a prepared independent Netcup control-plane implementation in [ops/netcup-control](ops/netcup-control/README.md). Explicit immutable mailbox events are the fallback for missing direct dispatch. The service uses eight logical slots, fenced leases and a persistent SQLite work queue; its shipped configuration disables admission until a reviewed backend is provisioned. Runner registration, host installation, compiler adapters and final/replay certification are not established by the repository update.

## Leaner job definition

A Leaner receives two canonical mathematical interfaces and a sufficiently
mapped B-Tier derivation of one exact directional bridge. Its sole job is
to supply the unconditional reusable implication, without adding unresolved
premises or changing the project goal. The authenticated assigned project
branch is the scope junction between GPT, workflows-paradise/main and the
designated independent Netcup Docker workspace. GPT assembles manuscript
cutouts and uses compatible frozen binaries, immutable source amendments
and matching central CI diagnostics; no intermediate mathematical source
commits are required with verified overlay transport. A designated CI
observer supplies matching sequenced status and available logs; GPT uses
adaptive polling and useful micro-preparation, while the Netcup watchdog
operates independently. No claim of live log access or background GPT.

At candidate readiness, request authenticated FINALIZE, freeze and commit
the exact candidate source, finalize/audit on Netcup, wrap and upload the
dependency-complete bridge package. A fresh Netcup verification stage must
replay original candidate A, separately rebuild its exact packaged source
against pinned dependencies, and produce clean candidate B with its own
final receipt. Replay actual B before publishing its unchanged inner
package. New closure requires both authenticated replays, clean rebuild,
exact unconditional audit, final publication and durable index, then safe
unregistration. Preserve A as provenance. A mere
recompile or exit flag is not unconditional closure. See
[Leaner job protocol](provider/LEANER_JOB_PROTOCOL.md) and
[template](templates/LEANER_JOB.json). Runtime adapters remain unverified.

## JSON source packets and parallel bridge builds

GPT supplies UTF-8 JSON file amendments and allowlisted CHECK/BUILD/NATIVE
operations under the exact assigned lease and verified source/build plan.
The central relay transports immutable packets; the independent Netcup
manager validates, stages and executes. Large packets use immutable
artifact references; existing gateway control limits remain. No shell RPC.
After clean reconstruction, profile exact source/module durations and
dependencies. Keep a machine-readable timing sidecar and an ASCII source
view annotated at soft 30-second checkpoints at safe declaration
boundaries. Partition into dependency-compatible segments, compile ready
independent modules, then merge explicit proof compositions in a balanced
tree. Target up to 16 cores only if admitted host CPU/RAM allow; the
previous host inventory had eight logical CPUs. Preserve cache-only work,
one request per lease, global limits and proof audits. See
[JSON code packets](provider/LEANER_CODE_PACKET_PROTOCOL.md) and
[parallel bridge protocol](provider/LEANER_PARALLEL_BUILD_PROTOCOL.md).
Runtime integration and performance measurements remain pending.

## Native Netcup API (prepared, not deployed)

Preferred future microscopic transport is authenticated HTTPS with two
route families at randogelion.xyz: POST /api/v1/feed and GET
/api/v1/status/{request_id}. The prepared smoke-only service accepts inert
Lean bytes, validates their hash and returns a synthetic tail of 15 lines.
It refuses compilation, has no gateway/Docker authority and leaves
admission disabled. A separate approved TLS proxy and authenticated
ChatGPT client must be verified. Real native work must use the same
authoritative fenced queue and watchdog, with no fabricated artifact IDs.
Existing pinned CI sessions and their final publication remain unchanged;
no automatic transport change or fallback. See
[native API protocol](provider/LEANER_NATIVE_API_PROTOCOL.md) and
[deployment candidate](ops/netcup-native-api/README.md).







## Branch-authenticated unconditionality (v1.13.0)

After certified binary publication and durable registry admission, the
trusted Netcup manager writes a branch-local unconditional flag at the
authorized `.spinal/UNCONDITIONAL.json` path, as a metadata-only child
of the certified source commit. Read back the exact flag, commit and
evidence before returning BRIDGE-CLOSED and releasing the Leaner. GPT
observes matching authenticated terminal status and independently checks
the exact branch flag before emitting **🟢 BRIDGE-CLOSED**. No flag, no
sign; no scope or Spine promotion. Existing exact pins and five routes
unchanged. See [branch flag protocol](provider/LEANER_BRANCH_UNCONDITIONAL_FLAG.md). Runtime NOT_VERIFIED.

## Autonomous identity finalization (v1.12.0)

On recognition of the exact locked implication, Netcup automatically
freezes the candidate, profiles new modules, inserts measured 30-second
comments, certifies the exact annotated binary closure, pairs source and
binary, commits assigned source, publishes/verifies immutable bytes and
atomically admits the exact certified implication into our shared
Mathlib-free library. The closing receipt remains available after
release; proof of A -> B does not prove B alone. Existing five API routes
and old exact pins are unchanged. New Mathlib-free evidence schemas do
not alter historical receipts. See [identity finalization](provider/LEANER_IDENTITY_FINALIZATION.md).
Runtime NOT_VERIFIED; admission disabled.

## Native binary-library API (v1.11.0)

The new native default pins Lean 4.33.0 and our own certified binary
library, not Mathlib. No direct or transitive Mathlib dependency or mount.
The fifth public route SUPPLY_IDENTITY attaches exact authorized compatible
cached identities, e.g. a pinned PNT alias if actually supplied; no old
proof recompilation. FEED and resets bind the exact library lock. Changed
attachments advance workspace epoch; resets restore baseline attachments
and preserve certified objects. No proof promotion from a supply receipt.
See [binary library protocol](provider/LEANER_BINARY_LIBRARY_PROTOCOL.md) and [v5 candidate](ops/netcup-native-api/candidate-v5/README.md).
Actual image/loader/manager/registry/HTTPS not verified; admission disabled.
Existing exact pins unchanged.

## Historical native minimal API (v1.10.0)

Exactly four public operations: STATUS (tail 15), FEED (new code),
RESET_TARGET (restore default and clear/bind approved target), RESET_LOCAL
(restore existing target baseline and restart compiler if needed). Both
remove unfinished mutable layers; certified supply and durable evidence
remain intact. Workspace epoch fences both; target reset advances lease
generation. Recognized implication closing takes priority. Default image
pins Lean 4.33.0; actual image and cache digests require verification.
Registry, load, closure and delivery are internal. See [minimal API](provider/LEANER_MINIMAL_API_PROTOCOL.md)
and [v4 candidate](ops/netcup-native-api/candidate-v4/README.md). Runtime NOT_VERIFIED; admission disabled.

## Historical native API v3 production-ingress candidate

The locked-implication profile now has a typed HTTP/Unix-socket ingress
candidate at [candidate-v3](ops/netcup-native-api/candidate-v3/README.md). Separate principal/lane
credentials, bounded canonical code packets and source hashes, mutually
checked local peer UIDs, COMPILE / LOAD_THEOREM / REGISTRY_QUERY and
scoped STATUS (including durable closure response) are implemented at the
transport boundary. The authoritative manager dispatcher/queue integration,
actual lease and receipt validation, host installation, TLS and external
round trip remain required. No GPT COMMIT, fake artifact ID, fallback,
new queue, compiler admission or evidence promotion. Existing smoke
service and legacy pins are unchanged.

## Native locked implication and autonomous closing (v1.9.0)

**Frozen name:** `LEANER_LOCKED_IMPLICATION_CONTRACT`. New explicitly
adopted native jobs lock two canonical endpoints A, B, the designated exact
implication A -> B, approved axioms, source/environment, fenced lease,
assigned bridge branch and publication destination at registration. GPT
constructs forward via API; the independent Netcup detector recognizes
the exact kernel-valid implication and autonomously claims finalization.
No GPT COMMIT or CI run is required. Netcup freezes the candidate,
recompiles with measured 30-second checkpoints, annotates at safe
declaration boundaries, certifies the exact annotated source (rebuild if
its bytes changed), pairs intact binary/source closure and timing evidence,
commits the minimal proof to the assigned branch with CAS/readback,
publishes the immutable artifact, verifies actual bytes and indexes the
shared theorem registry. Persist BRIDGE-CLOSED for authorized polling
even after release; no closure on unknown evidence. This is the new
NATIVE_LOCKED_AUTO_CLOSE profile; v1.8.0 and older exact pins retain their
original rules. See [locked implication protocol](provider/LEANER_LOCKED_IMPLICATION_CONTRACT.md).
Runtime NOT_VERIFIED; smoke frontend and disabled admission unchanged.

## Historical native compile-once architecture (v1.8.0)

**For explicitly adopted v1.8.0 native pins:** the independent
Netcup service compiles and certifies each exact frozen source/build
identity once, freezes the audited serialized binary closure, and
publishes the identical bytes directly with authenticated evidence and
verified readback. No mandatory second clean source build or post-upload
kernel replay. Initial exact type, transitive axiom and serialized
proof/import compatibility audits remain required. GitHub is storage
and optional observation; no Actions job is required. Native observer
timeout cannot release a lease. Use NETCUP_PUBLISHED_BINARY for this
path. Existing CI publication and A/rebuild/B requirements below apply
only to legacy pinned sessions. No automatic migration or evidence
promotion. See [compile-once protocol](provider/COMPILE_ONCE_PROTOCOL.md).
The native runtime is still smoke-only and not verified.

## Native Leaner delivery — LOAD_THEOREM and historical explicit COMMIT

The same two native endpoint families carry COMPILE, read-only registry
discovery and LOAD_THEOREM; historical v1.8 pins also use explicit COMMIT.
For v1.9 the locked implication detector automatically finalizes; status
returns stage and tail 15.
LOAD_THEOREM attaches the exact compatible certified library closure to
the assigned idle workspace, returning the imports and dependency lock.
COMMIT drains and freezes a ready bridge candidate. A trusted Netcup
exporter, not GPT's GitHub connector, writes the minimal authorized Lean
proof delta to the exact assigned branch, verifies remote source identity,
then invokes the native compile-once finalization/packaging/direct publication gate (legacy pinned CI retains its prior gate).
Prefer one complete proof module where valid; preserve all required
source and exact dependencies. The user authorizes the Spine/bridge
design and project instantiation. No automatic proof scaffolding,
documentation rewrite, provider pin or unrelated tree change. CI remains
a user-visible observer only for native jobs, not an execution or certification prerequisite. See
[native delivery protocol](provider/LEANER_NATIVE_COMMIT_PROTOCOL.md).
The new operations and source writer are specified, not deployed; the
current frontend remains smoke-only.

## Shared Netcup theorem registry

All eight Leaners reuse one persistent content-addressed supply store on
Netcup. Index canonical definitions/function spaces, exact theorem and
bridge types, module names, compatible verified binary closure, receipts,
provenance and measured profiles. Definitions are not theorem proofs;
conditional/unknown evidence is not certified supply. Query before
reservation and microscopic development; select exact canonical IDs and
compatibility, resolve an authenticated dependency lock and mount only
authorized verified objects read-only. Do not redefine function spaces,
silently equate incompatible interfaces, slice .olean bytes, shadow
imports or rebuild pinned dependencies. Existing certification and
publication gates remain binding. The native feed may later support
read-only registry queries without extra public routes. See
[theorem registry protocol](provider/THEOREM_REGISTRY_PROTOCOL.md).
Empty catalog and pure resolver candidate prepared; no live registry,
certified entries or host deployment asserted.

## Eight incoming native lanes

One HTTPS frontend multiplexes lanes 01–08 to the existing logical
Leaner_01–Leaner_08 slots. The smoke frontend uses eight distinct lane
credentials and credential-scoped request/status namespaces, an eight-card
browser console and the same two public endpoint families. Actual Docker
routing must match the authoritative active lease, generation and container
identity; a caller's worker ID alone grants no authority. All backends
remain UNVERIFIED. Eight communication lanes are not eight heavy build
processes; the global initial two-heavy-request cap and one in-flight
request per lease remain unchanged. See
[eight-lane protocol](provider/LEANER_NATIVE_LANES_PROTOCOL.md).
No actual host deployment is claimed.

## Compact Leaner API

Default status returns the last **15 lines of worker output** plus exact
request validation, observation time, sequence and truncation metadata.
Prefer one filtered commit Check Run list and exact check-ID match per poll
after its scoped publisher is deployed. No routine full CI log download or new CI run for every poll.
Larger diagnostics on demand, short status relay fallback. Non-executing
VALIDATE and authoritative revalidation on SUBMIT remain distinct from
proof verification. See [Leaner API protocol](provider/LEANER_API_PROTOCOL.md).
The live collector, publisher and new validation endpoint are not deployed.

## Persistent Leaner sessions

Each registered Leaner has one persistent isolated Netcup Docker work container bound to its exact lease, branch, bridge and environment lock. Registration explicitly starts or reattaches its branch-bound observation session in workflows-paradise/main through the independently managed Netcup service. Normal unregistration requests a durable authenticated FINALIZE exit, drains work, freezes the exact committed source, obtains the final pass, and hands off to binary publication and fresh-container replay. The slot remains reserved until matching indexed unconditional closure and confirmed safe release. Explicit `Lean unregister abort` preserves candidates and releases only after safe reconciliation. A confirmed current CI timeout automatically requests safe timeout unregistration; an ordinary cancellation or planned observation-window expiry only detaches the observer. See [persistent session protocol](provider/LEANER_SESSION_PROTOCOL.md).

### Autonomous work-request watchdog

Ordinary Lean work is dependency-cache-only. The independent Netcup manager must verify the exact dependency closure, compatible traces, actual read-only mounts and execution control before launch. A cache miss or unknown state blocks compilation. A watchdog observes the exact running request, autonomously stops unauthorized dependency rebuilds/provisioning and resource violations, retains source and Last-Good, and promptly persists and reports matching diagnostics. Work cancellation retains the lease; unconfirmed stop is INTERRUPTED and blocks new work. A watchdog incident is not a CI timeout or proof result. See [watchdog protocol](provider/LEANER_WATCHDOG_PROTOCOL.md). Runtime deployment is not verified.

### Automatic timeout unregistration

A confirmed timeout of the current matching Leaner session CI run (or a session-owned job within it) automatically initiates safe unregistration, without a closure signal. Fence the old Netcup generation, reconcile jobs, preserve candidate and Last-Good data, record the timeout/release on the assigned project branch, then atomically release the global occupation registry and README. Unconfirmed cleanup or branch write keeps the slot RELEASE_PENDING. Planned WINDOW_EXPIRED and ordinary cancellation without verified timeout only detach the observer. See [timeout protocol](provider/LEANER_TIMEOUT_PROTOCOL.md).

## Formal current state

| Field | Value |
|---|---|
| Provider repository | `randogelist/workflows-paradise` |
| Canonical provider branch | `main` |
| Provider version | `1.15.0` |
| Provider status | `ACTIVE` |
| Repository role | `WORKFLOW_AUTHORITY` |
| Mathematical project | `NONE` |
| Lean source files | `0` |
| Lean/Lake execution in this repository | `FORBIDDEN` |
| Assistant-side Lean/Lake execution | `FORBIDDEN` |
| Authorized Lean execution | `EXTERNAL_NETCUP_ONLY` |
| GitHub Actions role | `OPTIONAL_OBSERVATION` for native; legacy pinned CI roles retained |
| Binary protocol | `SPINAL_COMPOSABLE_BINARY_V1` |
| Downstream provider pin | `REQUIRED` |
| Workflow inheritance | `EXACT_COMMIT_PIN` |
| Dummy fixture | `DUMMY_PROVIDER_0000` |
| Dummy fixture status | `OPEN_CHAIN` |
| Certified bridge count | `0` |
| Sealed Spine count | `0` |

The repository currently formalizes the architecture. It makes no claim that any downstream theorem, bridge, endpoint, chain, witness, or seal has been proved.

---

## 1. Authority boundary

This repository is authoritative for:

- command meanings;
- branch families;
- scope and target recovery;
- status transitions;
- evidence classifications;
- Netcup work and finalization rules;
- binary packaging and publication rules;
- endpoint, bridge, adapter, Spine, seal, and witness registries;
- downstream workflow synchronization;
- the distinction between work passes, final passes, published binaries, frozen bridges, and sealed Spines.

It is **not** authoritative for:

- the mathematical content of a downstream project;
- the truth of a theorem;
- the correctness of a candidate proof before external verification;
- the existence of an admitted witness;
- the availability of a Netcup compiler;
- the successful compilation of any downstream source revision.

A workflow document never upgrades mathematical evidence by itself.

---

## 2. Main commands

| Command | Meaning |
|---|---|
| `Init` | Resolve the downstream repository and branch, read its provider pin, reread this provider's `README.md`, `GPT.txt`, and `INDEX-WORTHY.txt` at the pinned commit, then recover local targets, phase, nodes, bridges, evidence, obstructions, binaries, seals, admissions, and reach. |
| `local target <T>` | Set the downstream branch-local target without changing its project goal. |
| `Discussion` | Select exploratory derivation mode. |
| `B-Tier` | Select the existing structured derivation and first-obstruction mode. |
| `Lean register` | Reserve one accessible Leaner for an authorized distinct B-Tier bridge, start or attach its persistent Netcup session through explicit CI, and record verified readiness. |
| `Lean status` | Read global occupation and separately report verified backend accessibility. |
| `Lean unregister` | Request FINALIZE; drain, finalize, publish and replay, then safely release after matching indexed closure. If already certified, proceed directly to safe release. |
| `Lean unregister abort` | Explicitly abort, preserve candidates, and release only after safe reconciliation without a closure signal. |
| `A-Tier` | Select formal Lean work only with an exclusively reserved, accessible Netcup Leaner via a verified pin-compatible transport; report `A-Tier unaccessible` if admission is blocked. |
| `Paper Mode` / `Paper-mode` | Present subsequent or selected derivations in preprint-ready form, preserving mathematical and evidence status. |
| `parse` | Enter ordered collection mode. Record input only; do not execute repository, proof, compiler, or publication actions. |
| `Emit` | Remove only the latest uncompiled collected request. Preserve all earlier state. |
| `compile` | Process the collected buffer inside the active scope. This command never authorizes local Lean/Lake execution. |
| `compile branch` | Reconstruct an accessible branch's targets, route, evidence, binaries, obstructions, statuses, and reach. It does not run Lean and does not mutate Git. |
| `Commit` | Legacy administrative command: update branch-local control files and indices, then commit and push the authenticated downstream branch. Native Leaner proof delivery instead uses typed `COMMIT` through Netcup. |
| `CHANGE <G>` | Explicitly replace the downstream project goal. No other command changes it. |
| `go on` | Continue the current work neutrally. It does not mean compile, create a branch, publish a binary, or change the project goal. |
| `Sync Workflow` | Compare the downstream provider pin with this repository's current `main`, adopt an explicitly selected provider revision, update the pin and local workflow mirrors, and preserve all mathematics and evidence. |
| `Reason Sync-Main` | Produce a non-mutating plan for integrating downstream branch material into its local `main`. |
| `Sync Main` | Resolve current `randogelist/workflows-paradise/main` to one exact commit, read `README.md`, `GPT.txt`, `INDEX-WORTHY.txt`, and the live `PATCH-NOTES.json` at that snapshot, follow relevant provider references and re-infer the workflow. Read-only: no project merge, branch switch, Lean execution, evidence promotion or automatic downstream pin change. |
| `CI call <trigger-id>` | Legacy pinned CI publication only. Native jobs use Netcup `COMMIT`; no Actions dispatch. |
| `Note <correction>` | Record one user-authorized minor global behavioral correction in the live patch-note register. |
| `Notes` | Read and state the currently active patch notes only; no mutation or execution. |
| `cnote <note-id>` | Mark the selected note `CLEARED` when the user confirms the unwanted behavior has been resolved; preserve history. |
| `BRANCH-AUTHENTICATED` | Single-use authorization for one exact branch, base revision, role, scope, endpoints, target, and merge destination. |

---

## 3. Provider pin contract

Every governed downstream branch should contain a file named:

```text
WORKFLOW_PROVIDER.json
```

with an exact pin:

```json
{
  "schema": "workflow-provider-pin-v1",
  "repository": "randogelist/workflows-paradise",
  "branch": "main",
  "commit": "<40-hex-provider-commit>",
  "version": "1.8.0",
  "sync_status": "PINNED"
}
```

The provider branch name is informative. The exact commit is authoritative.

A consumer must not silently track a moving provider branch. A provider update becomes active only after `Sync Workflow` records a new exact commit.

### `Init` order

A governed branch initializes in this order:

```text
1. resolve downstream repository and branch;
2. read WORKFLOW_PROVIDER.json;
3. fetch provider README.md at the exact pinned commit;
4. fetch provider GPT.txt at the exact pinned commit;
5. fetch provider INDEX-WORTHY.txt at the exact pinned commit;
6. read downstream README.md, GPT.txt, and INDEX-WORTHY.txt;
7. recover project goal, local target, phase, Spine, bridges, evidence,
   binaries, seals, admission state, and reach;
8. report unknown or contradictory evidence as an obstruction;
9. select or recover Discussion, B-Tier, A-Tier (subject to Leaner admission), or Parse; preserve the independent presentation mode.
```

Unknown evidence is never treated as a pass.

### Default response format

Default response header: `Branch: <actual branch or none>` followed by `Target: <A-Tier | B-Tier | Discussion | explicit custom target>`. Report actual resolved state; do not invent branch names or imply authentication. For an unavailable requested A-Tier, state the obstruction after the header. Pure Parse acknowledgments, Notes listings and manuscript content retain their specific formats; when presenting a paper passage, the header is outside the manuscript.

### Work and presentation modes

Discussion and B-Tier retain the established derivation behavior; Parse and Compile retain the existing ordered buffer and resume semantics. A-Tier uses a valid exclusive Netcup Leaner reservation via a verified pin-compatible transport. If all eight slots are occupied by other sessions, report `A-Tier unaccessible`; unknown or unavailable infrastructure is a separate obstruction, not proof of full occupancy. Paper Mode is a preprint-style presentation overlay; a `Paper-mode` comment on a passage applies locally to that passage. See [Mode protocol](provider/MODE_PROTOCOL.md). The global occupation register is initialized but the eight-slot Netcup backend, service leases and registration enforcement remain unverified.

### Global patch notes (live operational state)

All GPT workers may read the live [global patch-note register](PATCH-NOTES.json) from provider `main`. Read active notes after `Init`, on `Lean register` (when supported), and before the next substantive work batch. Record the observed commit; follow compatible minor behavioral corrections only. Live notes do not replace the exact pinned workflow, change goals, authorize new actions or promote proof evidence. See [Patch-note protocol](provider/PATCH_NOTE_PROTOCOL.md).

---

## 4. Scope hierarchy

Each downstream project uses three target levels:

```text
MICRO := assistant-assessed next step
MESO  := user-stated local target
MACRO := project goal
```

Active scope is resolved as:

```text
ACTIVE_SCOPE := MESO
                else nonempty MACRO
                else explicit current task
```

Changing a local target does not change the project goal. Initializing, compiling a buffer, updating a micro-step, or synchronizing this provider does not change the project goal.

### Distributed Spine and repository ingestion

A governed proof project may pin N upstream Git submodules and define a top-level Spine over their exact canonical interfaces. Observers index supplied roots, endpoints, directed bridges and dependency-complete binary fragments; the scheduler assigns only distinct unresolved, authorized bridge obligations to the global pool of up to eight Leaners. MACRO is the fixed user goal, MESO is one authorized bridge per worker, MICRO is autonomously selected (up to three preparation targets while one request is pending). A compatible already-certified bridge is reused, not reproved. See [distributed Spine and ingestion protocol](provider/DISTRIBUTED_SPINE_PROTOCOL.md) and [Leaner pool protocol](provider/LEANER_POOL_PROTOCOL.md).

### Leaner micro-target preparation

Every Leaner works from a recorded B-Tier derived chain within its assigned mesoscopic bridge. The agent chooses a rolling set of at most three microscopic preparation targets. While one Netcup request is pending, the agent may prepare independent or explicitly dependency-blocked subsequent source fragments, inspect declarations, and plan composition; it polls the exact request using a soft five-minute default, earlier or later as useful between preparation steps. No pending result is assumed verified. Preserve immutable submitted source, Last-Good state, exact scope and the first-obstruction rule. See [Leaner micro-target protocol](provider/LEANER_MICRO_PROTOCOL.md). Source batches have no fixed line-count ceiling: coherent hundreds or thousands of lines and whole changed files are permitted within the exact bridge, verified resource limits and immutable request/overlay contract. The three preparation targets, one outstanding request and existing module-target cap are unchanged.

---

## 5. Structural phases

The principal proof-program phases are:

```text
SPINE_CONSTRUCTION
BRIDGE_DISCHARGE
INTEGRATED_SEAL
ADMISSION_CERTIFICATION
```

Typical progression:

```text
nodes and exact interfaces
        ↓
conditional chain
        ↓
one exact bridge per branch
        ↓
frozen compiled bridges
        ↓
integrated composition and seal
        ↓
optional witness/admission certification
```

A chain with every bridge individually closed is still not sealed until the combined imports and root composition have been externally audited together.

---

## 6. Branch families

A governed downstream repository should use these branch families:

```text
main
│
├── observer/global/<route-name>
├── observer/Spine_NNNN/top/<route-name>
├── observer/Spine_NNNN/bottom/<route-name>
├── observer/Spine_NNNN/junction/<route-name>
│
├── identity_register
├── unconditional_endpoints
│
├── spine/Spine_NNNN/top
├── spine/Spine_NNNN/bottom
│
├── bridge_assembler/Spine_NNNN/top/<source>-to-<destination>
├── bridge_assembler/Spine_NNNN/bottom/<source>-to-<destination>
├── bridge_assembler/Spine_NNNN/junction/<source>-to-<destination>
│
├── endpoint_recompiler/EPxxxxxx
├── identity_recompiler/IDxxxxxx
├── adapter/<adapter-name>
├── seal/Spine_NNNN
├── admission/checker
├── admission/candidate-<id>
├── admission/search-<name>
└── archive/...
```

### Branch rules

- `main` presents architecture, registries, frozen interfaces, integrated status, and released artifacts. It must not contain active unfinished bridge research payloads.
- Observer branches may perform B-tier route discovery and read-only evidence collection/indexing. Use `observer/global/artifact-index`, `observer/global/endpoint-index`, `observer/global/bridge-index`, `observer/global/reach` or an existing route-specific observer branch. Index exact source revisions, theorem/interface identifiers, axiom records, authenticated receipts, published artifact IDs/digests, replay evidence where required, dependency locks and reach. Separate unconditional endpoints (proof of the proposition) from unconditional bridges (proof of an implication); conditional or unknown claims stay separate. Observation may update its own indices with authorization but may not compile, certify, publish proof binaries, reserve a Leaner, mutate frozen sources or change goals. Existing valid historical evidence retains its recorded provider version; new promotions must satisfy the active pin.
- Spine branches define canonical nodes, endpoint interfaces, exact adjacent signatures, and conditional composition.
- A Bridge Assembler branch proves exactly one signature: `A_i -> A_(i+1)`.
- An adapter branch proves an explicit conversion between canonical endpoint families.
- A seal branch imports exact frozen revisions and audits integrated composition.
- Admission branches must not mutate a sealed Spine or its frozen bridges.

---

## 7. Evidence tiers

### B-tier

A B-tier result consists of:

```text
ordered nodes
+ individually reasoned edges
+ explicit premises
+ first obstruction
+ no Lean verification claim
```

At the first unresolved derivation edge, stop the remaining derivation and record:

```text
BLOCKED_EDGE
CAUSE
UNRESOLVED_REQUIREMENT
```

An incomplete chain does not yield the root conclusion.

### Prepared

Source and audit surfaces exist but no matching external compiler evidence exists.

### Netcup work pass

A mutable persistent Netcup workspace compiled a candidate and returned diagnostics. It is useful for iteration only.

### Netcup final pass

A clean exact-source finalization compiled and audited one exact Git commit and produced an immutable authenticated receipt and binary package.

### CI-published binary (legacy pinned CI)

For legacy CI publications under their recorded profile, GitHub authenticated the Netcup receipt and hashes, obtained matching authenticated Netcup replay of the original candidate and of the clean rebuilt package selected for publication, and published that unchanged selected inner package with rebuild and replay evidence. GitHub did not run Lean. Historical certifications retain their recorded provider version.

### Netcup-published binary (native)

The authenticated Netcup final-pass package has been directly published by the trusted Netcup service, actual uploaded bytes verified against its immutable hash and size, and durable location/index recorded. No mandatory CI or duplicate rebuild. See [compile-once protocol](provider/COMPILE_ONCE_PROTOCOL.md).

### Frozen unconditional bridge

A bridge is frozen only when all of these hold:

```text
exact signature A_i -> A_(i+1)
matching canonical endpoint interfaces
matching source commit and tree
matching external compilation
matching profile-specific certification evidence (legacy authenticated replay or native initial serialized proof audit and exact published byte readback)
exact theorem type audit
transitive axiom audit
no unresolved mathematical premise
published binary package
immutable receipt and digest
```

### Sealed Spine

A Spine is sealed only when all required bridges are frozen and the integrated composition imports those exact frozen packages and passes a final root audit. After an individual bridge meets the complete unconditional closure contract and its durable binary index is recorded, signal closure and automatically release its matching Leaner reservation. A release failure is recorded separately; no slot is reassigned until safely released.

---

## 8. Status lattice

```text
SOURCE_CANDIDATE
  -> NETCUP_WORK_PASS
  -> TRIGGER_READY
  -> NETCUP_FINAL_PASS
  -> CI_PUBLISHED_BINARY
  -> FROZEN_UNCONDITIONAL
  -> SPINE_FRAGMENT_VERIFIED
  -> SPINE_SEALED
```

Important non-implications:

```text
prepared source          != Netcup work pass
Netcup work pass         != Netcup final pass
Netcup final pass        != CI-published binary
CI-published binary      != frozen bridge unless the exact bridge contract holds
all bridges frozen       != sealed Spine
conditional closure      != unconditional closure
clicked chain            != realized clicked chain
```

Reserved signals:

```text
🟢                  matching published certification
🟢 BRIDGE-CLOSED    frozen unconditional bridge
🟢 ⟐                certified clicked conditional chain
🟢 !=!              sealed integrated Spine
!!!!                 final admitted witness/root closure where applicable
```

No signal may be emitted for queued, running, failed, cancelled, skipped, source-mismatched, type-mismatched, or unaudited work.

---

## 9. Canonical endpoint ABI

Endpoint modules are the stable ABI of the proof graph.

A reusable bridge must reference the exact canonical endpoint constants. It must not copy or recreate them under new names.

Conceptual example:

```lean
import Project.Spines.Spine_0001.Bottom.BridgeSignatures

namespace Project.Frozen

theorem BR000104 :
    Project.Spine_0001.Bottom.A3 ->
    Project.Spine_0001.Bottom.A4 := by
  -- externally developed and compiled on Netcup
  ...

end Project.Frozen
```

The reusable theorem identity includes:

```text
module name
fully qualified theorem name
exact type
source endpoint name and hash
destination endpoint name and hash
Lean toolchain
Lake manifest
Mathlib revision
source tree
axiom surface
```

---

## 10. Direct Netcup work

Netcup is the persistent Lean work machine.

The transport may be direct authenticated access, a restricted SSH tunnel,
an explicit GitHub Actions relay, or a reviewed private request mailbox.
In every case an independently managed persistent Netcup service is the
compiler. A GitHub job may stage an exact authorized request and retrieve
state/diagnostics, but may not invoke Lean or Lake, directly or through its
child processes, or act as the compiler service launcher.

A relay must identify the authorized repository/branch, request ID,
source and overlay digests, exact toolchain and dependency pins, and target.
It sends only allowlisted operations to a reviewed service; no arbitrary
commands, privilege escalation, credentials in Git, or untrusted executable
payloads. The Netcup service enforces these constraints independently.
Use isolated candidate output, reviewed cache attachment and bounded
diagnostics. Missing or mismatching dependencies fail closed unless a
separately authorized Netcup bootstrap is requested. Ordinary work requests
must not silently update dependencies or rebuild the base.

A work relay can return a pending, failed, or successful external work
receipt. Its own transport success is infrastructure evidence only.
A final relay may request exact-source finalization by the independent
Netcup finalizer and retrieve its authenticated receipt and existing archive.
It cannot substitute a work receipt for final evidence. Both relays are
distinct from the final publication command. No routine source-edit push
may implicitly request compilation; explicit scoped requests are required.

Its mutable work lane may:

- keep warm Lake, Mathlib, and project build state;
- receive adaptively sized coherent source batches, including full-file and multi-file source overlays;
- compile changed modules;
- return diagnostics directly;
- preserve Last-Good state;
- discard failed candidate state;
- mark a candidate `TRIGGER_READY`.

A mutable work pass cannot by itself certify a bridge, endpoint, chain, seal, or witness. Microscopic requests use explicit authorized dispatch or a reviewed request mailbox; no routine source push implicitly compiles. See [work-request and polling contract](provider/LEANER_TRANSPORT_PROTOCOL.md).

The provider repository exclusively relays authorized governed infrastructure, work, session and publication requests to the independent Netcup service. It never runs Lean. Downstream projects provide source and state, not local CI.

---

## 11. Exact Netcup finalization

A finalization operation must use a clean checkout of one exact downstream source commit. It must verify:

```text
repository and branch
source commit and Git tree
clean tracked source
Lean toolchain
Lake manifest and dependency revisions
exact target module
exact theorem name and type
transitive axioms
relevant source hashes
compiled binary member hashes
complete archive hash
```

The final pass produces:

```text
receipt.json
receipt.hmac
bundle.tar.gz
```

The receipt authenticates the exact compiler result. It is not a claim about a mutable workspace.

---

## 12. GitHub publication role

GitHub Actions must not compile Lean or Lake under this architecture.

Transport-only work and final relays are allowed as described in section 10.
They neither certify closure nor call the publication workflow automatically.
`CI call` continues to require an exact authenticated Netcup final pass.

A publication workflow may:

1. receive a receipt ID and exact downstream source commit;
2. check out that exact source commit;
3. verify the source tree and source hashes;
4. download the immutable Netcup receipt and bundle;
5. authenticate the receipt;
6. verify theorem name, exact type, and axiom record;
7. verify every bundle member and the complete archive digest;
8. safely unpack and verify the package, then repack its outer transport envelope without modifying the authenticated inner bundle;
9. upload a quarantined candidate artifact and relay an explicit independent Netcup clean-container replay of that exact artifact;
10. verify original candidate replay, obtain an authenticated separate clean rebuild and new clean package B, quarantine and replay B, then publish B's unchanged inner bundle with both replay receipts and rebuild lineage; record exact digests and durable location;
11. attach a commit status pointing to the publication when authorized.

It may not substitute a fresh GitHub compilation for the Netcup final pass.

The canonical publication workflow is installed once at `workflows-paradise/main:.github/workflows/spinal-publication.yml`; adopting mathematical projects do not install or execute a local copy. The CI job consumes a completed exact-source Netcup final pass, verifies and safely unpacks it, checks the exact source checkout, repacks only the outer transport envelope, uploads a quarantined candidate, requests the independent Netcup service to replay that actual artifact in a clean exact-compatible container, verifies the authenticated original replay receipt, obtains a separate clean source rebuild and authenticated clean package, quarantines and replays that actual clean package, and publishes its unchanged inner binary with lineage and replay evidence as the final artifact. No GitHub job, Docker container launched by that job, or child process may invoke Lean/Lake. The independent Netcup service performs all Lean and kernel work. Missing adapters, runner labels, authorization, cache, receipts or replay evidence block publication/closure; no local fallback. See [CI publication protocol](provider/CI_PUBLICATION_PROTOCOL.md).

---

## 13. Composable binary protocol

A frozen proof package should have this logical shape:

```text
<object-id>-<version>/
├── receipt.json
├── receipt.hmac
├── bundle.tar.gz
├── manifest.json
├── lean-toolchain
├── lake-manifest.json
├── source/
├── lib/lean/<canonical-module>.olean
├── lib/lean/<canonical-module>.ilean
└── audit/
    ├── exact-type.txt
    ├── axioms.txt
    ├── checker.txt
    └── file-sha256.txt
```

The `.olean` contains the imported theorem environment. The `.ilean` supports source and language-server information. A compatible downstream Lean installation imports the frozen module by canonical module name; it does not re-elaborate the internal bridge proof.

Compatibility requires at least:

```text
exact Lean toolchain
compatible platform when native objects are included
same dependency revisions
same canonical endpoint modules
same module names and package layout
verified package digest
```

---

## 14. Building generalized structures

Frozen bridges can be composed directly:

```text
frozen bridge A0 -> A1
+ frozen bridge A1 -> A2
+ new composition module
= verified fragment A0 -> A2
```

They can also be reused through explicit adapters:

```text
B2 -> A3
+ frozen bridge A3 -> A4
+ A4 -> B3
= generalized bridge B2 -> B3
```

The adapter premises remain explicit. No certificate, typeclass, hidden axiom, or copied endpoint may silently change the bridge signature.

---

## 15. Required downstream registries

A governed project should maintain machine-readable registries for:

```text
projects
Spines
nodes
endpoint interfaces
bridges
identities
adapters
binary artifacts
trigger events
seals
admission checkers
witness candidates
workflow provider pins
```

Registries must distinguish:

```text
proposed
prepared
work-pass
final-pass
published
frozen
integrated
sealed
obstructed
superseded
archived
```

---

## 16. Workflow synchronization

The provider uses only `main`. User-authorized provider changes are reviewed and committed atomically, directly to `main` with a non-force update and version increment. Do not create provider proposal branches. This does not restrict downstream project branch families.

`Sync Main` refreshes the latest canonical provider snapshot for re-inference, without changing the downstream pin. See [synchronization protocol](provider/SYNC_PROTOCOL.md).

Downstream `Sync Workflow` then:

```text
1. reads the current provider pin;
2. reads provider main at a selected new commit;
3. compares command, status, schema, and protocol changes;
4. reports conflicts with downstream mathematics or evidence;
5. updates WORKFLOW_PROVIDER.json;
6. updates local workflow mirrors and schema copies as needed;
7. does not modify theorem sources merely because the provider changed;
8. requires re-audit only where the new provider changes an applicable evidence rule.
```

Workflow synchronization is not a project-goal change.

---

## 17. Dummy architecture fixture

The repository contains a non-mathematical fixture:

```text
DUMMY_PROVIDER_0000
```

Its purpose is to exercise:

- provider pinning;
- node and bridge registries;
- status transitions;
- branch-local state recovery;
- obstruction reporting;
- binary-manifest shapes;
- seal preconditions.

It contains no Lean and asserts no theorem.

Current fixture:

```text
D0 --DE000[PROPOSED]--> D1 --DE001[PROPOSED]--> D2
```

```text
chain status: OPEN_CHAIN
work passes: 0
final passes: 0
published binaries: 0
frozen bridges: 0 / 2
sealed: false
```

---

## 18. Repository map

```text
README.md
GPT.txt
INDEX-WORTHY.txt
VERSION
CURRENT_STATE.json
CUSTOM_INSTRUCTION_SNIPPET.txt
WORKFLOW_SPECIFICATION.txt
CHANGELOG.md

provider/
  ADOPTION.md
  BRANCH_MODEL.md
  COMMANDS.md
  STATUS_MODEL.md
  SYNC_PROTOCOL.md
  NETCUP_BINARY_PROTOCOL.md
  CI_PUBLICATION_PROTOCOL.md

schemas/
  WORKFLOW_PROVIDER_PIN.schema.json
  PROJECT_STATE.schema.json
  BRANCH_STATE.schema.json
  NETCUP_FINAL_PASS_RECEIPT.schema.json
  FROZEN_MODULE_MANIFEST.schema.json
  SEAL_MANIFEST.schema.json

templates/
  WORKFLOW_PROVIDER.json
  PROJECT_STATE.json
  BRANCH_STATE.json
  NETCUP_WORK_REQUEST.json
  FROZEN_MODULE_MANIFEST.json
  SEAL_MANIFEST.json
  ci/spinal-publication.yml

dummy/
  README.md
  PROJECT_STATE.json
  BRANCH_STATE.json
  NODES.json
  BRIDGES.json
  SPINE.json

.github/workflows/
  validate-provider.yml
```

---

## 19. Adoption rule

A downstream branch is governed by this provider only when it contains an exact `WORKFLOW_PROVIDER.json` pin and its local `Init` report confirms that the provider files were read at that exact commit.

Suggested custom instruction anchor:

```text
No Lean compilation. Workflow authority:
https://github.com/randogelist/workflows-paradise

On Init, read README.md, GPT.txt, and INDEX-WORTHY.txt at the exact commit
pinned by the current branch's WORKFLOW_PROVIDER.json. Never use a moving
provider branch as evidence. Never fall back to local Lean or Lake execution.
```

### Administrator bootstrap path fix

Systemd template unit filenames contain `@`, which the original archive
path allowlist rejected. Both the Windows Git tree parser and Netcup
blob verifier, and the broker approval manifest parser, now accept this
literal character within otherwise restricted relative paths. The
`-InstallAdminBroker` switch performs a root-authorized installation
only after matching actual remote member count, exact byte readback,
expected fresh stage path and SSH success. No capture of Write-Host
or use of PowerShell's automatic `$Matches` variable is required.
No stage success or root installation is inferred from a command prompt.

## Optional Mathlib 4.33.0 fast-start performance profile

A separate, pinned [Mathlib image and three-generation benchmark](provider/LEANER_MATHLIB_433_FAST_START.md)
uses the actual verified Lean/Git base image and upstream precompiled
Mathlib cache on Netcup only. G1 fresh Lake, G2 precomputed paths in fresh
container, G3 resident container. Explicit operator build, CI read-only
receipt observation. Default Mathlib-free library and existing pins remain
unchanged; no production admission or proof promotion.

Mathlib performance revision 2: explicit non-root Dockerfile permission
gates, separate v2 build unit and root-owned non-secret observation
path /var/lib/spinal-mathlib-observations. The initial permission-failed release remains intact;
new build/measurements are NOT_VERIFIED.


## Construction modes (v6 API candidate)

NOTE-0001 requests Bridge and Root construction. See [mode-bound protocol candidate](provider/LEANER_CONSTRUCTION_MODES.md) and [native v6 candidate](ops/netcup-native-api/candidate-v6/README.md). Existing pins and deployed API unchanged; manager and runtime NOT_VERIFIED. No profile release or evidence promotion.

NOTE-0002: endpoint extraction is root assembly; theorem construction is bridge assembly culminating in root assembly. Extracted interfaces are not proofs; a separately authorized exact root certification is still required for new ROOT-CLOSED evidence. No third API mode.

## Automatic identity snap and Docker delivery (candidate)

NOTE-0003: BRIDGE_SNAP | ROOT_SNAP; clean exact audited work match automatically starts Netcup-only finalization and inert Docker archive publication with verified byte readback, then registry/flag/terminal closure. [Implementation candidate](ops/netcup-construction-snap/README.md). No new route or deployment; old pins unchanged.

## Construction snap delivery implementation

[Netcup delivery implementation](ops/netcup-construction-snap/README.md): embedded durable journal, signed audit binding, expected-head source exporter, exact package checks, recoverable Docker wrapping, release-asset publication/readback, branch flag and mode-aware status. Operator-only exact release staging is supported. Production compiler/lease backend, trusted signer/registry integration, activation and runtime evidence remain outstanding. Existing exact pins and admission state unchanged.

## DUMMY conditional ROOT test

NOTE-0004: allow a theorem itself as an explicit condition in a tagged test assignment. [Dummy protocol](provider/LEANER_DUMMY_CONDITIONAL_CLOSURE.md) and [isolated architecture test](ops/netcup-construction-dummy/README.md). Test-only outputs never enter certified supply; live conditional service remains unverified.

## Live DUMMY end-to-end acceptance harness

[API-only E2E observer](ops/netcup-dummy-e2e/README.md) sends one FEED and observes automatic remote branch delivery before polling terminal status; checks actual container/audit, branch/flag, release asset bytes and lease release. DUMMY_E2E_PASS is observation only. Live dedicated service, approval, cache and release required.

## Fixed QFB DUMMY live host service

[Operator-staged service](ops/netcup-dummy-live/README.md) implements the one-assignment ROOT flow from FEED through offline Docker compilation, conditional type/axiom audit, expected-head source commit, private dummy release byte readback, test flag and release. The pinned Mathlib cache import benchmark is observed PASS. Root approval, isolated deployment, credentials and real E2E remain required. Production admission and pins unchanged.
