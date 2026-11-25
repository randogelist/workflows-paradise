# SPINAL_NATIVE_LANES_V1

The one HTTPS origin randogelion.xyz has two route families, POST
/api/v1/feed and GET /api/v1/status/{request_id}. GET /api/v1/status
may also render the console. Exactly eight logical incoming lanes map
one-to-one: lane NN -> Leaner_NN, NN in 01..08. These are the names
already in workers/OCCUPATION.json, not a separate registry.

The frontend is a nonprivileged multiplexer, not eight public network
ports, a compiler supervisor, or a second lease allocator. Authentication
selects one permitted lane; a worker_id in a payload is a consistency
check, never authorization. Before real execution, bind the principal,
exact project/branch/provider pin, controller, obligation, reservation
and generation to the authoritative manager's active container identity.
Unknown lease or backend mapping blocks dispatch. No caller-supplied
Docker name/path or cross-lane routing. On reallocation invalidate
old-generation access; historical results require separately authorized
scope. No implicit failover to another lane, compiler, CI or local host.

A real request and its status bind exact lease/generation, request
digest, source/environment hashes and sequence. Polling returns the
last 15 lines for that request/stage only, with exact observation state.
One in-flight compiler request per lease, up to three preparation
targets, shared immutable dependencies, global resource budget and
independent watchdog remain binding. Eight concurrent incoming
communications do not imply eight concurrent heavy compiler executions.
Initial global heavy-request cap remains two pending measured review.

The prepared frontend implements smoke schema v2 with eight distinct
dedicated smoke-only keys, cookie lane binding, isolated per-lane
request namespaces and bounded status output, plus eight-card browser
console. This is not live project authorization: no real lease,
container or compiler access. COMPILE fails closed. All backend states
remain UNVERIFIED, container IDs null. The upgrade preserves prior v1
key/database but does not accept v1 credentials in the v2 service.
Administrator installation and concurrent loopback/cross-lane tests,
reviewed TLS exposure and authenticated external client tests are
required; no deployment is claimed. Production queue adapter and
Docker binding remain unimplemented. Existing provider pins, occupation,
final CI publication, mathematical goals and evidence unchanged.
