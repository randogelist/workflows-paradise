# Netcup Docker adapter

The production adapter described here defines the execution boundary for the
proposed [joint workflow](../spec/workflow.json). Its live integration remains
pending. The separate [dummy lab](dummy_lab/README.md) provides an API,
simulator and persistent binary store in three Docker containers; it cannot enable production admission or
provide Lean proof evidence.

## Ownership

The persistent Netcup manager owns job admission, the single queue, resource
budgets, leases, cancellation and durable receipts. The adapter performs only
the manager's fixed, authorized container/job operations and reports observed
results. It cannot select a theorem, change a destination, grant a lease or
promote a compiler result into proof evidence.

Lean, Lake and kernel checks execute only on authorized Netcup workers.
The local workspace performs static preparation/checks only. Root GitHub CI
also permits the connectivity observation below and explicitly requested
Netcup-only dummy HTTP integration/container packaging. Neither runs Lean.
Unavailable Netcup execution produces a retained candidate and an obstruction;
there is no local or CI compilation fallback.

## Restricted operations

The internal interface must use typed, allowlisted operations for environment
inspection, workspace lifecycle, approved job execution, status/output reads
and exact archive export. Jobs reference immutable manager-approved inputs;
they do not accept caller-selected shell commands, images, mounts, host paths,
privileges or compiler flags. Final operation schemas are implementation work.

Use authenticated local transport with verified peer identity. Do not expose
the Docker socket or administrator credentials to compiler workers or the public
network. The user-authorized administration path below is separate.
Keep publishing credentials and signing authority outside compiler containers;
the publisher independently verifies scope and evidence before GitHub writes.

Workers use a pinned image/toolchain, private mutable source/build layers and
verified shared dependencies mounted read-only. Attaching existing certified
supply does not rebuild it. One in-flight job per lease and verified global
CPU/RAM admission apply; eight logical slots do not imply eight available jobs.

Stop/reset must fence callbacks and confirm process termination before reuse.
Persist request-bound real output and terminal observations outside disposable
containers. An exit code, healthy container or successful archive export is
not a final proof certificate.

## Packaging and retained history

A **Theorem-binary** (plural **Theorem-binaries**) is the ordered triple
`(formal statements)-(union_lean_file)-(compiled_binary)`.

1. **Formal statements** specify the exact theorem declarations the brick provides.
2. **`union_lean_file`** is the single Lean source file that brings together the proofs of those statements.
3. **`compiled_binary`** is the compiled artifact produced from that exact file.

The formal-statements layer is the public Lean interface. List one signature per
designated top-level theorem, using its fully qualified declaration name and
Lean type in the package’s pinned environment. Preserve universe parameters,
explicit, implicit and instance binders, hypotheses and conclusion. The same
name and type must resolve after importing the compiled module. Proof bodies
and helper lemmas stay behind this interface unless a lemma is itself a
designated endpoint.

The manifest describes the triple. Rebuild and publication status are tracked separately.

Archive jobs preserve the exact certified package bytes and evidence in a
data-only Docker wrapper. Verify inner members and saved archive hash/size;
wrapping does not certify a theorem. The manager performs database admission
and subsequent publication as the durable workflow requires.

The [historical adapter specification](legacy/provider-v1.15/provider/NETCUP_DOCKER_ADAPTER.md)
is retained with provider commit `311d5609f3b3bc31024cc275308d38d3f58a1209`
and original tree `733722200b3b8ed815f9e6a82b98f688398216de`.
That snapshot is reference-only. Existing deployment tooling belongs to an
original pinned checkout; relocated files are not an activation path, and
archived root deployment workflows are not active CI.

## Connectivity recovery

The [read-only recovery observer](recovery/README.md) uses the existing Netcup
GitHub runner for fixed service/loopback checks. It is an infrastructure
observation exception to static-only root CI; all runtime deployment, admission
and compiler integration requirements above remain unchanged.

## Isolated dummy lab

[API + dummy compiler](dummy_lab/README.md) is a separate runnable test profile.
The five route names remain familiar; its wire version, state, terminal event
and credentials are deliberately separate from the production specification.

## User-authorized root administration

The user explicitly authorizes full root API access on this dummy Netcup host.
The separate [root administration API](root_admin/README.md) binds only to
a recorded localhost port in 19438..19447, uses its own credential, and executes authenticated administrative
jobs as UID0. The designated runner relays these jobs after a one-time root
bootstrap. This is an explicit administrative privilege grant, independent of the
five theorem-worker operations. Compiler and artifact-store credentials cannot
access it. Existing restrictions on where Lean executes and what establishes
proof remain unchanged.

## Testboke publisher

The [persistent Testboke publisher](testboke_publisher/README.md) consumes the
API's stored-result outbox with a separate internal credential. It publishes
only to the frozen Testboke test branch and reports verified Git readbacks.
GitHub credentials stay on the Netcup host. This is DUMMY end-to-end publication;
all production certificate and supply requirements remain unchanged.

## Test02 real Lean binary profile

The isolated [real Lean lab](lean_lab/README.md) uses actual Netcup Docker compilation
and carries exact locked output bytes through the database, fresh import and a new
Testboke binary branch. It retains UNVERIFIED classification and disabled certified
supply. Current deployment and run evidence are recorded in CURRENT_STATE.json.
