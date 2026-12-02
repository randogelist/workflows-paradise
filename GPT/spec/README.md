# GPT workflow specification

Provider version **3.0.0**. The runtime is unimplemented and unverified; these files define the intended behavior.

[workflow.json](../../API/spec/workflow.json) is the canonical machine policy. [GPT.txt](GPT.txt) is its concise prompt contract; the repository-root GPT.txt forwards here. Read both from the consumer's exact adopted provider commit. Use each issuing pin to read historical contracts and receipts. No prior pin authorizes new work on the retired Netcup host. The current [wire blueprint](../../API/spec/openapi.json) and [protocol rules](../../API/spec/PROTOCOL.md) define message shapes and semantic gates; they do not establish a running API.

Every consumer targets the E-backed `Leaner` WSL runner. Jobs wait for E if the runner is offline. Store the consumer’s native Lake/Mathlib cache, build outputs, packages, archived logs and receipts on E. GitHub may schedule jobs and display ordinary job logs, step summaries and status. Builds, cache access and package retention are native on E without Docker. GitHub Actions artifact uploads, Releases assets and remote caches are disabled.

## Prepare one theorem

Begin in B-Tier with one exact theorem. Pre-index an observed proof or prederive its argument. Search certified root entrypoints first, then compatible roots/bridges and pinned Mathbook/project source. Identify the exact statement, dependencies, interfaces, and external obligations. Emit `A-TIERABLE` only when the reviewed derivation supports strict or soft formalization; this is preparation evidence.

The run's macro and meso both close that theorem. A bridge target closes its exact implication, not its consequent or a larger project. Preserve the broader project goal.

## Register and work

The trusted coordinator provisions the authorized assignment. Registration freezes the actual working repository, branch, head/tree, theorem, mode, dependencies, and publication plan. Strict output is exactly `<working_branch>_unconditional`; it must be valid, authorized, absent, and reserved before registration becomes ready. Registration creates no Git branch.

Emit `LEANER_REGISTERED` only after the API returns a verified signed receipt with `snap_status: ARMED`: the pinned native E worker environment, exclusive fenced lease, prompt binding, closure detector, and durable publication handler are ready. SHA-256 binds the exact task-prompt artifact and worker assignment; authentication and signatures grant authority.

Keep exactly three microgoal slots, `M1`–`M3`, in the GPT worker’s internal reasoning, scoped to the theorem. They do not need to be submitted to the API, and the server does not use their count, state or plan revision to authorize work or success. Use `NOT_NEEDED` explicitly when appropriate. Submit immutable source through the API, with one attempt in flight per lease. Read compiler 1/2 (A/B) through the authenticated status view, with at most the last 15 real lines each. Both compiler 1 and compiler 2 must report PASS for the same current attempt, registration, epoch, source and pinned environment before `success_lock` snaps. Both checks run on the registered, isolated native E WSL worker. Missing, stale, failed, unknown or still-running results leave the lock open; an aggregate PASS cannot replace either check. Preserve failed candidates and require matching evidence before marking a goal verified.

Active strict/soft work uses API/compiler observation only. Provider notes are delivered through the API; the prompt does not poll GitHub or manually commit, package, or trigger closure. Lean, Lake and kernel audits require a separately authorized and independently verified native E integration. Pending that integration, retain the candidate and report the obstruction.

## Finalize and verify publication

The matched pair of compiler passes and exact target audit atomically snap `success_lock` once, freeze the candidate and queue the coordinator: freeze source → final native E certification → immutable native E binary package → database admission → native E binary readback and Git source/flag readbacks authorized by the frozen assignment → signed terminal receipt. The coordinator continues if the prompt disconnects. Replays and restarts retain the same lock and packaging transaction; the lock alone is not the later terminal `SUCCESS_SNAP`.

Strict completion emits `SUCCESS_SNAP`; soft completion emits `SOFT_SNAP` with its exact explicit obligations and separate conditional destination. Conditional/DUMMY output never becomes unconditional supply. Strict publication creates the new suffix branch without moving the working branch; conflicts block publication without overwriting or renaming it.

Database-admitted strict packages may be reused before GitHub publication, with publication pending visible. Reuse verifies compatible certified bytes and dependencies without recompiling them; attachment alone does not prove a new theorem. Report registration, work pass, final certification, database admission, publication, and lease release separately.

For API operations see [API/spec](../../API/spec/README.md); for implementation status see [API/Docker_adapter](../../API/Docker_adapter/README.md). Legacy material is historical reference, not evidence that the new runtime is deployed or runnable.
