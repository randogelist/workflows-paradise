# Netcup connectivity observer

This narrow [workflow](../../../.github/workflows/netcup-connectivity.yml) restores
a read-only observation path through the existing `spinal-relay` GitHub runner.
It does not install or reactivate the archived API/control-plane deployment.

The user verified SSH access and an active workflows-paradise runner on
2026-11-26. The recorded native API and HTTPS units were not found, and local
ports 19435 and 443 refused connections. These observations prompted recovery;
each new run records its own current result.

## Invocation and scope

Run manually on `main`, or make an authorized change to [request.json](request.json)
on `main`. Other source pushes and pull requests do not start this observer.
Only the designated host and non-root `spinal-runner` user are accepted.
Read-only reruns are permitted and remain separately identified by run attempt.

[observe.py](observe.py) has fixed operations: host identity, selected systemd
service states, four loopback TCP probes, and two unauthenticated local HTTP
status probes. It emits only selected metadata and status codes. It never
outputs credentials, environment dumps, API bodies, service logs or source files.
The TLS probe retains certificate verification and resolves only to loopback.

The workflow uses a fresh per-run checkout directory and read-only repository
permissions. It installs no packages, uses no sudo, restarts no service, invokes
no Docker/Lean/Lake/kernel work, and changes no server configuration.

## Evidence

Find `NETCUP_CONNECTIVITY_OBSERVATION=` in the job log. Match the request digest,
exact provider commit, GitHub run/attempt and designated host. A successful job
means the bounded observation finished; individual services may still be absent
or unreachable. A missing/queued run is not connectivity evidence.

This is not an implementation of the five worker routes, an ARMED registration,
a manager-signed receipt or a SUCCESS_SNAP. Full API deployment and admission
remain pending. Historical relay tooling remains archived.

## Recorded recovery result

[Run 45730297532](https://github.com/randogelist/workflows-paradise/actions/runs/45730297532)
completed on the designated Netcup host at 2026-11-26T00:39:42Z. The
[retained observation](last-observation.json) binds the exact source commit and
request hash. SSH and the workflows-paradise runner were active; the named
native API/HTTPS units were absent. Loopback ports 22 and 19434 accepted TCP;
443 and 19435 refused it. Port 19434 reachability is not authenticated gateway
readiness. Read-only observation access is restored; the public API remains
unavailable at the tested local endpoints.
