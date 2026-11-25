# Native v6 construction-mode API candidate

Candidate responding to NOTE-0001; see [protocol](../../../provider/LEANER_CONSTRUCTION_MODES.md). Existing v5 clients and exact pins unchanged. Five route paths; v6 request/status schemas and IPC v4 distinguish BRIDGE from ROOT, with separate candidate loopback 19439 and manager socket. Requested and active construction mode are explicit at reset, current mode on every request/status. Frontend checks shape/correlation, not proof evidence. Manager, assignment provisioner, detector, finalizer, authenticated evidence writer, operator deployment and verification are not supplied. Admission disabled; no fallback to v5 or local/CI Lean. No deployed v6 endpoint claimed.

NOTE-0002: endpoint extraction uses ROOT assembly; theorem construction uses BRIDGE assembly followed by a separately authorized final ROOT assembly. No third mode, new route or automatic transition. Extracted source/interface alone is not ROOT-CLOSED.

NOTE-0003: mode-aware IDENTITY_SNAP, data.snap on CLOSING and terminal status, closure.docker_archive on terminal status. The independent manager drives automatic source and inert Docker archive publication with verified readback. See ../../../ops/netcup-construction-snap/README.md. No live dispatcher or deployment claimed.

Delivery integration is implemented in ../../../ops/netcup-construction-snap/. CLOSING/terminal snaps recompute the closure digest; terminal branch flag cross-checks archive ID, saved bytes digest and publication readback. The approved backend, signer, actual registry admission, deployment and runtime verification remain required. The existing v5 API is untouched.

NOTE-0004: separate DUMMY test envelope/profile uses the same route shape but is rejected by production v6. See ../../netcup-construction-dummy/README.md. No new public route or live test service asserted.
